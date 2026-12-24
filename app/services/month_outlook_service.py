"""이번 달 앞으로 쓸 수 있는 돈 — 예상 수입에서 이미 쓴 돈·저축한 돈과 아직 나갈 돈(고정비·큰 비정기 지출·반복거래·저축 계획)을 뺀다.

실적은 period_totals, 계획은 이번 달 계획 화면과 같은 원본(cashflow_plan_service·savings_product_plan_service)을 쓴다.
실적은 오늘까지가 아니라 **그 달 전체**다 — 미리 적어 둔 이번 달 거래도 이미 정해진 돈이다. 계산(`compute`)은 순수 함수다."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.recurring_expense import RecurringExpense
from app.models.transaction import Transaction
from app.services import (
    cashflow_plan_service,
    recurring_service,
    request_cache,
    savings_product_plan_service,
    transaction_report_service,
    upcoming_expense_service,
)
from app.utils.dates import month_bounds, year_month_str
from app.utils.money import whole_won

_ZERO = Decimal("0")


@dataclass(frozen=True)
class Upcoming:
    """이번 달(1일~말일) 반복거래 중 아직 기록되지 않은 회차의 합 — 오늘 이전에 밀린 회차도 곧 나갈 돈이라 포함한다. 저축은 저축·투자 계획에 드는 것과 그 밖(비상금 등)을 나눈다."""

    income: Decimal = _ZERO
    fixed: Decimal = _ZERO
    flexible: Decimal = _ZERO  # 변동
    savings_planned: Decimal = _ZERO
    savings_other: Decimal = _ZERO


@dataclass(frozen=True)
class Outlook:
    expected_income: Decimal
    spent: Decimal
    saved: Decimal
    remaining_fixed: Decimal
    remaining_flexible: Decimal
    remaining_irregular: Decimal
    remaining_savings: Decimal
    available: Decimal  # 음수면 부족액
    days_left: int
    daily: Decimal | None  # 쓸 수 있는 돈이 음수면 None


def remaining_irregular(
    planned: dict[int | None, Decimal], paid: dict[int, Decimal], pending: dict[int, Decimal]
) -> Decimal:
    """아직 나갈 비정기 목돈. 모두 카테고리별 금액이다 — 이번 달 계획한 목돈, 이미 낸 돈, 남은 반복거래.

    카테고리마다 계획에서 남은 금액과 남은 반복거래 중 큰 쪽만 본다(경조사비를 많이 써도 명절비 몫은 남아 있다). 카테고리를
    안 고른 계획(키 None)은 무엇으로 냈는지 알 수 없어 계획에 없는 나머지 카테고리 전체와 견준다."""
    named = {c for c in planned if c is not None}
    total = sum((max(planned[c] - paid.get(c, _ZERO), pending.get(c, _ZERO), _ZERO) for c in named), _ZERO)
    other_paid = sum((amount for c, amount in paid.items() if c not in named), _ZERO)
    other_pending = sum((amount for c, amount in pending.items() if c not in named), _ZERO)
    return total + max(planned.get(None, _ZERO) - other_paid, other_pending, _ZERO)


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
    irregular: Decimal,
    days_left: int,
) -> Outlook:
    """계획과 반복거래는 같은 돈을 가리키는 일이 많아(월세 = 고정비 계획) 더하지 않고 큰 쪽만 남은 돈으로 본다."""
    expected_income = max(income_plan, income_actual + upcoming.income)
    remaining_fixed = max(fixed_plan - fixed_actual, upcoming.fixed, _ZERO)
    remaining_savings = max(savings_plan - savings_plan_actual, upcoming.savings_planned, _ZERO) + upcoming.savings_other
    available = expected_income - spent - saved - remaining_fixed - upcoming.flexible - irregular - remaining_savings
    return Outlook(
        expected_income=expected_income,
        spent=spent,
        saved=saved,
        remaining_fixed=remaining_fixed,
        remaining_flexible=upcoming.flexible,
        remaining_irregular=irregular,
        remaining_savings=remaining_savings,
        available=available,
        days_left=days_left,
        # 내림 — 반올림하면 하루 금액 × 남은 일수가 쓸 수 있는 돈을 몇 원 넘는다
        daily=whole_won(available / days_left, floor=True) if available >= 0 else None,
    )


def _planned_irregular(db: Session, year_month: str) -> dict[int | None, Decimal]:
    """이번 달 비정기 목돈 계획을 카테고리별로. 카테고리를 안 고른 항목은 이름이 같은 반복거래의 카테고리로 본다
    ("자동차보험" 계획과 "자동차보험" 매년 반복거래는 같은 돈이다)."""
    items = upcoming_expense_service.planned_lump_sums(db, year_month)
    by_name: dict[str, int] = {}
    if any(item.category_id is None for item in items):
        rows = db.query(RecurringExpense.name, RecurringExpense.category_id).filter(
            RecurringExpense.is_active.is_(True), RecurringExpense.type == "expense"
        )
        by_name = {name.strip(): category_id for name, category_id in rows}
    sums: dict[int | None, Decimal] = defaultdict(lambda: _ZERO)
    for item in items:
        sums[item.category_id if item.category_id is not None else by_name.get(item.name.strip())] += item.amount
    return dict(sums)


def _upcoming(
    db: Session, start: date, end: date, irregular_ids: set[int]
) -> tuple[Upcoming, dict[int, Decimal]]:
    """(비정기를 뺀 남은 반복 회차, 비정기 남은 반복 회차의 카테고리별 합). `irregular_ids`는 구분이 비정기가 아니어도
    비정기 계획에 넣은 카테고리(고정비 "보험료"를 1년에 한 번 내는 경우 등)."""
    sums: dict[str, Decimal] = defaultdict(lambda: _ZERO)
    irregular: dict[int, Decimal] = defaultdict(lambda: _ZERO)
    for recurring, dates in recurring_service.pending_occurrences(db, start, end):
        if recurring.type == "income":
            bucket = "income"
        elif recurring.category.is_savings or recurring.savings_product_id is not None:
            product = recurring.savings_product
            in_plan = product is None or product.product_type in savings_product_plan_service.PLAN_PRODUCT_TYPES
            bucket = "savings_planned" if in_plan else "savings_other"
        elif recurring.category.type == "irregular" or recurring.category_id in irregular_ids:
            irregular[recurring.category_id] += recurring.amount * len(dates)
            continue
        else:
            bucket = "fixed" if recurring.category.type == "fixed" else "flexible"
        sums[bucket] += recurring.amount * len(dates)
    return Upcoming(**sums), dict(irregular)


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


def _irregular_paid(db: Session, start: date, end: date, irregular_ids: set[int]) -> dict[int, Decimal]:
    """비정기 카테고리(와 비정기 계획에 넣은 카테고리)에 이번 달 낸 돈 — `_fixed_paid`처럼 환불을 빼지 않는다."""
    rows = (
        db.query(Category.id, func.sum(Transaction.amount))
        .join(Category, Transaction.category_id == Category.id)
        .filter(
            *transaction_report_service.period_expense_filters(start, end),
            Transaction.type == "expense",
            or_(Category.type == "irregular", Category.id.in_(irregular_ids)),
            Transaction.amount > 0,
        )
        .group_by(Category.id)
        .all()
    )
    return dict(rows)


@request_cache.scoped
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
    planned_irregular = _planned_irregular(db, year_month)
    irregular_ids = {c for c in planned_irregular if c is not None}
    upcoming, irregular_pending = _upcoming(db, start, end, irregular_ids)
    irregular_paid = _irregular_paid(db, start, end, irregular_ids)
    outlook = compute(
        income_plan=plan["income"]["planned"],
        income_actual=totals["income"],
        spent=totals["expense"],
        fixed_plan=plan["fixed"]["planned"],
        fixed_actual=_fixed_paid(db, start, end),
        savings_plan=savings_plan,
        savings_plan_actual=saved - outside_plan,
        saved=saved,
        upcoming=upcoming,
        irregular=remaining_irregular(planned_irregular, irregular_paid, irregular_pending),
        days_left=(end - today).days + 1,
    )
    return {"year_month": year_month, **vars(outlook)}
