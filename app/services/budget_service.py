from decimal import Decimal

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.annual_plan_item import AnnualPlanItem
from app.models.annual_plan_item_monthly_target import AnnualPlanItemMonthlyTarget
from app.models.category import Category
from app.services import plan_targets, request_cache
from app.services.transaction_report_service import category_breakdown
from app.services.transaction_trend_service import trailing_average_by_category
from app.utils.dates import month_bounds, parse_year_month, shift_month, year_month_str
from app.utils.plan_status import pct_of


@request_cache.memoized
def get_budgets_for_month(db: Session, year_month: str) -> dict[int, Decimal]:
    """카테고리를 태깅한 계획 항목의 그 달 금액을 카테고리별로 합산한다(계획 원본은 AnnualPlanItem의
    월별 target 하나뿐 — 이번 달 계획 화면·예산 경고·코칭이 모두 같은 값을 본다). 한 카테고리에 여러 항목이
    태깅될 수 있으므로(예: 서로 다른 이름의 두 구독이 같은 "구독" 카테고리) 예산 상한은 항상 합계다.
    반복거래 연동 항목은 plan_targets.EFFECTIVE_* 식으로 연동된 RecurringExpense의 현재 금액/카테고리를 쓴다."""
    query = db.query(plan_targets.EFFECTIVE_CATEGORY_ID, func.sum(plan_targets.EFFECTIVE_TARGET_AMOUNT)).select_from(
        AnnualPlanItemMonthlyTarget
    ).join(AnnualPlanItem, AnnualPlanItemMonthlyTarget.item_id == AnnualPlanItem.id)
    rows = (
        plan_targets.join_recurring(query)
        .filter(
            AnnualPlanItemMonthlyTarget.year_month == year_month,
            plan_targets.EFFECTIVE_CATEGORY_ID.isnot(None),
        )
        .group_by(plan_targets.EFFECTIVE_CATEGORY_ID)
        .all()
    )
    return dict(rows)


def get_budgets_for_months(db: Session, year_months: list[str]) -> dict[str, dict[int, Decimal]]:
    """get_budgets_for_month()를 여러 달에 대해 쿼리 1개로 — {year_month: {category_id: 예산}}(없는 달은 빈 dict)."""
    result: dict[str, dict[int, Decimal]] = {ym: {} for ym in year_months}
    if not year_months:
        return result
    query = db.query(
        AnnualPlanItemMonthlyTarget.year_month,
        plan_targets.EFFECTIVE_CATEGORY_ID,
        func.sum(plan_targets.EFFECTIVE_TARGET_AMOUNT),
    ).select_from(AnnualPlanItemMonthlyTarget).join(AnnualPlanItem, AnnualPlanItemMonthlyTarget.item_id == AnnualPlanItem.id)
    rows = (
        plan_targets.join_recurring(query)
        .filter(
            AnnualPlanItemMonthlyTarget.year_month.in_(year_months),
            plan_targets.EFFECTIVE_CATEGORY_ID.isnot(None),
        )
        .group_by(AnnualPlanItemMonthlyTarget.year_month, plan_targets.EFFECTIVE_CATEGORY_ID)
        .all()
    )
    for year_month, category_id, amount in rows:
        result[year_month][category_id] = amount
    return result


def build_category_rows(
    db: Session,
    actuals: dict[int, Decimal],
    budgets: dict[int, Decimal],
    warn_pct: float | None = None,
    critical_pct: float | None = None,
    *,
    suggested: dict[int, Decimal] | None = None,
    rollover_month: str | None = None,
) -> list[dict]:
    """지출 카테고리(저축 카테고리 제외)별로 예산(미설정 시 0) 대비 실적 행을 만든다 — 활성 카테고리 전부 + 비활성이어도 그 기간 실적·예산이
    있는 카테고리(비활성화한 카테고리의 지출이 합계·코칭에는 잡히는데 행·경보에서만 사라지지 않게). 월간(budget_vs_actual)과
    연간(annual_plan_service.category_budget_vs_actual)이 이 골격을 공유한다 — actuals/budgets 맵만
    각자 만들어 넘긴다. suggested를 넘기면 각 행에 `suggested_amount`를 채운다(연 단위에선 생략). rollover_month(그 달 `YYYY-MM`)를
    넘기면 이월을 켠 카테고리의 상한(`budget`)에 지난달 남은 예산을 더한다(`_carried_from_previous_month` — 월 단위만).
    status 임계값은 warn_pct/critical_pct(가구 조정값)로 통일한다 — 안 넘기면 env 기본값."""
    categories = (
        db.query(Category)
        .filter(
            Category.kind == "expense",
            # 저축 카테고리 거래는 지출 실적에서 빠지므로(period_expense_filters) 예산 행을 두면 실적이 항상 0이다.
            Category.is_savings.is_(False),
            or_(
                Category.is_active.is_(True),
                Category.id.in_({cid for amounts in (budgets, actuals) for cid, v in amounts.items() if v}),
            ),
        )
        .order_by(Category.type, Category.sort_order, Category.name)
        .all()
    )
    carried: dict[int, Decimal] = {}
    if rollover_month is not None:
        # 이번 달 예산이 있는 카테고리만 — 예산을 비운 달은 그 카테고리를 보지 않는다는 뜻이다. 켠 곳이 없으면 쿼리도 없다.
        rollover_ids = [cat.id for cat in categories if cat.budget_rollover and budgets.get(cat.id, Decimal("0")) > 0]
        if rollover_ids:
            carried = _carried_from_previous_month(db, rollover_month, rollover_ids)
    rows = []
    for cat in categories:
        planned_budget = budgets.get(cat.id, Decimal("0"))
        carry = carried.get(cat.id)
        budget_amount = max(planned_budget + carry, Decimal("0")) if carry is not None else planned_budget
        actual = actuals.get(cat.id, Decimal("0"))
        # 환불만 있는 달은 실적이 음수다 — 비율은 0에서 자르고, 예산 없는 카테고리도 실제로 쓴 돈이 있을 때만 주의로.
        pct = pct_of(max(actual, Decimal("0")), budget_amount)
        if budget_amount:
            status = plan_targets.budget_status(cat.type, pct, warn_pct, critical_pct)
        elif planned_budget:
            # 지난달에 넘친 만큼 빼서 이번 달 상한이 0원이 됐다 — 조금이라도 쓰면 넘친 것이다.
            status = "critical" if actual > 0 else "ok"
        else:
            status = "warn" if actual > 0 else "ok"
        row = {
            "category_id": cat.id,
            "name": cat.name,
            "type": cat.type,
            "color": cat.color,
            "budget": budget_amount,
            "planned_budget": planned_budget,
            "carried": carry,
            "actual": actual,
            "pct": pct,
            "status": status,
        }
        if suggested is not None:
            row["suggested_amount"] = suggested.get(cat.id)
        rows.append(row)
    return rows


def _carried_from_previous_month(db: Session, year_month: str, category_ids: list[int]) -> dict[int, Decimal]:
    """지난달 (예산 − 실적) — 남았으면 +, 넘쳤으면 −. 지난달 예산이 없던 카테고리는 넘길 것이 없다(빠짐). 한 달만 본다
    (지난달에 넘어온 금액은 다시 넘기지 않는다). 실적은 예산 행과 같은 지출 순액(환불 차감·저축 제외)."""
    previous = year_month_str(shift_month(parse_year_month(year_month), -1))
    previous_budgets = get_budgets_for_month(db, previous)
    start, end = month_bounds(parse_year_month(previous))
    previous_actuals = {row["category_id"]: row["amount"] for row in category_breakdown(db, start, end, "expense")}
    return {
        category_id: previous_budgets[category_id] - previous_actuals.get(category_id, Decimal("0"))
        for category_id in category_ids
        if previous_budgets.get(category_id, Decimal("0")) > 0
    }


def budget_vs_actual(
    db: Session,
    year_month: str,
    warn_pct: float | None = None,
    critical_pct: float | None = None,
    *,
    suggested: dict[int, Decimal] | None = None,
    with_suggested: bool = True,
    breakdown: list[dict] | None = None,
) -> list[dict]:
    """For every active category, compare this month's actual expense against its budget (0 if unset).
    warn_pct/critical_pct default to the env-configured thresholds but callers (e.g. coaching_engine)
    may pass household-overridden values from coaching_settings_service.

    `suggested_amount`(직전 3개월 카테고리 평균)는 3개월치 집계 쿼리가 필요하다 — 호출부가 이미
    계산해뒀으면 `suggested`로 넘겨 재계산을 피하고, 필요 없으면 `with_suggested=False`로 건너뛴다
    (예: 거래 저장마다 도는 예산 경고 알림). `breakdown`도 같다 — 그 달 지출 카테고리 분해
    (`category_breakdown(..., "expense")`)를 이미 가진 호출부(코칭 엔진)는 넘겨 재조회를 피한다."""
    month_start = parse_year_month(year_month)
    start, end = month_bounds(month_start)
    if breakdown is None:
        breakdown = category_breakdown(db, start, end, "expense")
    actuals = {row["category_id"]: row["amount"] for row in breakdown}
    budgets = get_budgets_for_month(db, year_month)
    if suggested is None and with_suggested:
        suggested = trailing_average_by_category(
            db, month_start, months=3, type_="expense", active_months_only=True
        )
    return build_category_rows(
        db, actuals, budgets, warn_pct, critical_pct, suggested=suggested, rollover_month=year_month
    )
