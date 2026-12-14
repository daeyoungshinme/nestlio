"""다가오는 큰 지출 — 다음 달부터 몇 달 안에 올 비정기 지출을 미리 모아 보인다(명절·자동차세·연납 보험 등).

네 곳에서 찾고 같은 돈은 한 번만 센다: 연간계획의 비정기 항목(몇 달에만 있는 것), 매년 반복거래, 연납 보험의 갱신일, 그리고 계획에도 반복거래에도
없는 **작년 같은 달**의 비정기 지출(설·추석은 음력 날짜에 맞춘다). 이번 달 안의 일은 `month_outlook_service`가 본다."""

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy import func
from sqlalchemy.orm import Session, aliased

from app.config import settings
from app.models.annual_plan_item import AnnualPlanItem
from app.models.category import Category
from app.models.insurance_policy import InsurancePolicy
from app.models.recurring_expense import RecurringExpense
from app.models.transaction import Transaction
from app.services import annual_plan_service, insurance_service, recurring_service
from app.services.spending_review_service import is_insurance_category
from app.services.transaction_report_service import period_expense_filters
from app.utils import lunar_holidays
from app.utils.dates import month_bounds, shift_month, year_month_str
from app.utils.money import whole_won

UpcomingSource = Literal["plan", "recurring", "insurance", "last_year"]
# 보험·작년 기준 항목을 계획에 넣는 길 — add=바로 넣기, start_plan=그해 계획이 비어 있어 새해 계획부터(항목이 하나라도 있으면
# 마법사가 막힌다). None이면 그 달 계획에 이미 금액이 있다(매달 나눠 잡은 예산).
PlanAction = Literal["add", "start_plan"]

# 계획에 아직 없을 수 있어 "계획에 넣기"를 권하는 출처
_PLANNABLE = ("insurance", "last_year")

MONTHS_AHEAD = 3
# 명절이 작년과 다른 달로 옮겨 올 수 있어 작년 거래를 앞뒤로 넉넉히 읽는다(설·추석은 해마다 최대 19일 움직인다)
_HOLIDAY_MARGIN = timedelta(days=20)
# 이보다 여러 달에 금액이 있는 계획 항목은 매달 나눠 잡은 예산(평균·할부)이지 한 번에 나갈 돈이 아니다 — 분기마다 내는 것까지
_ONE_OFF_MAX_MONTHS = 4


@dataclass(frozen=True)
class UpcomingExpense:
    source: UpcomingSource
    name: str
    amount: Decimal
    category_id: int | None = None
    due_date: date | None = None  # 매년 반복거래·보험만 날짜를 안다
    memo: str | None = None  # 작년 지출 중 가장 큰 것의 메모
    plan_action: PlanAction | None = None  # insurance·last_year만


def monthly_reserve(totals: list[Decimal]) -> Decimal:
    """다음 달부터의 달별 합(`totals`)을 모자라지 않게 내려면 이번 달부터 매달 떼어 둘 금액 — n달 뒤 지출까지 n번 모은다."""
    best = cumulative = Decimal("0")
    for months, total in enumerate(totals, start=1):
        cumulative += total
        best = max(best, cumulative / months)
    return whole_won(best)


def planned_lump_sums(db: Session, year_month: str) -> list[UpcomingExpense]:
    """그 달 비정기 계획 중 한 번에 나갈 돈. 매달 나눠 잡은 예산·할부·반복거래 연동 항목은 뺀다(이번 달 남은 돈도 이 기준을
    쓴다)."""
    result = []
    for item, amount in annual_plan_service.monthly_targets_for_month(db, year_month):
        if item.section != "irregular" or item.recurring_expense_id is not None or item.installment_total is not None:
            continue
        if amount <= 0 or sum(1 for t in item.monthly_targets if t.target_amount > 0) > _ONE_OFF_MAX_MONTHS:
            continue
        result.append(UpcomingExpense("plan", item.name, amount, item.category_id))
    return result


def _recurring(db: Session, start: date, end: date) -> list[UpcomingExpense]:
    return [
        UpcomingExpense("recurring", rec.name, rec.amount, rec.category_id, due_date=day)
        for rec, days in recurring_service.occurrences_in_range(db, start, end)
        if rec.frequency == "yearly"
        and rec.type == "expense"
        and not rec.category.is_savings
        and rec.savings_product_id is None
        for day in days
    ]


def _insurance_category_id(db: Session) -> int | None:
    """연납 보험료를 적을 비정기 카테고리("자동차세/보험료"). 매달 내는 보험료용 고정비 카테고리는 쓰지 않는다."""
    categories = (
        db.query(Category)
        .filter(Category.type == "irregular", Category.kind == "expense", Category.is_active.is_(True))
        .order_by(Category.sort_order, Category.id)
    )
    return next((c.id for c in categories if is_insurance_category(c.name, c.benchmark_group)), None)


def _insurance(db: Session, start: date) -> list[UpcomingExpense]:
    """그 달이 갱신 달인 연납 보험료를 하나로 모은 것. 활성 반복거래에 연결한 계약은 반복거래가 맡는다."""
    due: list[tuple[date, InsurancePolicy]] = []
    for policy in insurance_service.list_policies(db):
        renewal = policy.next_renewal_date
        if policy.payment_frequency != "yearly" or renewal is None or renewal.month != start.month:
            continue
        day = min(renewal.replace(day=1, year=start.year) + timedelta(days=renewal.day - 1), month_bounds(start)[1])
        # 자동차보험의 만기는 끝이 아니라 갱신일(의 전날)이라 보지 않는다
        ends = () if policy.policy_type == "auto" else (policy.payment_end_date, policy.coverage_end_date)
        if any(end is not None and end < day for end in ends):
            continue
        recurring = db.get(RecurringExpense, policy.recurring_expense_id) if policy.recurring_expense_id else None
        if recurring is None or not recurring.is_active:
            due.append((day, policy))
    if not due:
        return []
    due.sort(key=lambda d: (-d[1].premium_amount, d[1].id))
    name = due[0][1].name + (f" 외 {len(due) - 1}건" if len(due) > 1 else "")
    total = sum((policy.premium_amount for _, policy in due), Decimal("0"))
    return [UpcomingExpense("insurance", name, total, _insurance_category_id(db), due_date=min(day for day, _ in due))]


def _last_year(db: Session, month: date) -> list[UpcomingExpense]:
    """작년 그 달의 비정기 카테고리 지출(카테고리별, 환불 차감). 설·추석 지출은 올해 그 명절이 있는 달로 옮긴다. 반복거래로 적힌 것은 지금 살아 있으면 반복거래로 잡히고,
    지출 묶음(결혼 준비 등)은 한 번뿐인 일이라 뺀다."""
    start, end = month_bounds(shift_month(month, -12))
    original = aliased(Transaction)  # 환불은 원 거래의 메모로 명절인지 본다
    rows = (
        db.query(
            Category.id,
            Category.name,
            Transaction.amount,
            Transaction.transaction_date,
            func.coalesce(original.description, Transaction.description),
        )
        .join(Category, Transaction.category_id == Category.id)
        .outerjoin(original, Transaction.refund_of_id == original.id)
        .filter(
            *period_expense_filters(start - _HOLIDAY_MARGIN, end + _HOLIDAY_MARGIN),
            Transaction.type == "expense",
            Category.type == "irregular",
            Category.is_active.is_(True),
            Transaction.recurring_expense_id.is_(None),
            Transaction.expense_project_item_id.is_(None),
        )
        .order_by(Transaction.amount.desc(), Transaction.id)
        .all()
    )
    totals: dict[tuple[int, str], Decimal] = defaultdict(lambda: Decimal("0"))
    memos: dict[int, str | None] = {}
    for category_id, name, amount, spent_on, memo in rows:
        # 메모가 어느 명절인지 말하면 메모로, 아니면 카테고리 이름("명절비")으로
        moved = lunar_holidays.next_year_date(spent_on, memo or "") or lunar_holidays.next_year_date(spent_on, name)
        if year_month_str(moved or shift_month(spent_on, 12)) != year_month_str(month):
            continue
        totals[(category_id, name)] += amount
        memos.setdefault(category_id, (memo or "").strip() or None)  # 금액이 큰 순이라 첫 행이 가장 큰 지출
    return [
        UpcomingExpense("last_year", name, amount, category_id, memo=memos[category_id])
        for (category_id, name), amount in totals.items()
    ]


def combine(
    planned: list[UpcomingExpense],
    recurring: list[UpcomingExpense],
    insurance: list[UpcomingExpense],
    last_year: list[UpcomingExpense],
) -> list[UpcomingExpense]:
    """한 달 치를 겹치지 않게 합친다(금액 큰 순). 반복거래는 이름이 같거나 카테고리·금액이 같은 계획과 같은 돈이다. 보험은
    계획·반복거래에 이름이 보험인 것이 있으면 이미 잡아 둔 것으로 보고(계약 이름과 계획 이름은 대개 다르다), 작년 지출은 그
    카테고리를 앞의 셋이 이미 다루면 뺀다."""

    def same(a: UpcomingExpense, b: UpcomingExpense) -> bool:
        return a.name.strip() == b.name.strip() or (
            a.category_id is not None and a.category_id == b.category_id and a.amount == b.amount
        )

    known = [*recurring, *(p for p in planned if not any(same(p, r) for r in recurring))]
    if not any("보험" in k.name for k in known):
        known += insurance
    covered_ids = {k.category_id for k in known}
    covered_names = {k.name.strip() for k in known}
    known += [e for e in last_year if e.category_id not in covered_ids and e.name.strip() not in covered_names]
    return sorted(known, key=lambda e: (-e.amount, e.name))


def _plan_action(plan: list[AnnualPlanItem], year_month: str, expense: UpcomingExpense) -> PlanAction | None:
    if not plan:
        return "start_plan"
    return None if annual_plan_service.irregular_items_in_month(plan, year_month, expense.category_id) else "add"


def build(db: Session, today: date) -> dict:
    """다음 달부터 `MONTHS_AHEAD`개월. 큰 지출(`upcoming_expense_min_amount` 이상)이 없는 달은 뺀다."""
    minimum = Decimal(settings.upcoming_expense_min_amount)
    this_month = month_bounds(today)[0]
    plans: dict[int, list[AnnualPlanItem]] = {}
    months = []
    for ahead in range(1, MONTHS_AHEAD + 1):
        start, end = month_bounds(shift_month(this_month, ahead))
        year_month = year_month_str(start)
        if start.year not in plans:
            plans[start.year] = annual_plan_service.list_items(db, start.year)
        items = [
            replace(e, plan_action=_plan_action(plans[start.year], year_month, e)) if e.category_id and e.source in _PLANNABLE else e
            for e in combine(
                planned_lump_sums(db, year_month), _recurring(db, start, end), _insurance(db, start), _last_year(db, start)
            )
            if e.amount >= minimum
        ]
        months.append(
            {
                "year_month": year_month,
                "total": sum((e.amount for e in items), Decimal("0")),
                "items": items,
            }
        )
    return {
        "months": [m for m in months if m["items"]],
        "total": sum((m["total"] for m in months), Decimal("0")),
        "monthly_reserve": monthly_reserve([m["total"] for m in months]),
    }
