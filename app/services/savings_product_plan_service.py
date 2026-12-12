from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.savings_product import SavingsProduct
from app.models.savings_product_annual_plan import SavingsProductAnnualPlan
from app.models.savings_product_annual_plan_monthly_target import SavingsProductAnnualPlanMonthlyTarget
from app.models.transaction import Transaction
from app.services import coaching_settings_service, plan_targets, request_cache, savings_product_service
from app.utils.dates import (
    month_bounds,
    parse_year_month,
    shift_month,
    span_bounds,
    year_bounds,
    year_month_of,
    year_month_str,
)
from app.utils.money import whole_won
from app.utils.plan_status import pct_of

PLAN_PRODUCT_TYPES = ("savings", "investment")


def _actuals_between(db: Session, start: date, end: date) -> dict[int, Decimal]:
    """[start, end] 기간 각 저축/투자 상품에 연결된 지출 거래(Transaction.savings_product_id)의 합.
    저축상품 연결 거래는 type='expense'만 허용되므로(transaction_service._validate_savings_link)
    별도 type 필터가 필요 없다. 월·연·직전 N개월 실적이 모두 이 하나의 매칭 규칙을 쓴다."""
    rows = (
        db.query(Transaction.savings_product_id, func.sum(Transaction.amount))
        .filter(
            Transaction.savings_product_id.isnot(None),
            Transaction.transaction_date >= start,
            Transaction.transaction_date <= end,
        )
        .group_by(Transaction.savings_product_id)
        .all()
    )
    return dict(rows)


def actuals_for_month(db: Session, year_month: str) -> dict[int, Decimal]:
    """이번 달 각 저축/투자 상품의 실제 납입액 — plan_totals_for_month와 같은 조회(`_actuals_by_month_between`)라 홈
    응답 안에서는 한 번만 읽는다."""
    return dict(_actuals_by_month_between(db, *month_bounds(parse_year_month(year_month))).get(year_month, {}))


def deposits_total_for_month(db: Session, year_month: str) -> Decimal:
    """그 달 모든 저축·투자 상품에 실제로 납입한 합계. 계획 대상이 아닌 비상금·부동산 상품도 포함한다 — "남은 돈을
    저축으로 옮겼는가"를 보는 값이라 계획 대비 실적(plan_totals_for_month)과 범위가 다르다."""
    return sum(actuals_for_month(db, year_month).values(), Decimal("0"))


def outside_plan_deposits_for_month(db: Session, year_month: str) -> Decimal:
    """그 달 계획 대상이 아닌 유형(비상금·부동산) 상품에 납입한 합계 — 활성 여부와 무관하게 **유형**으로 가른다.
    "모든 납입 − 활성 계획 상품 납입"으로 구하면 이번 달 납입한 적금을 비활성화했을 때 그 납입이 계획 밖으로 잡힌다."""
    start, end = month_bounds(parse_year_month(year_month))
    total = (
        db.query(func.sum(Transaction.amount))
        .join(SavingsProduct, Transaction.savings_product_id == SavingsProduct.id)
        .filter(
            SavingsProduct.product_type.notin_(PLAN_PRODUCT_TYPES),
            Transaction.transaction_date >= start,
            Transaction.transaction_date <= end,
        )
        .scalar()
    )
    return total or Decimal("0")


def trailing_average_actuals(db: Session, year_month: str, months: int = 3) -> dict[int, Decimal]:
    """`year_month` 직전 `months`개월 동안 상품별 실제 납입액 평균 — 부진한 상품의 다음 달 계획
    제안값으로 쓰인다. 직전 N개월치를 달마다 조회하지 않고 한 번의 범위 쿼리로 집계한다."""
    month_start = parse_year_month(year_month)
    window_start, _ = month_bounds(shift_month(month_start, -months))
    _, window_end = month_bounds(shift_month(month_start, -1))
    totals = _actuals_between(db, window_start, window_end)
    return {product_id: whole_won(total / months) for product_id, total in totals.items()}


def get_annual_plan(db: Session, product_id: int, year: int) -> dict | None:
    """저장된 SavingsProductAnnualPlan이 있으면 그대로, 없으면 1~12월 전체를
    product.monthly_saving_amount로 채운 기본값을 저장 없이 구성해 반환한다 — 편집 폼을 열면 "지금
    유효한 계획"이 이미 채워진 채로 시작하도록 하기 위함."""
    product = db.get(SavingsProduct, product_id)
    if product is None:
        return None
    plan = (
        db.query(SavingsProductAnnualPlan)
        .filter(SavingsProductAnnualPlan.product_id == product_id, SavingsProductAnnualPlan.year == year)
        .first()
    )
    if plan is not None:
        return {
            "product_id": product_id,
            "year": year,
            "start_month": plan.start_month,
            "end_month": plan.end_month,
            "monthly_targets": [
                {"year_month": mt.year_month, "target_amount": mt.target_amount} for mt in plan.monthly_targets
            ],
        }
    return {
        "product_id": product_id,
        "year": year,
        "start_month": year_month_of(year, 1),
        "end_month": year_month_of(year, 12),
        "monthly_targets": [
            {"year_month": ym, "target_amount": _default_monthly(product, ym)}
            for ym in (year_month_of(year, month) for month in range(1, 13))
        ],
    }


def upsert_annual_plan(
    db: Session,
    product_id: int,
    year: int,
    start_month: str,
    end_month: str,
    monthly_targets: list[dict] | None = None,
) -> SavingsProductAnnualPlan | None:
    product = db.get(SavingsProduct, product_id)
    if product is None:
        return None
    plan = (
        db.query(SavingsProductAnnualPlan)
        .filter(SavingsProductAnnualPlan.product_id == product_id, SavingsProductAnnualPlan.year == year)
        .first()
    )
    if plan is None:
        plan = SavingsProductAnnualPlan(product_id=product_id, year=year)
        db.add(plan)
    plan.start_month = start_month
    plan.end_month = end_month
    plan_targets.apply_monthly_targets(plan, monthly_targets, SavingsProductAnnualPlanMonthlyTarget)
    db.commit()
    db.refresh(plan)
    return plan


@dataclass
class _YearPlan:
    """한 상품의 그 해 계획 — 기간(start_month~end_month, "YYYY-MM")과 월별 값."""

    start_month: str
    end_month: str
    targets: dict[str, Decimal] = field(default_factory=dict)


def _monthly_targets_by_product_for_year(db: Session, product_ids: list[int], year: int) -> dict[int, _YearPlan]:
    """product_id별로 그 연도 계획(기간 + 월별 목표금액)을 한 번에 조회한다 — 계획이 없는 상품은 키가 없다
    (compute_plan_summary/compute_annual_plan_summary가 상품마다 따로 조회하지 않도록)."""
    return _monthly_targets_cached(db, tuple(product_ids), year)


@request_cache.memoized
def _monthly_targets_cached(db: Session, product_ids: tuple[int, ...], year: int) -> dict[int, _YearPlan]:
    if not product_ids:
        return {}
    rows = (
        db.query(
            SavingsProductAnnualPlan.product_id,
            SavingsProductAnnualPlan.start_month,
            SavingsProductAnnualPlan.end_month,
            SavingsProductAnnualPlanMonthlyTarget.year_month,
            SavingsProductAnnualPlanMonthlyTarget.target_amount,
        )
        # 월별 값이 하나도 없는 계획도 기간은 의미가 있어(기간 밖 달 0) 외부 조인한다.
        .outerjoin(
            SavingsProductAnnualPlanMonthlyTarget, SavingsProductAnnualPlanMonthlyTarget.plan_id == SavingsProductAnnualPlan.id
        )
        .filter(SavingsProductAnnualPlan.product_id.in_(product_ids), SavingsProductAnnualPlan.year == year)
        .all()
    )
    result: dict[int, _YearPlan] = {}
    for product_id, start_month, end_month, year_month, target_amount in rows:
        plan = result.setdefault(product_id, _YearPlan(start_month, end_month))
        if year_month is not None:
            plan.targets[year_month] = target_amount
    return result


def _plan_group(
    planned: Decimal, actual: Decimal, warn_pct: float | None = None, critical_pct: float | None = None
) -> dict:
    pct = pct_of(actual, planned, zero_planned_default=None)
    return {
        "planned": planned,
        "actual": actual,
        "pct": pct,
        "status": plan_targets.savings_status(pct, warn_pct, critical_pct) if pct is not None else None,
    }


def plan_products(db: Session) -> list[SavingsProduct]:
    return [p for p in savings_product_service.list_products(db) if p.product_type in PLAN_PRODUCT_TYPES]


def planned_by_product_for_month(
    db: Session, year_month: str, products: list[SavingsProduct] | None = None
) -> dict[int, Decimal]:
    """상품별 그 달 저축·투자 계획액 — "얼마 저축할지"의 **유일한 원본**이다. SavingsProductAnnualPlan(월별
    그리드)이 그 해 있으면 그 값(계획 기간 밖 달은 0), 없으면 product.monthly_saving_amount로 폴백한다. 목표의 월 계획액
    (goal_progress_service.planned_monthly_for_goal)과 코칭의 목표 페이스·연속 달성(coaching_engine)도
    이 값을 쓴다."""
    products = plan_products(db) if products is None else products
    targets_by_product = _monthly_targets_by_product_for_year(db, [p.id for p in products], int(year_month[:4]))
    return {p.id: _planned_amount(p, targets_by_product.get(p.id), year_month) for p in products}


def _default_monthly(product: SavingsProduct, year_month: str) -> Decimal:
    """월별 값을 따로 정하지 않은 달의 계획액. 만기 달부터는 0이다 — 12개월 적금의 납입은 만기 전달에 끝나는데, 그대로
    두면 만기 뒤에도 저축 계획·페이스 경고·월말 리마인더에 계속 잡힌다."""
    if product.maturity_date is not None and year_month >= year_month_str(product.maturity_date):
        return Decimal("0")
    return product.monthly_saving_amount


def _planned_amount(product: SavingsProduct, plan: _YearPlan | None, year_month: str) -> Decimal:
    """그 달 계획액 규칙(`plan`은 그 해 계획, 없으면 None).
    - 그 해 계획의 기간(start_month~end_month) **밖** 달은 0 — 3~12월로 저장한 계획의 1~2월을 monthly_saving_amount로
      채우면 그 달 페이스 경고·연속 달성·월말 리마인더·목표 월 계획이 부풀었다.
    - 기간 안이면 월별 값(직접 정한 값이라 만기 뒤여도 그대로), 값이 빠진 달은 `_default_monthly`.
    - 그 해 계획이 없으면 `_default_monthly`."""
    if plan is None:
        return _default_monthly(product, year_month)
    if not plan.start_month <= year_month <= plan.end_month:
        return Decimal("0")
    return plan.targets.get(year_month, _default_monthly(product, year_month))


def plan_totals_for_month(db: Session, year_month: str) -> tuple[Decimal, Decimal]:
    """(그 달 저축·투자 계획 합계, 그 달 실제 납입 합계) — 부동산·비상금 상품은 계획 대상이 아니라 뺀다."""
    return plan_totals_for_months(db, [year_month])[year_month]


def plan_totals_for_months(db: Session, year_months: list[str]) -> dict[str, tuple[Decimal, Decimal]]:
    """plan_totals_for_month의 여러 달 버전 — 연속 달성(savings_coaching_service.savings_pace_history)처럼 6개월을
    한꺼번에 볼 때 달마다 상품 목록·월별 목표·실적을 다시 조회하지 않는다(상품 1회 + 연도별 목표 + 실적 1회)."""
    if not year_months:
        return {}
    products = plan_products(db)
    product_ids = [p.id for p in products]
    targets_by_year = {
        year: _monthly_targets_by_product_for_year(db, product_ids, year)
        for year in sorted({int(ym[:4]) for ym in year_months})
    }
    month_starts = [parse_year_month(ym) for ym in year_months]
    actuals_by_month = _actuals_by_month_between(db, *span_bounds(month_starts))
    result = {}
    for ym in year_months:
        targets = targets_by_year[int(ym[:4])]
        actuals = actuals_by_month.get(ym, {})
        result[ym] = (
            sum((_planned_amount(p, targets.get(p.id), ym) for p in products), Decimal("0")),
            sum((actuals.get(p.id, Decimal("0")) for p in products), Decimal("0")),
        )
    return result


@request_cache.memoized
def _actuals_by_month_between(db: Session, start: date, end: date) -> dict[str, dict[int, Decimal]]:
    """_actuals_between과 같은 매칭 규칙을 달별로 나눠 담는다(year_month -> product_id -> 합계)."""
    rows = (
        db.query(Transaction.savings_product_id, Transaction.transaction_date, Transaction.amount)
        .filter(
            Transaction.savings_product_id.isnot(None),
            Transaction.transaction_date >= start,
            Transaction.transaction_date <= end,
        )
        .all()
    )
    result: dict[str, dict[int, Decimal]] = {}
    for product_id, tx_date, amount in rows:
        bucket = result.setdefault(year_month_of(tx_date.year, tx_date.month), {})
        bucket[product_id] = bucket.get(product_id, Decimal("0")) + amount
    return result


def compute_plan_summary(
    db: Session, year_month: str, warn_pct: float | None = None, critical_pct: float | None = None
) -> dict:
    """저축/투자(부동산 제외) 상품별 이번 달 계획 대비 실적(actuals_for_month)을 계산한다. 계획액은
    그 달이 속한 연도에 SavingsProductAnnualPlan(월별 그리드)이 설정돼 있으면 그 값을, 없으면
    product.monthly_saving_amount로 폴백한다(_monthly_targets_by_product_for_year). 이 함수 자체는
    읽기 전용 집계만 담당하고, 상품 추가/수정은 update_product 등 별도 함수가 맡는다."""
    products = plan_products(db)
    planned_by_product = planned_by_product_for_month(db, year_month, products)
    actuals = actuals_for_month(db, year_month)
    suggested = trailing_average_actuals(db, year_month, months=3)
    items = []
    planned_by_type: dict[str, Decimal] = {t: Decimal("0") for t in PLAN_PRODUCT_TYPES}
    actual_by_type: dict[str, Decimal] = {t: Decimal("0") for t in PLAN_PRODUCT_TYPES}
    for product in products:
        planned = planned_by_product[product.id]
        actual = actuals.get(product.id, Decimal("0"))
        group = _plan_group(planned, actual, warn_pct, critical_pct)
        items.append(
            {
                "id": product.id,
                "name": product.name,
                "product_type": product.product_type,
                "planned": group["planned"],
                "actual": group["actual"],
                "pct": group["pct"] if group["pct"] is not None else 0.0,
                "status": group["status"] if group["status"] is not None else "ok",
                "suggested_monthly_saving_amount": suggested.get(product.id),
            }
        )
        planned_by_type[product.product_type] += planned
        actual_by_type[product.product_type] += actual

    return {
        "year_month": year_month,
        "items": items,
        "savings": _plan_group(planned_by_type["savings"], actual_by_type["savings"], warn_pct, critical_pct),
        "investment": _plan_group(
            planned_by_type["investment"], actual_by_type["investment"], warn_pct, critical_pct
        ),
    }


def actuals_for_year(db: Session, year: int, until: date | None = None) -> dict[int, Decimal]:
    """해당 연도(1/1~12/31) 저축/투자 상품에 연결된 거래 합계 — `until`을 주면 그날까지만.
    `actuals_for_month`와 동일한 매칭 규칙(Transaction.savings_product_id)을 연 단위로 적용한다."""
    start, end = year_bounds(year)
    if until is not None:
        end = min(end, until)
    return _actuals_between(db, start, end)


def compute_annual_plan_summary(
    db: Session, year: int, as_of: date, warn_pct: float | None = None, critical_pct: float | None = None
) -> dict:
    """상품별 연간 누적 계획 대비 그 해 누적 실적(actuals_for_year, as_of가 든 달 말일까지)을 비교한다. 계획액은 달마다
    SavingsProductAnnualPlan(월별 그리드)에 값이 있으면 그 값을, 없으면 product.monthly_saving_amount로
    폴백해 12개월치를 합산한다(_monthly_targets_by_product_for_year). 월별 compute_plan_summary와
    달리 특정 달의 미달/초과가 다음 달로 이월되는 문제를 자연히 상쇄한다 — 한 달을 걸러도 이후 달에
    몰아 넣으면 누적 기준으로는 계획대로 납입한 것으로 인정된다."""
    elapsed_months = plan_targets.elapsed_months(year, as_of)
    products = plan_products(db)
    # 누적 목표(target_to_date)는 as_of가 든 달까지 — 실적도 그 달 말일까지만 센다. 미래 날짜로 미리 넣은 납입이
    # "지금까지 달성률"을 부풀리지 않게.
    actuals = actuals_for_year(db, year, until=month_bounds(as_of)[1])
    targets_by_product = _monthly_targets_by_product_for_year(db, [p.id for p in products], year)
    items = []
    annual_target_by_type: dict[str, Decimal] = {t: Decimal("0") for t in PLAN_PRODUCT_TYPES}
    target_to_date_by_type: dict[str, Decimal] = {t: Decimal("0") for t in PLAN_PRODUCT_TYPES}
    actual_by_type: dict[str, Decimal] = {t: Decimal("0") for t in PLAN_PRODUCT_TYPES}
    for product in products:
        actual = actuals.get(product.id, Decimal("0"))
        product_targets = targets_by_product.get(product.id)
        monthly_amounts = [
            _planned_amount(product, product_targets, year_month_of(year, month)) for month in range(1, 13)
        ]
        annual_target = sum(monthly_amounts, Decimal("0"))
        target_to_date = sum(monthly_amounts[:elapsed_months], Decimal("0"))
        group = _plan_group(target_to_date, actual, warn_pct, critical_pct)
        items.append(
            {
                "id": product.id,
                "name": product.name,
                "product_type": product.product_type,
                "annual_target": annual_target,
                "target_to_date": group["planned"],
                "actual": group["actual"],
                "pct": group["pct"] if group["pct"] is not None else 0.0,
                "status": group["status"] if group["status"] is not None else "ok",
            }
        )
        annual_target_by_type[product.product_type] += annual_target
        target_to_date_by_type[product.product_type] += target_to_date
        actual_by_type[product.product_type] += actual

    def _group_out(product_type: str) -> dict:
        group = _plan_group(
            target_to_date_by_type[product_type], actual_by_type[product_type], warn_pct, critical_pct
        )
        annual_pct = pct_of(actual_by_type[product_type], annual_target_by_type[product_type], zero_planned_default=None)
        return {
            "annual_target": annual_target_by_type[product_type],
            "target_to_date": group["planned"],
            "actual": group["actual"],
            "pct": group["pct"],
            "annual_pct": annual_pct,
            "status": group["status"],
        }

    return {
        "year": year,
        "elapsed_months": elapsed_months,
        "items": items,
        "savings": _group_out("savings"),
        "investment": _group_out("investment"),
    }


def plan_view(db: Session, year_month: str | None, today: date) -> dict:
    """계획 화면 저축·투자 섹션(`GET /savings-products/plan`) — 달을 안 주면 이번 달, 가구가 바꾼 예산 경고/위험 %로
    상태를 낸다(env 기본값을 쓰면 화면과 예산 알림 판정이 어긋난다)."""
    warn_pct, critical_pct = coaching_settings_service.budget_thresholds(db)
    return compute_plan_summary(db, year_month or year_month_str(today), warn_pct, critical_pct)


def annual_plan_view(db: Session, year: int | None, today: date) -> dict:
    """연간 저축·투자 계획 대비 누적 실적(`GET /savings-products/annual-plan`) — 해를 안 주면 올해, 기준일은 오늘."""
    warn_pct, critical_pct = coaching_settings_service.budget_thresholds(db)
    return compute_annual_plan_summary(
        db, year or today.year, as_of=today, warn_pct=warn_pct, critical_pct=critical_pct
    )
