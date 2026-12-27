"""경조사 장부 — 누구에게 얼마를 냈고(`given`) 받았는지(`received`) 사람별로 모아 본다. 결혼식·장례식에 갈 때 "그분은 우리
결혼 때 10만원"을 바로 보려는 것이 목적이다.

- 사람은 따로 테이블이 없고 이름으로 묶는다(`name_key` — 앞뒤·연속 공백 정리, 대소문자 무시). 같은 이름의 다른 사람은
  관계·메모로 구분해 적는다(한계).
- 낸 돈은 가계부 지출과 이을 수 있다: 새로 적거나(`record_transaction` — 지출 거래를 만들어 잇는다) 이미 적은 지출을 고른다
  (`transaction_id`). 한 거래는 한 기록에만, 저축 아닌 지출(환불 제외)만. 기록을 고치거나 지워도 거래는 그대로다.
- `transaction_service.create_transaction`이 안에서 커밋하므로 "가계부에도 적기"는 기록의 다른 칸을 모두 검사한 뒤 거래를
  만들고 곧바로 기록을 저장한다.
"""

import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import extract, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import ConflictError, InvalidInputError
from app.models.category import Category
from app.models.event import Event
from app.models.gift_record import GiftRecord
from app.models.transaction import Transaction
from app.services import transaction_service, user_service
from app.services.transaction_validation import lock_transactions
from app.utils.dates import now_kst

DIRECTIONS = ("given", "received")
EVENT_KINDS = ("wedding", "funeral", "first_birthday", "other")
# 가계부에도 적을 때 카테고리를 고르지 않으면 이 이름의 활성 지출 카테고리를 쓴다(기본 시드 카테고리)
DEFAULT_CATEGORY_NAME = "경조사비"
# 가계부에 새로 적는 지출의 메모 끝말("홍길동 결혼식")
EVENT_KIND_LABEL = {"wedding": "결혼식", "funeral": "조의", "first_birthday": "돌잔치", "other": "경조사"}
# 알림 문구의 행사 이름("내일 김민준 장례식")
EVENT_KIND_OCCASION = {"wedding": "결혼식", "funeral": "장례식", "first_birthday": "돌잔치", "other": "경조사"}
HISTORY_LIMIT = 20
# 경조사 일정이 지난 뒤 이만큼(오늘 포함 15일) 홈이 "장부에 적기"를 권한다
PENDING_EVENT_DAYS = 14
# 행사일 앞뒤 이 안에 같은 사람에게 낸 돈 기록이 있으면 이미 적은 것으로 본다(미리 보내거나 며칠 뒤 적는 경우)
PENDING_RECORD_MARGIN_DAYS = 7
LIST_LIMIT = 1000


class GiftSideUserError(InvalidInputError):
    def __init__(self) -> None:
        super().__init__("누구 쪽 손님인지 고른 사람을 찾을 수 없어요.")


class GiftTransactionNotAllowedError(InvalidInputError):
    pass


class GiftCategoryNotFoundError(InvalidInputError):
    def __init__(self) -> None:
        super().__init__("가계부에 적을 경조사비 카테고리가 없어요. 카테고리를 골라 주세요.")


class GiftTransactionLinkedError(ConflictError):
    def __init__(self) -> None:
        super().__init__("이 가계부 내역은 이미 다른 경조사 기록과 이어져 있어요.")


def normalize_name(name: str) -> str:
    """앞뒤·연속 공백 정리 — 저장하는 이름."""
    return " ".join(name.split())


def name_key(name: str) -> str:
    """같은 사람 판정 — 공백 정리 + 대소문자 무시."""
    return normalize_name(name).casefold()


def _validate_link(db: Session, tx_id: int, *, current: GiftRecord | None) -> None:
    """이미 적은 지출과 잇기 — 저축 아닌 지출(환불 제외)만, 다른 기록과 이어진 거래는 409."""
    lock_transactions(db, [tx_id])
    tx = db.get(Transaction, tx_id)
    if tx is None:
        raise GiftTransactionNotAllowedError("이을 가계부 내역을 찾을 수 없어요.")
    if tx.type != "expense" or tx.amount <= 0 or tx.category.is_savings:
        raise GiftTransactionNotAllowedError("경조사 기록에는 저축이 아닌 지출만 이을 수 있어요.")
    other = db.scalar(select(GiftRecord.id).where(GiftRecord.transaction_id == tx_id))
    if other is not None and (current is None or other != current.id):
        raise GiftTransactionLinkedError()


def _category_for_record(db: Session, category_id: int | None) -> int:
    """가계부에 새로 적을 카테고리 — 고른 것(저축 아닌 활성 지출만), 없으면 이름이 경조사비인 활성 지출 카테고리."""
    if category_id is not None:
        category = db.get(Category, category_id)
        if category is None or not category.is_active or category.kind != "expense" or category.is_savings:
            raise GiftTransactionNotAllowedError("가계부에 적을 카테고리는 저축이 아닌 지출 카테고리여야 해요.")
        return category_id
    category_id = db.scalar(
        select(Category.id)
        .where(
            Category.name == DEFAULT_CATEGORY_NAME,
            Category.kind == "expense",
            Category.is_active.is_(True),
            Category.is_savings.is_(False),
        )
        .order_by(Category.id)
    )
    if category_id is None:
        raise GiftCategoryNotFoundError()
    return category_id


def _commit(db: Session) -> None:
    # 같은 거래를 동시에 잇는 두 요청은 사전 검사를 둘 다 통과한다 — 유니크 위반을 409로.
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise GiftTransactionLinkedError() from exc


def create_gift(
    db: Session,
    *,
    direction: str,
    person_name: str,
    relation: str | None,
    event_kind: str,
    event_date: date,
    amount: Decimal,
    side_user_id: uuid.UUID | None,
    memo: str | None,
    transaction_id: int | None,
    record_transaction: bool,
    category_id: int | None,
    created_by: uuid.UUID,
) -> GiftRecord:
    user_service.ensure_assignable(db, side_user_id, GiftSideUserError())
    if direction != "given" and (transaction_id is not None or record_transaction):
        raise GiftTransactionNotAllowedError("받은 돈은 가계부 지출과 잇지 않아요.")
    if transaction_id is not None and record_transaction:
        raise GiftTransactionNotAllowedError("이미 적은 내역을 고르거나 새로 적기 중 하나만 할 수 있어요.")
    name = normalize_name(person_name)
    if transaction_id is not None:
        _validate_link(db, transaction_id, current=None)
    elif record_transaction:
        tx = transaction_service.create_transaction(
            db,
            user_id=created_by,
            category_id=_category_for_record(db, category_id),
            type_="expense",
            amount=amount,
            transaction_date=event_date,
            description=f"{name} {EVENT_KIND_LABEL[event_kind]}",
            owner_user_id=side_user_id,
        )
        transaction_id = tx.id
    gift = GiftRecord(
        direction=direction,
        person_name=name,
        relation=relation,
        event_kind=event_kind,
        event_date=event_date,
        amount=amount,
        side_user_id=side_user_id,
        memo=memo,
        transaction_id=transaction_id,
        created_by_id=created_by,
    )
    db.add(gift)
    _commit(db)
    db.refresh(gift)
    return gift



def create_received_bulk(
    db: Session,
    *,
    event_kind: str,
    event_date: date,
    side_user_id: uuid.UUID | None,
    rows: list[dict],
    created_by: uuid.UUID,
) -> tuple[int, Decimal]:
    """받은 돈 여러 건을 한 커밋으로 — 하나라도 틀리면(스키마 422·누구 쪽 손님 400) 아무것도 저장하지 않는다.
    가계부와는 잇지 않는다(받은 돈). 같은 이름이 두 줄이어도 그대로 두 건(동명이인·두 번 낸 사람)."""
    user_service.ensure_assignable(db, side_user_id, GiftSideUserError())
    total = Decimal(0)
    for row in rows:
        db.add(
            GiftRecord(
                direction="received",
                person_name=normalize_name(row["person_name"]),
                relation=row.get("relation"),
                event_kind=event_kind,
                event_date=event_date,
                amount=row["amount"],
                side_user_id=side_user_id,
                memo=row.get("memo"),
                created_by_id=created_by,
            )
        )
        total += row["amount"]
    db.commit()
    return len(rows), total


def update_gift(db: Session, gift_id: int, fields: dict) -> GiftRecord | None:
    """`fields`에 든 칸만 바꾼다(`transaction_id`를 빼면 연결 유지, null이면 연결 해제). 이은 거래의 금액·날짜는 바꾸지 않는다."""
    gift = db.get(GiftRecord, gift_id)
    if gift is None:
        return None
    if "side_user_id" in fields:
        user_service.ensure_assignable(db, fields["side_user_id"], GiftSideUserError(), current=gift.side_user_id)
    direction = fields.get("direction", gift.direction)
    tx_id = fields.get("transaction_id", gift.transaction_id)
    if direction != "given" and tx_id is not None:
        raise GiftTransactionNotAllowedError("받은 돈은 가계부 지출과 잇지 않아요.")
    if "transaction_id" in fields and tx_id is not None and tx_id != gift.transaction_id:
        _validate_link(db, tx_id, current=gift)
    if "person_name" in fields:
        fields = {**fields, "person_name": normalize_name(fields["person_name"])}
    for key, value in fields.items():
        setattr(gift, key, value)
    _commit(db)
    db.refresh(gift)
    return gift


def delete_gift(db: Session, gift_id: int) -> bool:
    gift = db.get(GiftRecord, gift_id)
    if gift is None:
        return False
    db.delete(gift)
    db.commit()
    return True


def get_gift(db: Session, gift_id: int) -> GiftRecord | None:
    return db.get(GiftRecord, gift_id)


def list_gifts(
    db: Session, *, direction: str | None = None, query: str | None = None, year: int | None = None
) -> list[GiftRecord]:
    """최근 행사부터. `query`는 이름·관계·메모에 걸리는 부분 일치(공백 정리, 대소문자 무시)."""
    stmt = select(GiftRecord).order_by(GiftRecord.event_date.desc(), GiftRecord.id.desc())
    if direction is not None:
        stmt = stmt.where(GiftRecord.direction == direction)
    if year is not None:
        stmt = stmt.where(extract("year", GiftRecord.event_date) == year)
    rows = list(db.scalars(stmt))
    if query:
        needle = name_key(query)
        rows = [
            g
            for g in rows
            if needle in name_key(g.person_name)
            or needle in name_key(g.relation or "")
            or needle in name_key(g.memo or "")
        ]
    return rows[:LIST_LIMIT]


def _summaries(rows: list[GiftRecord]) -> dict[str, dict]:
    people: dict[str, dict] = {}
    # 최근 행사부터 돌아 첫 값이 가장 최근 이름·관계가 되게
    for g in sorted(rows, key=lambda r: (r.event_date, r.id), reverse=True):
        person = people.setdefault(
            name_key(g.person_name),
            {
                "name": g.person_name,
                "relation": None,
                "given_total": Decimal("0"),
                "received_total": Decimal("0"),
                "given_count": 0,
                "received_count": 0,
                "last_event_date": g.event_date,
            },
        )
        if person["relation"] is None and g.relation:
            person["relation"] = g.relation
        person[f"{g.direction}_total"] += g.amount
        person[f"{g.direction}_count"] += 1
    return people


def people(db: Session, *, query: str | None = None) -> list[dict]:
    """사람별 낸 합·받은 합·`balance`(받은 합 − 낸 합 — 양수면 아직 덜 돌려드림), 최근 행사 순."""
    result = []
    needle = name_key(query) if query else None
    for key, person in _summaries(list(db.scalars(select(GiftRecord)))).items():
        if needle and needle not in key and needle not in name_key(person["relation"] or ""):
            continue
        result.append({**person, "balance": person["received_total"] - person["given_total"]})
    return sorted(result, key=lambda p: (p["last_event_date"], p["name"]), reverse=True)


def history(db: Session, name: str) -> dict:
    """한 사람(같은 `name_key`)의 기록 — 폼에서 이름을 칠 때 지난 기록 한 줄. 최근 `HISTORY_LIMIT`건, 합계는 전부."""
    key = name_key(name)
    # 저장된 이름은 이미 공백을 정리했으므로(`normalize_name`) DB에서 소문자로 먼저 고르고, 파이썬 대소문자 접기와
    # 다를 수 있는 글자(ß 등)를 위해 `name_key`로 한 번 더 거른다 — 이름을 칠 때마다 장부 전체를 읽지 않게.
    candidates = db.scalars(select(GiftRecord).where(func.lower(GiftRecord.person_name) == normalize_name(name).lower()))
    rows = [g for g in candidates if name_key(g.person_name) == key]
    rows.sort(key=lambda r: (r.event_date, r.id), reverse=True)
    summary = _summaries(rows).get(key)
    return {
        "name": summary["name"] if summary else normalize_name(name),
        "given_total": summary["given_total"] if summary else Decimal("0"),
        "received_total": summary["received_total"] if summary else Decimal("0"),
        "records": rows[:HISTORY_LIMIT],
    }


def pending_events(db: Session, *, today: date) -> list[dict]:
    """지난 `PENDING_EVENT_DAYS`일(오늘 포함) 안에 있었던 경조사 일정 중 장부에 낸 돈이 아직 없는 것 — 최근 순.
    "괜찮아요"로 넘긴 일정(`dismiss_pending_event`)은 뺀다.

    같은 사람(`name_key`)에게 행사일 ±`PENDING_RECORD_MARGIN_DAYS`일 안에 낸 돈 기록이 있으면 적은 것으로 본다(받은 돈은
    보지 않는다). 그 사람의 지금까지 낸 합·받은 합을 함께 준다. 일정 한 번 + 기록 한 번 읽는다."""
    events = _gift_events_between(
        db, today - timedelta(days=PENDING_EVENT_DAYS), today, Event.gift_followup_dismissed_at.is_(None)
    )
    records = _records_by_person(db, events)
    result = []
    for event in events:
        key = name_key(event.gift_person_name)
        rows = records.get(key, [])
        day = event.start_at.date()
        if _given_near(rows, day):
            continue
        summary = _summaries(rows).get(key)
        result.append(
            {
                "event_id": event.id,
                "title": event.title,
                "date": day,
                "person_name": event.gift_person_name,
                "event_kind": event.gift_event_kind,
                "given_total": summary["given_total"] if summary else Decimal("0"),
                "received_total": summary["received_total"] if summary else Decimal("0"),
                "last_received_amount": _last_amount(rows, "received"),
            }
        )
    return sorted(result, key=lambda r: (r["date"], r["event_id"]), reverse=True)


def upcoming_events(db: Session, day: date) -> list[dict]:
    """`day`에 있는 경조사 일정 — 전날 알림(`notification_reminder_service.check_gift_event_upcoming`)이 쓴다. 같은 사람에게
    행사일 ±`PENDING_RECORD_MARGIN_DAYS`일 안에 낸 돈을 이미 적었으면 뺀다(미리 보낸 경우). 그 사람에게 마지막으로 받은
    금액·낸 금액(없으면 None)을 함께 준다. 일정 한 번 + 기록 한 번 읽는다."""
    events = _gift_events_between(db, day, day)
    records = _records_by_person(db, events)
    result = []
    for event in events:
        rows = records.get(name_key(event.gift_person_name), [])
        if _given_near(rows, day):
            continue
        result.append(
            {
                "event_id": event.id,
                "date": day,
                "person_name": event.gift_person_name,
                "event_kind": event.gift_event_kind,
                "last_received_amount": _last_amount(rows, "received"),
                "last_given_amount": _last_amount(rows, "given"),
            }
        )
    return sorted(result, key=lambda r: r["event_id"])


def _gift_events_between(db: Session, first: date, last: date, *conditions) -> list[Event]:
    """`first`~`last`(둘 다 포함)에 시작하는 경조사 일정(이름·종류가 있는 것)."""
    return list(
        db.scalars(
            select(Event).where(
                Event.gift_person_name.is_not(None),
                Event.gift_event_kind.is_not(None),
                Event.start_at >= datetime.combine(first, time.min),
                Event.start_at < datetime.combine(last + timedelta(days=1), time.min),
                *conditions,
            )
        )
    )


def _records_by_person(db: Session, events: list[Event]) -> dict[str, list[GiftRecord]]:
    """일정의 사람들(`name_key`)별 장부 기록 — 일정이 없으면 읽지 않는다."""
    if not events:
        return {}
    lowered = {e.gift_person_name.lower() for e in events}
    records: dict[str, list[GiftRecord]] = {}
    for g in db.scalars(select(GiftRecord).where(func.lower(GiftRecord.person_name).in_(lowered))):
        records.setdefault(name_key(g.person_name), []).append(g)
    return records


def _given_near(rows: list[GiftRecord], day: date) -> bool:
    margin = timedelta(days=PENDING_RECORD_MARGIN_DAYS)
    return any(g.direction == "given" and abs(g.event_date - day) <= margin for g in rows)


def _last_amount(rows: list[GiftRecord], direction: str) -> Decimal | None:
    """그 방향의 가장 최근 기록(행사일, 같은 날이면 나중에 적은 것) 금액 — 없으면 None."""
    latest = max((g for g in rows if g.direction == direction), key=lambda g: (g.event_date, g.id), default=None)
    return latest.amount if latest is not None else None


def _gift_event(db: Session, event_id: int) -> Event | None:
    event = db.get(Event, event_id)
    if event is None or event.gift_person_name is None or event.gift_event_kind is None:
        return None
    return event


def dismiss_pending_event(db: Session, event_id: int) -> bool:
    """홈 "장부에 적기"의 "괜찮아요" — 이 경조사 일정을 다시 권하지 않는다(부부 함께). 경조사 일정이 아니면 False(404)."""
    event = _gift_event(db, event_id)
    if event is None:
        return False
    if event.gift_followup_dismissed_at is None:
        event.gift_followup_dismissed_at = now_kst()
        db.commit()
    return True


def undismiss_pending_event(db: Session, event_id: int) -> bool:
    """넘기기 되돌리기(토스트 "되돌리기"). 경조사 일정이 아니면 False(404)."""
    event = _gift_event(db, event_id)
    if event is None:
        return False
    if event.gift_followup_dismissed_at is not None:
        event.gift_followup_dismissed_at = None
        db.commit()
    return True


def period_summary(db: Session, start: date, end: date) -> dict | None:
    """기간(장부 날짜 `event_date`, 둘 다 포함) 동안 낸 돈·받은 돈 합과 건수, 주고받은 사람 수(`name_key`), 행사 종류별 —
    연말 결산. 기록이 없으면 None. 한 번 읽는다."""
    rows = list(db.scalars(select(GiftRecord).where(GiftRecord.event_date >= start, GiftRecord.event_date <= end)))
    if not rows:
        return None
    summary = {"given_total": Decimal("0"), "given_count": 0, "received_total": Decimal("0"), "received_count": 0}
    kinds: dict[str, dict] = {}
    for g in rows:
        summary[f"{g.direction}_total"] += g.amount
        summary[f"{g.direction}_count"] += 1
        kind = kinds.setdefault(
            g.event_kind,
            {"event_kind": g.event_kind, "count": 0, "given_total": Decimal("0"), "received_total": Decimal("0")},
        )
        kind["count"] += 1
        kind[f"{g.direction}_total"] += g.amount
    order = {k: i for i, k in enumerate(EVENT_KINDS)}
    return {
        **summary,
        "people_count": len({name_key(g.person_name) for g in rows}),
        "by_kind": sorted(kinds.values(), key=lambda k: (-k["count"], order.get(k["event_kind"], len(order)))),
    }
