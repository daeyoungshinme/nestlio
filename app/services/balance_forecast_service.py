"""며칠 안에 나갈 돈 때문에 모자라게 될 통장 — 홈 "통장 잔액" 한 줄. 안내 전용, DB 쓰기 없음.

앱의 계좌 잔액(`account_service.balances_for`)에는 미래 날짜로 미리 적은 거래도 들어 있다. 그래서 오늘 뒤 거래를 도로 빼 오늘
잔액을 구한 다음, 그 거래와 아직 기록 안 된 반복거래를 날짜 순으로 다시 얹어 본다. 신용카드로 내는 것은 그날 통장에서 나가지
않으므로 보지 않는다(카드 결제 예정액은 다루지 않는다).
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.card import Card
from app.models.recurring_expense import RecurringExpense
from app.models.transaction import Transaction
from app.services import account_service, recurring_service
from app.utils.dates import today_kst

HORIZON_DAYS = 7
_OVERDUE_DAYS = 31  # 자동 기록이 밀린 회차도 곧 나갈 돈이다
_ZERO = Decimal("0")


@dataclass(frozen=True)
class Flow:
    on: date
    name: str
    amount: Decimal  # 들어오면 +, 나가면 -


def compute(balance: Decimal, flows: list[Flow]) -> dict | None:
    """오늘 잔액에 예정 입출금을 날짜 순으로 더해 처음 0 아래로 내려가는 날과 가장 많이 모자라는 금액. 모자라지 않으면 None.
    같은 날은 들어오는 돈을 먼저 본다. 이미 0 이하인 통장(마이너스통장이거나 잔액을 안 맞춘 계좌)은 판단하지 않는다."""
    if balance <= 0:
        return None
    running = lowest = balance
    short_on: date | None = None
    for flow in sorted(flows, key=lambda f: (f.on, f.amount < 0)):
        running += flow.amount
        lowest = min(lowest, running)
        if short_on is None and running < 0:
            short_on = flow.on
    if short_on is None:
        return None
    outgoing = [f for f in flows if f.amount < 0]
    return {
        "balance": balance,
        "short_on": short_on,
        "short_by": -lowest,
        "outgoing_total": -sum((f.amount for f in outgoing), _ZERO),
        "outgoing_count": len(outgoing),
        "largest_outgoing_name": min(outgoing, key=lambda f: f.amount).name,
    }


def _withdrawal_account_id(recurring: RecurringExpense) -> int | None:
    """그날 바로 돈이 드나드는 계좌 — 체크카드면 카드의 결제계좌, 신용카드면 없음(자동 기록과 같은 활성 기준)."""
    if recurring.card is not None and recurring.card.is_active:
        return recurring.card.payment_account_id if recurring.card.card_type == "debit" else None
    return recurring.account_id


def build(db: Session, today: date | None = None) -> list[dict]:
    """일주일 안에 모자라게 될 활성 통장(현금 제외), 빠른 날짜 순."""
    today = today or today_kst()
    end = today + timedelta(days=HORIZON_DAYS)
    accounts = [a for a in account_service.list_accounts(db) if a.account_type != "cash"]
    if not accounts:
        return []
    ids = [a.id for a in accounts]

    flows: dict[int, list[Flow]] = defaultdict(list)
    for recurring, dates in recurring_service.pending_occurrences(db, today - timedelta(days=_OVERDUE_DAYS), end):
        account_id = _withdrawal_account_id(recurring)
        if account_id is not None:
            signed = recurring.amount if recurring.type == "income" else -recurring.amount
            flows[account_id].extend(Flow(max(d, today), recurring.name, signed) for d in dates)

    future_net: dict[int, Decimal] = defaultdict(lambda: _ZERO)
    future = (
        db.query(
            Transaction.account_id,
            Transaction.type,
            Transaction.amount,
            Transaction.transaction_date,
            func.coalesce(Transaction.description, ""),
            Card.card_type,
        )
        .outerjoin(Card, Transaction.card_id == Card.id)
        .filter(Transaction.account_id.in_(ids), Transaction.transaction_date > today)
    )
    for account_id, type_, amount, on, description, card_type in future:
        signed = amount if type_ == "income" else -amount
        future_net[account_id] += signed
        if on <= end and card_type != "credit":
            flows[account_id].append(Flow(on, description.strip() or "미리 적은 내역", signed))

    if not flows:
        return []
    balances = account_service.balances_for(db, ids)
    result = []
    for account in accounts:
        shortage = compute(balances[account.id] - future_net[account.id], flows[account.id])
        if shortage is not None:
            result.append({"account_id": account.id, "account_name": account.name, **shortage})
    return sorted(result, key=lambda r: r["short_on"])
