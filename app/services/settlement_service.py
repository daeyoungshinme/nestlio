"""부부 정산 — 한 달 동안 누가 누구의 몫을 대신 냈는지 모아 "누가 누구에게 얼마를 보내면 되는지" 계산한다.

누가 냈나(payer)는 거래의 **결제계좌 소유자**(`Account.owner_user_id` — 카드 거래는 저장 때 카드의 결제계좌가 복사돼
있다), 계좌가 없으면 카드 명의자다. 소유자가 없는 계좌·카드는 공동 통장이라 정산하지 않는다. 결제 정보가 없으면 누가
냈는지 모른다 — 공통 지출만 따로 세어 알린다(개인 지출은 대개 본인이 냈다).

누구 몫이었나는 쓴 사람(`Transaction.owner_user_id`, 비면 공통). 정산하는 경우는 둘이다.
  - 공통 지출을 한 사람이 자기 돈으로 냈다 → 배우자가 부담 비율만큼(기본 반반)
  - 한 사람의 개인 지출을 배우자 돈으로 냈다 → 그 사람이 전액
공통 지출의 부담 비율은 기본 반반이고, 부부가 정한 비율(`settlement_share:YYYY-MM` — 그 달부터 다음 변경 전까지)이 있으면
그 비율로 나눈다. 저축·투자는 빼고, 환불(음수 지출)은 원래 지출처럼 같은 규칙으로 차감된다. "정산했어요"는 가구 설정
(`user_settings` 키 `settlement:YYYY-MM`)에 그때 보낸 금액으로 남기고, 그 뒤 그 달 거래가 바뀌면 차액(`remaining`)을 알린다.

계산만 하는 읽기 함수(`build`)는 DB를 쓰지 않는다. 사람이 둘이 아니면(배우자 초대 전·제거 뒤) 정산할 상대가 없다."""

import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session, aliased

from app.constants.account_roles import SHARED_ACCOUNT_ROLES
from app.errors import ConflictError
from app.models.account import Account
from app.models.card import Card
from app.models.category import Category
from app.models.transaction import Transaction
from app.services import transaction_report_service, user_service, user_setting_service
from app.utils.dates import month_bounds, parse_year_month
from app.utils.money import format_won, whole_won

SETTLED_KEY_PREFIX = "settlement:"
# 공통 지출 부담 비율 — 정하지 않았으면 반반. `settlement_share:YYYY-MM` = "<사용자 id>:<그 사람 부담 %>"(그 달부터 적용)
SHARE_KEY_PREFIX = "settlement_share:"
DEFAULT_SHARE_PCT = 50


class SettlementChangedError(ConflictError):
    pass


class SettlementUnavailableError(ConflictError):
    pass


class SettlementShareUserError(ConflictError):
    pass


@dataclass(frozen=True)
class Transfer:
    from_user_id: uuid.UUID
    to_user_id: uuid.UUID
    amount: Decimal


def _settled_key(year_month: str) -> str:
    return f"{SETTLED_KEY_PREFIX}{year_month}"


def _transfer_from_signed(pair: tuple[uuid.UUID, uuid.UUID], signed: Decimal) -> Transfer | None:
    """`signed` > 0이면 pair[1]이 pair[0]에게, < 0이면 반대로 보낸다. 0이면 보낼 것 없음."""
    if signed > 0:
        return Transfer(pair[1], pair[0], signed)
    if signed < 0:
        return Transfer(pair[0], pair[1], -signed)
    return None


def _signed(pair: tuple[uuid.UUID, uuid.UUID], transfer: Transfer | None) -> Decimal:
    if transfer is None:
        return Decimal("0")
    return transfer.amount if transfer.to_user_id == pair[0] else -transfer.amount


def _rows(db: Session, year_month: str):
    start, end = month_bounds(parse_year_month(year_month))
    account_owner = aliased(Account)
    card_owner = aliased(Card)
    return (
        db.query(
            Transaction.id,
            Transaction.transaction_date,
            Transaction.description,
            Category.name,
            Transaction.amount,
            Transaction.owner_user_id,
            Transaction.account_id,
            account_owner.owner_user_id,
            account_owner.name,
            account_owner.role,
            Transaction.card_id,
            card_owner.owner_user_id,
            card_owner.name,
        )
        .join(Category, Transaction.category_id == Category.id)
        .outerjoin(account_owner, Transaction.account_id == account_owner.id)
        .outerjoin(card_owner, Transaction.card_id == card_owner.id)
        .filter(*transaction_report_service.period_expense_filters(start, end), Transaction.type == "expense")
        .order_by(Transaction.transaction_date, Transaction.id)
        .all()
    )


_JOINT = object()
_UNKNOWN = object()


def _payer(account_id, account_owner_id, card_id, card_owner_id):
    """결제계좌 소유자 → (계좌가 없으면) 카드 명의자. 소유자 없는 계좌·카드는 공동, 둘 다 없으면 모름."""
    if account_id is not None:
        return account_owner_id if account_owner_id is not None else _JOINT
    if card_id is not None:
        return card_owner_id if card_owner_id is not None else _JOINT
    return _UNKNOWN


def _shares(db: Session, year_month: str, pair: tuple[uuid.UUID, uuid.UUID]) -> tuple[dict[uuid.UUID, int], str | None]:
    """그 달의 공통 지출 부담 % (사람별)와 그 비율이 시작된 달 — 그 달 이전(포함)에 정한 마지막 비율, 없으면 반반.
    지금 두 사람이 아닌 사람의 비율(배우자가 바뀌기 전)은 무시한다."""
    saved = user_setting_service.get_shared_settings_with_prefix(db, SHARE_KEY_PREFIX)
    for key in sorted(saved, reverse=True):
        since = key.removeprefix(SHARE_KEY_PREFIX)
        if since > year_month:
            continue
        user_id, _, pct = saved[key].partition(":")
        try:
            uid, value = uuid.UUID(user_id), int(pct)
        except ValueError:
            continue
        if uid not in pair or not 0 <= value <= 100:
            continue
        other = pair[1] if uid == pair[0] else pair[0]
        return {uid: value, other: 100 - value}, since
    return {pair[0]: DEFAULT_SHARE_PCT, pair[1]: 100 - DEFAULT_SHARE_PCT}, None


def _settled(db: Session, year_month: str) -> dict | None:
    raw = user_setting_service.get_shared_setting(db, _settled_key(year_month))
    if not raw:
        return None
    data = json.loads(raw)
    return {
        "transfer": Transfer(uuid.UUID(data["from"]), uuid.UUID(data["to"]), Decimal(data["amount"])),
        "settled_at": datetime.fromisoformat(data["settled_at"]),
        "settled_by_user_id": uuid.UUID(data["by"]) if data.get("by") else None,
    }


def build(db: Session, year_month: str) -> dict:
    """그 달의 정산 — 보낼 돈(`transfer`), 근거 거래(`items`), 누가 냈는지 모르는 공통 지출, 정산 기록과 그 뒤 차액."""
    users = user_service.list_users(db)
    empty = {
        "year_month": year_month,
        "available": False,
        "transfer": None,
        "items": [],
        "unknown_count": 0,
        "unknown_amount": Decimal("0"),
        "joint_sources": [],
        "shares": [],
        "share_since": None,
        "settled": None,
        "remaining": None,
    }
    if len(users) != 2:
        return empty
    pair = (users[0].id, users[1].id)
    shares, share_since = _shares(db, year_month, pair)

    items: list[dict] = []
    signed = Decimal("0")  # > 0: pair[1]이 pair[0]에게 보낼 돈
    unknown_count, unknown_amount = 0, Decimal("0")
    # 명의자 없는 계좌·카드별 지출 — 공동 돈으로 보고 빼지만, 실제론 한 사람 돈인데 명의자를 안 정했을 수 있어 알린다.
    # 통장 구성에서 공동 고정비·생활비 통장으로 정한 계좌는 일부러 공동이라 알리지 않는다(매달 "명의자 없음"이 뜨던 소음).
    joint: dict[tuple[str, int], dict] = {}
    for row in _rows(db, year_month):
        (tx_id, tx_date, description, category_name, amount, owner_id,
         account_id, account_owner_id, account_name, account_role, card_id, card_owner_id, card_name) = row
        payer = _payer(account_id, account_owner_id, card_id, card_owner_id)
        if payer is _UNKNOWN:
            if owner_id is None:
                unknown_count += 1
                unknown_amount += amount
            continue
        if payer is _JOINT:
            if account_id is not None and account_role in SHARED_ACCOUNT_ROLES:
                continue
            # 결제계좌가 있으면 그 계좌가 낸 것(카드 거래도 카드의 결제계좌가 복사돼 있다), 없으면 카드
            key = ("account", account_id) if account_id is not None else ("card", card_id)
            source = joint.setdefault(
                key,
                {"kind": key[0], "id": key[1], "name": account_name if key[0] == "account" else card_name,
                 "count": 0, "amount": Decimal("0")},
            )
            source["count"] += 1
            source["amount"] += amount
            continue
        if payer not in pair:
            continue  # 가구에서 제거된 사람의 돈 — 정산할 상대가 없다
        other = pair[1] if payer == pair[0] else pair[0]
        if owner_id is None:
            owed = whole_won(amount * shares[other] / 100)  # 낸 사람이 아닌 쪽의 부담 몫
        elif owner_id == other:
            owed = amount
        else:
            continue  # 자기 지출을 자기 돈으로
        items.append(
            {
                "transaction_id": tx_id,
                "transaction_date": tx_date,
                "description": description,
                "category_name": category_name,
                "amount": amount,
                "owner_user_id": owner_id,
                "payer_user_id": payer,
                "owed_by_user_id": other,
                "owed_amount": owed,
            }
        )
        signed += owed if payer == pair[0] else -owed

    transfer = _transfer_from_signed(pair, signed)
    settled = _settled(db, year_month)
    recorded = settled and settled["transfer"]
    if recorded and {recorded.from_user_id, recorded.to_user_id} != set(pair):
        # 배우자를 제거하고 새 배우자가 들어오기 전 부부의 기록 — 지금 두 사람의 차액 계산에 섞지 않는다
        settled = None
    remaining = None
    if settled is not None:
        remaining = _transfer_from_signed(pair, signed - _signed(pair, settled["transfer"]))
    return {
        **empty,
        "available": True,
        "transfer": transfer,
        "items": items,
        "unknown_count": unknown_count,
        "unknown_amount": unknown_amount,
        "joint_sources": sorted(joint.values(), key=lambda s: (-s["amount"], s["name"])),
        "shares": [{"user_id": uid, "pct": shares[uid]} for uid in pair],
        "share_since": share_since,
        "settled": None
        if settled is None
        else {
            **_transfer_dict(settled["transfer"]),
            "settled_at": settled["settled_at"],
            "settled_by_user_id": settled["settled_by_user_id"],
        },
        "remaining": remaining,
    }


def pending_message(db: Session, year_month: str) -> str | None:
    """그 달에 아직 남은 정산 한 문장(알림·월간 메일용) — 정산 기록이 없으면 보낼 돈, 있으면 그 뒤 바뀐 차액.
    보낼 게 없거나 두 사람이 아니면 None."""
    result = build(db, year_month)
    pending = result["remaining"] if result["settled"] is not None else result["transfer"]
    if pending is None:
        return None
    names = {u.id: u.display_name for u in user_service.list_users(db)}
    who = f"{names[pending.from_user_id]}님이 {names[pending.to_user_id]}님에게 {format_won(pending.amount)}"
    month = int(year_month[5:])
    if result["settled"] is not None:
        return f"{month}월 정산 뒤 거래가 바뀌었어요 — {who}을 더 보내면 돼요."
    return f"{month}월 부부 정산 — {who}을 보내면 끝나요."


def _transfer_dict(transfer: Transfer) -> dict:
    return {"from_user_id": transfer.from_user_id, "to_user_id": transfer.to_user_id, "amount": transfer.amount}


def settle(
    db: Session, year_month: str, seen: Transfer, *, user_id: uuid.UUID, now: datetime
) -> dict:
    """그 달을 "정산했어요"로 남긴다 — 화면이 본 금액(`seen`)이 지금 계산과 다르면 409(그 사이 거래가 바뀌었다).
    이미 정산한 달을 다시 정산하면 지금 금액으로 덮는다(차액을 보낸 뒤)."""
    current = build(db, year_month)
    if not current["available"]:
        raise SettlementUnavailableError("정산할 배우자가 없어요.")
    transfer = current["transfer"]
    if transfer is None or transfer != seen:
        raise SettlementChangedError("그 사이 이 달 거래가 바뀌어 정산할 금액이 달라졌어요. 새로고침한 뒤 다시 확인해 주세요.")
    value = json.dumps(
        {
            "from": str(transfer.from_user_id),
            "to": str(transfer.to_user_id),
            "amount": str(transfer.amount),
            "settled_at": now.isoformat(),
            "by": str(user_id),
        }
    )
    user_setting_service.set_shared_setting(db, _settled_key(year_month), value, user_id)
    return build(db, year_month)


def set_share(db: Session, year_month: str, share_user_id: uuid.UUID, pct: int, *, user_id: uuid.UUID) -> dict:
    """공통 지출 부담 비율을 그 달부터 바꾼다(`share_user_id`의 부담 %, 상대는 나머지) — 그 뒤 달에 이미 정한 비율이 있으면
    거기까지만. 이미 정산한 달이면 새 비율로 다시 계산해 차액(`remaining`)이 생길 수 있다."""
    users = user_service.list_users(db)
    if len(users) != 2:
        raise SettlementUnavailableError("정산할 배우자가 없어요.")
    if share_user_id not in {u.id for u in users}:
        raise SettlementShareUserError("가구 구성원의 비율만 정할 수 있어요.")
    user_setting_service.set_shared_setting(db, f"{SHARE_KEY_PREFIX}{year_month}", f"{share_user_id}:{pct}", user_id)
    return build(db, year_month)


def settled_in_year(db: Session, year: int) -> list[dict]:
    """그해 "정산했어요"를 남긴 달과 그때 보낸 금액(연말 결산용) — 달 순. 누가 누구에게인지는 따지지 않는다."""
    saved = user_setting_service.get_shared_settings_with_prefix(db, f"{SETTLED_KEY_PREFIX}{year}-")
    months = []
    for key in sorted(saved):
        if not saved[key]:
            continue  # 취소한 달
        try:
            amount = Decimal(json.loads(saved[key])["amount"])
        except (ValueError, KeyError, ArithmeticError):
            continue
        months.append({"year_month": key.removeprefix(SETTLED_KEY_PREFIX), "amount": amount})
    return months


def unsettle(db: Session, year_month: str, *, user_id: uuid.UUID) -> dict:
    """정산 기록을 지운다(잘못 누른 경우). 기록이 없으면 그대로."""
    if _settled(db, year_month) is not None:
        user_setting_service.set_shared_setting(db, _settled_key(year_month), "", user_id)
    return build(db, year_month)
