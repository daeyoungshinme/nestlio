"""두 번 적은 것 같은 내역 찾기 — 직접 적은 지출이 카드 내역 CSV로 또 들어오거나, 부부가 같은 지출을 각자 적은 경우.

CSV 가져오기는 같은 날·같은 금액이어도 메모가 비슷해야 같은 거래로 본다("점심"과 "김밥천국"은 두 건으로 남는다). 여기서는
더 넓게 후보를 찾아 **사람이 고르게** 한다 — 자동으로 지우지 않는다. 지우기는 보통 거래 삭제(30일 안 되돌리기)이고,
"둘 다 맞아요"로 넘긴 쌍은 `DuplicateDismissal`에 남겨 다시 묻지 않는다."""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import InvalidInputError, NotFoundError
from app.models.duplicate_dismissal import DuplicateDismissal
from app.models.recurring_expense import RecurringExpense
from app.models.transaction import Transaction
from app.services.transaction_import_parsing import normalize_memo, similar_memo
from app.utils.kr_holidays import MAX_SHIFT_DAYS

# 왜 후보인지 — 가져온 내역과 겹침 / 반복거래 자동 기록과 겹침 / 두 사람이 각자 적음 / 한 사람이 비슷한 메모로 두 번 적음
DuplicateReason = Literal["imported", "recurring", "both_recorded", "similar_memo"]

# 살펴보는 기간. 한 해 치 정산·연말정산을 한 번에 정리할 수 있게 1년
LOOKBACK_DAYS = 365
# 한 번에 보여 주는 쌍 수 — 정리하면 다음 쌍이 이어서 나온다
MAX_PAIRS = 50
# 카드사 매입일은 쓴 날과 하루쯤 다르고, 자동이체는 주말·연휴에 며칠 밀린다
_IMPORT_GAP = 1
_RECURRING_GAP = 3
# 손으로 적은 날과 아직 기록 안 된 반복거래 기한이 이만큼 안이면 같은 회차로 본다(매주는 옆 회차와 헷갈리지 않게 좁다)
_UPCOMING_GAP = {"weekly": 3}
_UPCOMING_GAP_DEFAULT = 7
# 메모가 비슷할 때 같은 돈으로 볼 금액 차이 — 금액이 매번 다른 반복거래(관리비 등)는 넓게
_UPCOMING_TOLERANCE, _UPCOMING_VARIES_TOLERANCE = Decimal("0.1"), Decimal("0.5")
# 같은 금액이 같은 날 두 번인 날이 이만큼이면 버릇(왕복 버스비 등)으로 보고 묻지 않는다
_HABIT_DAYS = 3


class DuplicateTransactionNotFoundError(NotFoundError):
    pass


class InvalidDuplicatePairError(InvalidInputError):
    pass


@dataclass(frozen=True)
class _Row:
    id: int
    day: date
    memo: str
    category_id: int
    card_id: int | None
    user_id: object
    source: str
    split_root: int


@dataclass(frozen=True)
class DuplicatePair:
    reason: DuplicateReason
    first: Transaction
    second: Transaction


def _same_memo(a: _Row, b: _Row) -> bool:
    """메모가 비슷하거나, 둘 다 비었고 카테고리가 같다."""
    if not a.memo and not b.memo:
        return a.category_id == b.category_id
    return similar_memo(a.memo, b.memo)


def duplicate_reason(a: _Row, b: _Row) -> DuplicateReason | None:
    """구분·금액이 같은 두 거래가 같은 돈을 두 번 적은 것 같으면 그 까닭, 아니면 None."""
    if a.split_root == b.split_root:
        return None  # 한 거래를 나눈 조각들이다(`transaction_split_service`)
    if a.card_id is not None and b.card_id is not None and a.card_id != b.card_id:
        return None  # 서로 다른 카드로 낸 돈이다
    gap = abs((a.day - b.day).days)
    if a.source != b.source:
        recurring = "recurring" in (a.source, b.source)
        if gap > (_RECURRING_GAP if recurring else _IMPORT_GAP):
            return None
        return "recurring" if recurring else "imported"
    if a.source != "manual":
        return None  # 가져오기는 파일 안·기존 거래와의 중복을 이미 걸렀고, 반복거래끼리는 서로 다른 항목이다
    if a.user_id != b.user_id:
        return "both_recorded" if gap == 0 or (gap == 1 and _same_memo(a, b)) else None
    return "similar_memo" if gap == 0 and _same_memo(a, b) else None


def _candidates(rows: list[_Row]) -> Iterator[tuple[DuplicateReason, _Row, _Row]]:
    """구분·금액이 같은 거래(날짜순)에서 나오는 후보 쌍. 사람이 적은 것끼리의 쌍이 여러 날 되풀이되면 버릇으로 보고 뺀다."""
    pairs: list[tuple[DuplicateReason, _Row, _Row]] = []
    for i, a in enumerate(rows):
        for b in rows[i + 1 :]:
            if (b.day - a.day).days > _RECURRING_GAP:
                break
            if (reason := duplicate_reason(a, b)) is not None:
                pairs.append((reason, a, b))
    days: dict[str, set[date]] = defaultdict(set)
    for reason, a, _ in pairs:
        days[reason].add(a.day)
    for reason, a, b in pairs:
        if reason in ("both_recorded", "similar_memo") and len(days[reason]) >= _HABIT_DAYS:
            continue
        yield reason, a, b


def _load_buckets(db: Session, today: date, *conditions) -> dict[tuple, list[_Row]]:
    """최근 1년의 거래를 (구분, 금액)별로 날짜순으로. 환불(음수)과 0원은 보지 않는다."""
    columns = (
        Transaction.id, Transaction.type, Transaction.amount, Transaction.transaction_date, Transaction.description,
        Transaction.category_id, Transaction.card_id, Transaction.user_id, Transaction.source,
        func.coalesce(Transaction.split_of_id, Transaction.id),
    )
    buckets: dict[tuple, list[_Row]] = defaultdict(list)
    for tx_id, type_, amount, day, memo, *rest in db.execute(
        select(*columns)
        .where(
            Transaction.transaction_date >= today - timedelta(days=LOOKBACK_DAYS), Transaction.amount > 0, *conditions
        )
        .order_by(Transaction.transaction_date, Transaction.id)
    ):
        buckets[(type_, amount)].append(_Row(tx_id, day, normalize_memo(memo), *rest))
    return buckets


def _closeness(pair: tuple[DuplicateReason, _Row, _Row]) -> tuple:
    """날짜가 가깝고 메모가 비슷한 쌍이 먼저."""
    _, a, b = pair
    return abs((a.day - b.day).days), not _same_memo(a, b), a.id, b.id


def find_pairs(db: Session, *, today: date) -> tuple[list[DuplicatePair], int]:
    """최근 1년의 후보 쌍(최근 날짜부터 `MAX_PAIRS`개)과 전체 쌍 수. 한 거래는 가장 그럴듯한 쌍 하나에만 든다 — 세 건이
    겹치면 하나를 정리한 뒤 나머지가 다시 쌍으로 나온다."""
    buckets = _load_buckets(db, today)
    dismissed = {tuple(row) for row in db.execute(select(DuplicateDismissal.first_id, DuplicateDismissal.second_id))}

    found = [
        (reason, a, b)
        for rows in buckets.values()
        if len(rows) > 1
        for reason, a, b in _candidates(rows)
        if _key(a.id, b.id) not in dismissed
    ]
    found.sort(key=_closeness)
    used: set[int] = set()
    chosen = []
    for reason, a, b in found:
        if a.id in used or b.id in used:
            continue
        used |= {a.id, b.id}
        chosen.append((reason, a, b))
    chosen.sort(key=lambda p: (p[2].day, p[2].id), reverse=True)

    shown = chosen[:MAX_PAIRS]
    ids = [row.id for _, a, b in shown for row in (a, b)]
    by_id = {tx.id: tx for tx in db.query(Transaction).filter(Transaction.id.in_(ids))} if ids else {}
    pairs = [
        DuplicatePair(reason, by_id[a.id], by_id[b.id]) for reason, a, b in shown if a.id in by_id and b.id in by_id
    ]
    return pairs, len(chosen)


def find_for(db: Session, tx_id: int, *, today: date) -> DuplicatePair | None:
    """방금 적은 거래와 겹쳐 보이는 거래(가장 그럴듯한 하나) — 저장 직후 안내용. `find_pairs`와 같은 기준이라 버릇처럼
    되풀이되는 지출은 묻지 않는다."""
    tx = db.get(Transaction, tx_id)
    if tx is None:
        raise DuplicateTransactionNotFoundError("거래 내역을 찾을 수 없습니다.")
    buckets = _load_buckets(db, today, Transaction.type == tx.type, Transaction.amount == tx.amount)
    dismissed = {
        tuple(row)
        for row in db.execute(
            select(DuplicateDismissal.first_id, DuplicateDismissal.second_id).where(
                or_(DuplicateDismissal.first_id == tx_id, DuplicateDismissal.second_id == tx_id)
            )
        )
    }
    found = [
        pair
        for rows in buckets.values()
        for pair in _candidates(rows)
        if tx_id in (pair[1].id, pair[2].id) and _key(pair[1].id, pair[2].id) not in dismissed
    ]
    if not found:
        return None
    reason, a, b = min(found, key=_closeness)
    first, second = db.get(Transaction, a.id), db.get(Transaction, b.id)
    return DuplicatePair(reason, first, second) if first is not None and second is not None else None


def _upcoming_closeness(tx: Transaction, recurring: RecurringExpense) -> tuple | None:
    """거래가 반복거래의 다음 회차와 같은 돈 같으면 가까운 정도(작을수록 가깝다), 아니면 None. 같은 카테고리에 금액이
    같거나, 이름과 메모가 비슷하고 금액도 비슷해야 한다."""
    if recurring.type != tx.type or tx.amount <= 0:
        return None
    gap = abs((recurring.next_post_date - tx.transaction_date).days)  # 주말·공휴일이면 옮겨 적는 날
    if gap > _UPCOMING_GAP.get(recurring.frequency, _UPCOMING_GAP_DEFAULT):
        return None
    tolerance = _UPCOMING_VARIES_TOLERANCE if recurring.amount_varies else _UPCOMING_TOLERANCE
    same_name = similar_memo(normalize_memo(tx.description), normalize_memo(recurring.name))
    close_amount = abs(tx.amount - recurring.amount) <= recurring.amount * tolerance
    same_amount = recurring.category_id == tx.category_id and tx.amount == recurring.amount
    return (gap, not same_name, recurring.id) if same_amount or (same_name and close_amount) else None


def match_upcoming(db: Session, txs: list[Transaction]) -> list[tuple[Transaction, RecurringExpense]]:
    """곧 자동으로 기록될 반복거래의 다음 회차와 같은 돈 같은 거래들(가까운 것부터 짝짓기 — 거래도 회차도 한 번씩만).
    그대로 두면 예정일에 또 적힌다 — 화면이 이번 회차를 건너뛸지 묻는다(`recurring_service.skip_next`)."""
    if not txs:
        return []
    days = [tx.transaction_date for tx in txs]
    upcoming = (
        db.query(RecurringExpense)
        .filter(
            RecurringExpense.is_active.is_(True),
            RecurringExpense.next_due_date.between(
                min(days) - timedelta(days=_UPCOMING_GAP_DEFAULT + MAX_SHIFT_DAYS),
                max(days) + timedelta(days=_UPCOMING_GAP_DEFAULT + MAX_SHIFT_DAYS),
            ),
            or_(RecurringExpense.end_date.is_(None), RecurringExpense.next_due_date <= RecurringExpense.end_date),
        )
        .all()
    )
    found = [
        (closeness, tx.id, tx, recurring)
        for recurring in upcoming
        for tx in txs
        if (closeness := _upcoming_closeness(tx, recurring)) is not None
    ]
    found.sort(key=lambda m: m[:2])
    used_txs: set[int] = set()
    used_recurring: set[int] = set()
    pairs = []
    for _, tx_id, tx, recurring in found:
        if tx_id in used_txs or recurring.id in used_recurring:
            continue
        used_txs.add(tx_id)
        used_recurring.add(recurring.id)
        pairs.append((tx, recurring))
    return pairs


def find_upcoming_recurring(db: Session, tx_id: int) -> RecurringExpense | None:
    """방금 손으로 적은 거래와 같은 돈 같은 반복거래의 다음 회차(`match_upcoming`). 가져온 거래는 가져오기 결과가 한꺼번에
    알려 주므로 여기서는 찾지 않는다."""
    tx = db.get(Transaction, tx_id)
    if tx is None:
        raise DuplicateTransactionNotFoundError("거래 내역을 찾을 수 없습니다.")
    matches = match_upcoming(db, [tx]) if tx.source == "manual" else []
    return matches[0][1] if matches else None


def _key(a: int, b: int) -> tuple[int, int]:
    return (a, b) if a < b else (b, a)


def dismiss(db: Session, first_id: int, second_id: int) -> None:
    """이 쌍은 서로 다른 거래라고 기억한다. 이미 넘긴 쌍이면 그대로 둔다(두 사람이 동시에 눌러도)."""
    if first_id == second_id:
        raise InvalidDuplicatePairError("서로 다른 두 내역을 골라 주세요.")
    first_id, second_id = _key(first_id, second_id)
    if len(db.scalars(select(Transaction.id).where(Transaction.id.in_((first_id, second_id)))).all()) != 2:
        raise DuplicateTransactionNotFoundError("내역을 찾을 수 없습니다. 새로고침한 뒤 다시 시도해 주세요.")
    if db.get(DuplicateDismissal, (first_id, second_id)) is not None:
        return
    try:
        with db.begin_nested():
            db.add(DuplicateDismissal(first_id=first_id, second_id=second_id))
    except IntegrityError:
        pass  # 그 사이 배우자가 먼저 넘겼거나 한쪽을 지웠다 — 어느 쪽이든 다시 나오지 않는다
    db.commit()
