"""매달 손으로 적고 있는 거래 중 반복거래로 등록할 만한 것 — 반복 내역 관리가 채워진 등록 폼을 열어 준다.

같은 내용(메모에서 날짜·기호를 뗀 이름)이 최근 몇 달 **한 달에 딱 한 번씩**, 비슷한 날짜에 비슷한 금액으로 이어지면 후보다.
절감 점검의 정기결제 감지(`spending_review_service.unregistered_recurring_opportunities`)는 "줄일 돈"을 찾는 규칙이라
월세·보험료·수입을 빼지만, 여기서는 적는 수고를 더는 게 목적이라 모두 본다. 읽기 전용."""

import re
import statistics
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.config import settings
from app.models.category import Category
from app.models.loan import Loan
from app.models.recurring_expense import RecurringExpense
from app.models.transaction import Transaction
from app.services import loan_repayment_service
from app.services.spending_review_service import normalize_description
from app.utils.dates import first_monthly_date_on_or_after, recent_month_starts, shift_month
from app.utils.money import whole_won

# 달마다 이보다 더 벌어진 날짜에 적혔으면 정해진 날에 나가는 돈이 아니다(주말·공휴일로 며칠 밀리는 것까지만).
_MAX_DAY_SPREAD = 7
# 고정비·수입은 공과금·상여처럼 금액이 흔들려도 정해진 돈이다. 그 밖(변동·비정기)은 정기결제 감지와 같은 폭만.
_FIXED_TOLERANCE = Decimal("0.5")
_NAME_MAX = 150  # RecurringExpense.name


def _day_spread(days: list[int]) -> int:
    """날짜들이 벌어진 폭 — 말일과 1일은 붙어 있는 날로 센다."""
    ordered = sorted(set(days))
    gaps = [b - a for a, b in zip(ordered, ordered[1:] + [ordered[0] + 31], strict=True)]
    return 31 - max(gaps)


def _usual_day(days: list[int]) -> int:
    """가장 자주 나간 날, 매번 다르면 가운데 날."""
    day, count = Counter(days).most_common(1)[0]
    return day if count > 1 else statistics.median_low(days)


def _clean_name(description: str) -> str:
    """'관리비 12월' → '관리비' — 그대로 두면 자동 기록이 매달 12월로 적힌다."""
    name = " ".join(re.sub(r"\d+\s*(월분|월|일|회차|회)", " ", description).split())
    return (name or description.strip())[:_NAME_MAX]


def _close(a: Decimal, b: Decimal, tolerance: Decimal) -> bool:
    return abs(a - b) <= b * tolerance


def list_candidates(db: Session, today: date) -> list[dict]:
    months = recent_month_starts(today, settings.recurring_detect_window_months)
    rows = (
        db.query(
            Transaction.id,
            Transaction.type,
            Transaction.category_id,
            Transaction.amount,
            Transaction.transaction_date,
            Transaction.description,
        )
        .filter(
            Transaction.transaction_date.between(months[0], today),
            Transaction.recurring_expense_id.is_(None),
            Transaction.split_of_id.is_(None),
            Transaction.amount > 0,  # 환불 제외
            Transaction.description.is_not(None),
        )
        .order_by(Transaction.transaction_date, Transaction.id)
        .all()
    )
    groups = defaultdict(list)
    for row in rows:
        key = normalize_description(row.description)
        if key:
            groups[(row.type, key)].append(row)
    groups = {key: txs for key, txs in groups.items() if len(txs) >= settings.recurring_detect_min_months}
    if not groups:
        return []

    categories = {c.id: c for c in db.query(Category).filter(Category.is_active.is_(True))}
    registered = db.query(RecurringExpense).all()
    # 중지한 반복거래도 이름이 같으면 다시 권하지 않는다 — 일부러 끈 것이다.
    names = {(r.type, normalize_description(r.name)) for r in registered}
    tolerance = Decimal(str(settings.recurring_detect_tolerance_pct)) / 100
    this_month, last_month = months[-1], shift_month(today, -1)

    found = []
    for (type_, key), txs in groups.items():
        latest = txs[-1]
        category = categories.get(latest.category_id)
        if category is None or (type_, key) in names:
            continue
        by_month = Counter((t.transaction_date.year, t.transaction_date.month) for t in txs)
        if len(by_month) < settings.recurring_detect_min_months or max(by_month.values()) > 1:
            continue
        if latest.transaction_date < last_month:  # 끊긴 결제
            continue
        days = [t.transaction_date.day for t in txs]
        if _day_spread(days) > _MAX_DAY_SPREAD:
            continue
        amounts = [t.amount for t in txs]
        median = Decimal(statistics.median(amounts))
        allowed = _FIXED_TOLERANCE if type_ == "income" or category.type == "fixed" else tolerance
        if not all(_close(a, median, allowed) for a in amounts):
            continue
        # 이름을 바꿔 등록했으면 메모가 달라 위 이름 비교에 안 걸린다 — 같은 카테고리·비슷한 금액이면 이미 등록한 것으로 본다.
        if any(
            r.is_active and r.type == type_ and r.category_id == category.id and _close(r.amount, median, tolerance)
            for r in registered
        ):
            continue
        varies = amounts[-1] != amounts[-2]
        day = _usual_day(days)
        # 이번 달 것을 이미 적었으면 다음 달부터 — 같은 달에 두 번 기록되지 않게.
        start_from = shift_month(today, 1) if latest.transaction_date >= this_month else today
        found.append(
            {
                "latest_id": latest.id,
                "name": _clean_name(latest.description),
                "type": type_,
                "category_id": category.id,
                "category_name": category.name,
                "amount": whole_won(sum(amounts[-3:]) / 3) if varies else amounts[-1],
                "amount_varies": varies,
                "day_of_month": day,
                "month_count": len(by_month),
                "start_date": first_monthly_date_on_or_after(start_from, [day]),
            }
        )
    if not found:
        return []
    latest_by_id = {
        t.id: t for t in db.query(Transaction).filter(Transaction.id.in_([row["latest_id"] for row in found]))
    }
    out = []
    for row in found:
        latest_id = row.pop("latest_id")
        out.append(row | _carried_fields(db, latest_by_id[latest_id]))
    return sorted(out, key=lambda row: (row["start_date"], row["name"]))


def _carried_fields(db: Session, tx: Transaction) -> dict:
    """가장 최근 거래에서 이어받을 칸 — 그 사이 비활성이 된 것은 비운다(등록이 400으로 막히지 않게)."""
    card = tx.card if tx.card is not None and tx.card.is_active else None
    loan = db.get(Loan, tx.loan_id) if tx.loan_id is not None else None
    return {
        "card_id": card.id if card else None,
        "account_id": tx.account_id if tx.account is not None and tx.account.is_active else None,
        "payment_method": tx.payment_method,
        "owner_user_id": tx.owner_user_id if tx.owner is not None and tx.owner.removed_at is None else None,
        "savings_product_id": (
            tx.savings_product_id if tx.savings_product is not None and tx.savings_product.is_active else None
        ),
        "loan_id": tx.loan_id if loan_repayment_service.is_linkable(loan) else None,
        "tags": tx.tags,
    }
