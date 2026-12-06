"""이번 달 앞으로 쓸 수 있는 돈 — 예상 수입에서 이미 쓴 돈·저축한 돈과 아직 나갈 돈(고정비·반복거래·저축 계획)을 뺀다.

실적은 period_totals, 계획은 이번 달 계획 화면과 같은 원본(cashflow_plan_service·savings_product_plan_service)을 쓴다.
실적은 오늘까지가 아니라 **그 달 전체**다 — 미리 적어 둔 이번 달 거래도 이미 정해진 돈이다. 계산(`compute`)은 순수 함수다."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.transaction import Transaction
from app.services import (
    cashflow_plan_service,
    recurring_service,
    savings_product_plan_service,
    transaction_report_service,
)
from app.utils.dates import month_bounds, year_month_str
from app.utils.money import whole_won

_ZERO = Decimal("0")


@dataclass(frozen=True)
class Upcoming:
    """이번 달(1일~말일) 반복거래 중 아직 기록되지 않은 회차의 합 — 오늘 이전에 밀린 회차도 곧 나갈 돈이라 포함한다. 저축은 저축·투자 계획에 드는 것과 그 밖(비상금 등)을 나눈다."""

    income: Decimal = _ZERO
    fixed: Decimal = _ZERO
    flexible: Decimal = _ZERO  # 변동·비정기
    savings_planned: Decimal = _ZERO
    savings_other: Decimal = _ZERO


@dataclass(frozen=True)
class Outlook:
    expected_income: Decimal
    spent: Decimal
    saved: Decimal
    remaining_fixed: Decimal
    remaining_flexible: Decimal
    remaining_savings: Decimal
    available: Decimal  # 음수면 부족액
    days_left: int
    daily: Decimal | None  # 쓸 수 있는 돈이 음수면 None


def compute(
    *,
    income_plan: Decimal,
    income_actual: Decimal,
    spent: Decimal,
    fixed_plan: Decimal,
    fixed_actual: Decimal,
    savings_plan: Decimal,
    savings_plan_actual: Decimal,
    saved: Decimal,
    upcoming: Upcoming,
    days_left: int,
) -> Outlook:
    """계획과 반복거래는 같은 돈을 가리키는 일이 많아(월세 = 고정비 계획) 더하지 않고 큰 쪽만 남은 돈으로 본다."""
    expected_income = max(income_plan, income_actual + upcoming.income)
    remaining_fixed = max(fixed_plan - fixed_actual, upcoming.fixed, _ZERO)
    remaining_savings = max(savings_plan - savings_plan_actual, upcoming.savings_planned, _ZERO) + upcoming.savings_other
    available = expected_income - spent - saved - remaining_fixed - upcoming.flexible - remaining_savings
    return Outlook(
        expected_income=expected_income,
        spent=spent,
        saved=saved,
        remaining_fixed=remaining_fixed,
        remaining_flexible=upcoming.flexible,
        remaining_savings=remaining_savings,
        available=available,
        days_left=days_left,
        # 내림 — 반올림하면 하루 금액 × 남은 일수가 쓸 수 있는 돈을 몇 원 넘는다
        daily=whole_won(available / days_left, floor=True) if available >= 0 else None,
    )


def _upcoming(db: Session, start: date, end: date) -> Upcoming:
    sums: dict[str, Decimal] = defaultdict(lambda: _ZERO)
    for recurring, dates in recurring_service.pending_occurrences(db, start, end):
        if recurring.type == "income":
            bucket = "income"
        elif recurring.category.is_savings or recurring.savings_product_id is not None:
            product = recurring.savings_product
            in_plan = product is None or product.product_type in savings_product_plan_service.PLAN_PRODUCT_TYPES
            bucket = "savings_planned" if in_plan else "savings_other"
        else:
            bucket = "fixed" if recurring.category.type == "fixed" else "flexible"
        sums[bucket] += recurring.amount * len(dates)
    return Upcoming(**sums)


def _saved_total(db: Session, start: date, end: date) -> Decimal:
    """저축으로 보는 지출 거래 전부 — 상품 연결 없이 저축 카테고리로만 적은 것도 포함."""
    total = (
        db.query(func.sum(Transaction.amount))
        .filter(
            Transaction.type == "expense",
            Transaction.transaction_date >= start,
            Transaction.transaction_date <= end,
            transaction_report_service.is_savings_transaction(),
        )
        .scalar()
    )
    return total or _ZERO


def _fixed_paid(db: Session, start: date, end: date) -> Decimal:
    """계획을 채운 고정비 — 환불을 빼지 않은 낸 돈. 순액으로 보면 고정비 환불(보험료 환급 등)이 `spent`에서 빠지는
    만큼 "아직 낼 고정비"로 다시 잡혀, 돌려받은 돈이 쓸 수 있는 돈에 반영되지 않는다."""
    total = (
        db.query(func.sum(Transaction.amount))
        .join(Category, Transaction.category_id == Category.id)
        .filter(
            *transaction_report_service.period_expense_filters(start, end),
            Transaction.type == "expense",
            Category.type == "fixed",
            Transaction.amount > 0,
        )
        .scalar()
    )
    return total or _ZERO


def build(db: Session, today: date) -> dict:
    """이번 달 전망. 수입 계획도 기록도 없으면 expected_income이 0이라 화면이 숨긴다."""
    start, end = month_bounds(today)
    year_month = year_month_str(today)
    totals = transaction_report_service.period_totals(db, start, end)
    plan = cashflow_plan_service.compute_summary(cashflow_plan_service.list_items(db, year_month))
    savings_plan, _ = savings_product_plan_service.plan_totals_for_month(db, year_month)
    saved = _saved_total(db, start, end)
    # 계획 밖 상품(비상금·부동산) 납입은 계획을 채운 게 아니고, 상품 없이 적은 저축·비활성화한 적금의 납입은 채운
    # 것으로 본다.
    outside_plan = savings_product_plan_service.outside_plan_deposits_for_month(db, year_month)
    outlook = compute(
        income_plan=plan["income"]["planned"],
        income_actual=totals["income"],
        spent=totals["expense"],
        fixed_plan=plan["fixed"]["planned"],
        fixed_actual=_fixed_paid(db, start, end),
        savings_plan=savings_plan,
        savings_plan_actual=saved - outside_plan,
        saved=saved,
        upcoming=_upcoming(db, start, end),
        days_left=(end - today).days + 1,
    )
    return {"year_month": year_month, **vars(outlook)}
