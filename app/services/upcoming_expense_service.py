"""다가오는 큰 지출 — 다음 달부터 몇 달 안에 올 비정기 지출을 미리 모아 보인다(명절·자동차세·연납 보험 등).

네 곳에서 찾고 같은 돈은 한 번만 센다: 연간계획의 비정기 항목(몇 달에만 있는 것), 매년 반복거래, 연납 보험의 갱신일, 그리고 계획에도 반복거래에도
없는 **작년 같은 달**의 비정기 지출(설·추석은 음력 날짜에 맞춘다). 이번 달 안의 일은 `month_outlook_service`가 본다."""

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy.orm import Session

from app.config import settings
from app.models.annual_plan_item import AnnualPlanItem
from app.models.category import Category
from app.models.insurance_policy import InsurancePolicy
from app.models.recurring_expense import RecurringExpense
from app.services import annual_plan_service, insurance_service, irregular_spending_service, recurring_service
from app.services.irregular_spending_service import ONE_OFF_MAX_MONTHS, IrregularSpending
from app.services.spending_review_service import is_insurance_category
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
        if amount <= 0 or sum(1 for t in item.monthly_targets if t.target_amount > 0) > ONE_OFF_MAX_MONTHS:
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


@dataclass(frozen=True)
class _Sources:
    """여러 달을 볼 때 한 번만 읽는 것들 — 달마다 다시 읽으면 석 달 치에 같은 쿼리가 세 번씩 나간다."""

    recurring: list[UpcomingExpense]  # 매년 반복거래 회차(due_date)
    spending: list[IrregularSpending]  # 작년 그 달들(명절 여유 포함)의 비정기 지출
    policies: list[InsurancePolicy]
    insurance_category_id: int | None


def _load_sources(db: Session, first: date, last: date) -> _Sources:
    """[`first`달, `last`달]을 볼 때 쓸 것을 한 번에 읽는다."""
    start, end = first, month_bounds(last)[1]
    last_year_start, last_year_end = shift_month(start, -12), month_bounds(shift_month(last, -12))[1]
    policies = insurance_service.list_policies(db)
    return _Sources(
        recurring=_recurring(db, start, end),
        spending=irregular_spending_service.list_spending(
            db, last_year_start - _HOLIDAY_MARGIN, last_year_end + _HOLIDAY_MARGIN, include_recurring=False
        ),
        policies=policies,
        # 연납 보험이 없으면 카테고리를 찾을 일이 없다
        insurance_category_id=_insurance_category_id(db) if any(p.payment_frequency == "yearly" for p in policies) else None,
    )


def _insurance(db: Session, start: date, sources: _Sources) -> list[UpcomingExpense]:
    """그 달이 갱신 달인 연납 보험료를 하나로 모은 것. 활성 반복거래에 연결한 계약은 반복거래가 맡는다."""
    due: list[tuple[date, InsurancePolicy]] = []
    for policy in sources.policies:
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
    return [UpcomingExpense("insurance", name, total, sources.insurance_category_id, due_date=min(day for day, _ in due))]


def _last_year(month: date, sources: _Sources) -> list[UpcomingExpense]:
    """작년 그 달의 비정기 카테고리 지출(카테고리별, 환불 차감). 설·추석 지출은 올해 그 명절이 있는 달로 옮긴다. 반복거래로
    적힌 것은 지금 살아 있으면 반복거래로 잡히므로 뺀다. 행은 금액 큰 순이다(`list_spending`)."""
    totals: dict[tuple[int, str], Decimal] = defaultdict(lambda: Decimal("0"))
    memos: dict[int, str | None] = {}
    for row in sources.spending:
        if row.next_year_month != year_month_str(month):
            continue
        totals[(row.category_id, row.category_name)] += row.amount
        memos.setdefault(row.category_id, (row.memo or "").strip() or None)  # 금액이 큰 순이라 첫 행이 가장 큰 지출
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


def month_items(db: Session, month: date, sources: _Sources | None = None) -> list[UpcomingExpense]:
    """그 달(1일)에 나갈 큰 지출(`upcoming_expense_min_amount` 이상, 큰 순) — 겹치는 것은 한 번만. 여러 달을 보면
    `sources`(`_load_sources`)를 함께 넘긴다."""
    start, end = month_bounds(month)
    sources = sources or _load_sources(db, start, start)
    recurring = [e for e in sources.recurring if e.due_date is not None and start <= e.due_date <= end]
    found = combine(
        planned_lump_sums(db, year_month_str(start)), recurring, _insurance(db, start, sources), _last_year(start, sources)
    )
    return [e for e in found if e.amount >= Decimal(settings.upcoming_expense_min_amount)]


def build(db: Session, today: date) -> dict:
    """다음 달부터 `MONTHS_AHEAD`개월. 큰 지출(`upcoming_expense_min_amount` 이상)이 없는 달은 뺀다."""
    this_month = month_bounds(today)[0]
    plans: dict[int, list[AnnualPlanItem]] = {}
    sources = _load_sources(db, shift_month(this_month, 1), shift_month(this_month, MONTHS_AHEAD))
    months = []
    for ahead in range(1, MONTHS_AHEAD + 1):
        start = shift_month(this_month, ahead)
        year_month = year_month_str(start)
        if start.year not in plans:
            plans[start.year] = annual_plan_service.list_items(db, start.year)
        items = [
            replace(e, plan_action=_plan_action(plans[start.year], year_month, e)) if e.category_id and e.source in _PLANNABLE else e
            for e in month_items(db, start, sources)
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
