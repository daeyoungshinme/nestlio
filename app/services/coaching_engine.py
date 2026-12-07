"""Rule-based (non-AI) financial coaching. Every function here is a pure calculation
over already-fetched numbers, so the thresholds can be exhaustively unit tested."""
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.config import settings
from app.constants.benchmark_groups import BENCHMARK_GROUPS, COMPARABLE_BENCHMARK_GROUPS
from app.constants.severity import severity_rank
from app.models.financial_goal import FinancialGoal
from app.services import (
    account_structure_service,
    budget_service,
    coaching_settings_service,
    goal_service,
    savings_coaching_service,
    savings_product_plan_service,
    transaction_report_service,
    transaction_trend_service,
)
from app.utils.dates import month_bounds, parse_year_month, shift_month, today_kst, year_month_str
from app.utils.money import format_won

# 코칭 임계값은 app/config.py의 settings에 있다 (.claude/rules/coaching.md). 뜻:
#   emergency_fund_min/target_months — 비상금 런웨이(고정지출 기준 개월수)
#   goal_pace_critical/info_pct       — 실제 저축 vs 계획 월저축액의 % (savings_pace_basis, 100=info, 70미만=critical)
#   savings_execution_critical/warn_pct — 그 달 실제 납입액 vs 이론적 잉여(수입-지출)의 %
#   variable_trend_flag_pct           — 변동지출이 최근 3개월 평균 대비 몇 %p 늘면 경고
#   category_benchmark_top_n          — compute_insights가 대시보드에 노출할 벤치마크 인사이트 개수


@dataclass
class Insight:
    rule_code: str
    severity: str  # 'info' | 'warning' | 'critical'
    message: str
    # 화면이 "가계부 보기" 대신 그 카테고리·그 달로 바로 보내도록 — 카테고리 단위 규칙만 채운다.
    category_id: int | None = None
    # 어느 달을 본 조언인지(compute_insights가 채운다). 홈은 이번 달, 월간 회고는 지난달이다.
    year_month: str | None = None


CURRENT_MONTH_LABEL = "이번달"


def month_label(year_month: str, today: date) -> str:
    """문구가 가리키는 달 — 오늘이 속한 달은 "이번달", 바로 전 달은 "지난달", 그 밖은 "11월"(다른 해면 "2025년 11월").
    월간 회고·메일은 지난달을 보는데 문구가 "이번달"이라 엉뚱한 달을 말했다."""
    month_start = parse_year_month(year_month)
    if year_month == year_month_str(today):
        return CURRENT_MONTH_LABEL
    if year_month == year_month_str(shift_month(today, -1)):
        return "지난달"
    if month_start.year == today.year:
        return f"{month_start.month}월"
    return f"{month_start.year}년 {month_start.month}월"


def _pct(numerator: Decimal, denominator: Decimal) -> float:
    if not denominator:
        return 0.0
    return float(numerator / denominator * 100)


def savings_rate_insight(
    totals: dict, warn_pct: float | None = None, critical_pct: float | None = None, *, label: str = CURRENT_MONTH_LABEL
) -> Insight | None:
    income = totals["income"]
    if income <= 0:
        return None
    warn_pct = settings.savings_rate_warn if warn_pct is None else warn_pct
    critical_pct = settings.savings_rate_critical if critical_pct is None else critical_pct
    rate = _pct(totals["savings"], income)
    if rate < critical_pct:
        return Insight("savings_rate", "critical", f"{label} 저축률이 {rate:.0f}%로 매우 낮습니다. 지출을 점검해보세요.")
    if rate < warn_pct:
        return Insight("savings_rate", "warning", f"{label} 저축률이 {rate:.0f}%입니다. 목표({warn_pct:.0f}%)보다 낮아요.")
    return Insight("savings_rate", "info", f"{label} 저축률 {rate:.0f}% — 두 분 다 잘하고 계세요!")


def fixed_cost_ratio_insight(
    totals: dict, warn_pct: float | None = None, critical_pct: float | None = None
) -> Insight | None:
    income = totals["income"]
    if income <= 0:
        return None
    warn_pct = settings.fixed_cost_ratio_warn if warn_pct is None else warn_pct
    critical_pct = settings.fixed_cost_ratio_critical if critical_pct is None else critical_pct
    ratio = _pct(totals["fixed"], income)
    if ratio >= critical_pct:
        return Insight("fixed_cost_ratio", "critical", f"고정비가 소득의 {ratio:.0f}%를 차지합니다. 부담이 큰 수준이에요.")
    if ratio >= warn_pct:
        return Insight("fixed_cost_ratio", "warning", f"고정비가 소득의 {ratio:.0f}%입니다. 조금 높은 편이에요.")
    return None


def budget_overrun_insights(budget_rows: list[dict]) -> list[Insight]:
    insights = []
    for row in budget_rows:
        if row["budget"] <= 0 or row["status"] not in ("warn", "critical"):
            continue
        severity = "critical" if row["status"] == "critical" else "warning"
        insights.append(
            Insight(
                "budget_overrun",
                severity,
                f"{row['name']} 예산 {row['pct']:.0f}% 사용 "
                f"({format_won(row['actual'])} / {format_won(row['budget'])})",
                category_id=row.get("category_id"),
            )
        )
    return insights


def variable_spend_trend_insights(
    current_breakdown: list[dict], trailing_avg: dict[int, Decimal], flag_pct: float | None = None
) -> list[Insight]:
    flag_pct = settings.variable_trend_flag_pct if flag_pct is None else flag_pct
    insights = []
    for row in current_breakdown:
        if row["type"] != "variable":
            continue
        avg = trailing_avg.get(row["category_id"])
        if not avg:
            continue
        change_pct = _pct(row["amount"] - avg, avg)
        if change_pct >= flag_pct:
            insights.append(
                Insight(
                    "variable_spend_trend",
                    "warning",
                    f"{row['name']} 지출이 최근 3개월 평균보다 {change_pct:.0f}% 늘었습니다.",
                    category_id=row["category_id"],
                )
            )
    return insights


def discretionary_ratio_insight(
    totals: dict, category_breakdown: list[dict], warn_pct: float | None = None
) -> Insight | None:
    income = totals["income"]
    if income <= 0:
        return None
    warn_pct = settings.discretionary_ratio_warn if warn_pct is None else warn_pct
    discretionary_total = sum(
        (row["amount"] for row in category_breakdown if row.get("is_discretionary")),
        Decimal("0"),
    )
    ratio = _pct(discretionary_total, income)
    if ratio >= warn_pct:
        return Insight("discretionary_ratio", "warning", f"여가/쇼핑 지출이 소득의 {ratio:.0f}%입니다.")
    return None


def debt_ratio_insight(
    totals: dict, category_breakdown: list[dict], warn_pct: float | None = None
) -> Insight | None:
    income = totals["income"]
    if income <= 0:
        return None
    warn_pct = settings.debt_ratio_warn if warn_pct is None else warn_pct
    debt_total = sum(
        (row["amount"] for row in category_breakdown if row.get("is_debt")), Decimal("0")
    )
    ratio = _pct(debt_total, income)
    if ratio >= warn_pct:
        return Insight("debt_ratio", "warning", f"대출상환이 소득의 {ratio:.0f}%입니다. (권장 {warn_pct:.0f}% 이하)")
    return None


def benchmark_pcts_from_thresholds(thresholds: dict[str, float]) -> dict[str, float]:
    """category_benchmark_rows()에 넘길 group→경고 임계값 매핑을 settings/coaching_settings_service의
    thresholds에서 뽑아낸다. "other"처럼 가이드라인이 없는 그룹은 COMPARABLE_BENCHMARK_GROUPS 기준으로 제외."""
    return {group: thresholds[f"benchmark_{group}_warn_pct"] for group in COMPARABLE_BENCHMARK_GROUPS}


def category_benchmark_rows(
    totals: dict, category_breakdown: list[dict], benchmark_pcts: dict[str, float]
) -> list[dict]:
    """카테고리별 지출을 표준 그룹(app.constants.benchmark_groups.BENCHMARK_GROUPS)으로 합산해
    소득 대비 비중을 "일반적인 2인 가구" 가이드라인 비율과 비교한다. `benchmark_group`이
    태깅되지 않은 카테고리(대부분의 기존 카테고리)는 집계에서 제외되고, 태깅됐더라도
    benchmark_pcts에 없는 그룹("other" 등 가이드라인이 없는 그룹)도 결과에 포함하지 않는다."""
    income = totals["income"]
    if income <= 0:
        return []
    group_totals: dict[str, Decimal] = {}
    for row in category_breakdown:
        group = row.get("benchmark_group")
        if not group or group not in benchmark_pcts:
            continue
        group_totals[group] = group_totals.get(group, Decimal("0")) + row["amount"]
    rows = []
    for group, amount in group_totals.items():
        benchmark_pct = benchmark_pcts[group]
        pct = _pct(amount, income)
        rows.append(
            {
                "group": group,
                "label": BENCHMARK_GROUPS.get(group, group),
                "amount": amount,
                "pct": pct,
                "benchmark_pct": benchmark_pct,
                "status": "warn" if pct >= benchmark_pct else "ok",
            }
        )
    return rows


def category_benchmark_insights(rows: list[dict]) -> list[Insight]:
    """category_benchmark_rows 결과 중 가이드라인을 초과한 그룹만 초과폭이 큰 순으로 변환한다.
    compute_insights가 상위 settings.category_benchmark_top_n개만 대시보드 알림에 노출한다 — 전체 비교표는
    연간 리포트(app/routers/reports.py)가 별도로 보여준다."""
    warn_rows = [row for row in rows if row["status"] == "warn"]
    warn_rows.sort(key=lambda row: row["pct"] - row["benchmark_pct"], reverse=True)
    return [
        Insight(
            "category_benchmark",
            "warning",
            f"{row['label']} 지출이 소득의 {row['pct']:.0f}%로 일반적인 가이드라인"
            f"({row['benchmark_pct']:.0f}%)보다 높아요. 여유가 생기면 저축·투자를 늘려보는 건 어때요?",
        )
        for row in warn_rows
    ]


def goal_pace_insight(
    actual: Decimal,
    target_monthly: Decimal,
    elapsed_ratio: Decimal | None = None,
    *,
    label: str = CURRENT_MONTH_LABEL,
    info_pct: float | None = None,
    critical_pct: float | None = None,
) -> Insight | None:
    """`elapsed_ratio`(진행 중인 달의 경과일/말일)가 있으면 월 계획 × 비율, 즉 "오늘까지 모았어야 할 몫" 대비로 판정한다
    — 달 초 납입 전에 "계획의 0%" critical이 뜨던 문제. 끝난 달은 None(월 계획 전체 대비). 진행 중인 달에 아직 납입이
    없으면 판정하지 않는다 — 월급날 자동이체 가구는 그날까지 0원이라 비율과 무관하게 0%가 된다."""
    if target_monthly <= 0:
        return None
    in_progress = elapsed_ratio is not None
    if in_progress and actual <= 0:
        return None
    info_pct = settings.goal_pace_info_pct if info_pct is None else info_pct
    critical_pct = settings.goal_pace_critical_pct if critical_pct is None else critical_pct
    pct = _pct(actual, target_monthly * elapsed_ratio if in_progress else target_monthly)
    basis = "오늘까지의 계획 페이스" if in_progress else "계획한 월 저축액"
    if pct < critical_pct:
        return Insight(
            "goal_pace",
            "critical",
            f"{label} 저축·투자가 {basis}의 {pct:.0f}%예요. 목표 페이스에 많이 못 미쳤어요. 이번 달엔 같이 지출을 점검해볼까요?",
        )
    if pct < info_pct:
        return Insight("goal_pace", "warning", f"{label} 저축·투자가 {basis}의 {pct:.0f}%예요. 우리 조금만 더 힘내볼까요?")
    return Insight(
        "goal_pace", "info", f"{label} 저축·투자가 {basis}의 {pct:.0f}% — 두 분 다 목표 페이스를 잘 지키고 있어요!"
    )


def month_elapsed_ratio(start: date, end: date, today: date) -> Decimal | None:
    """진행 중인 달이면 경과일/말일(오늘 포함), 끝났거나 아직 시작 안 한 달이면 None."""
    if not start <= today <= end:
        return None
    return Decimal(today.day) / Decimal(end.day)


def savings_execution_insight(
    surplus: Decimal, actual_saved: Decimal, warn_pct: float | None = None, critical_pct: float | None = None
) -> Insight | None:
    """Compares a finished month's theoretical surplus (income - expense) against what was actually
    deposited into savings/investment products that month, to check whether leftover money was
    actually put away rather than left sitting in checking."""
    if surplus <= 0:
        return None
    warn_pct = settings.savings_execution_warn_pct if warn_pct is None else warn_pct
    critical_pct = settings.savings_execution_critical_pct if critical_pct is None else critical_pct
    pct = _pct(actual_saved, surplus)
    if pct < critical_pct:
        return Insight(
            "savings_execution",
            "critical",
            f"남은 돈 {format_won(surplus)} 중 실제로 저축·투자한 금액은 "
            f"{format_won(actual_saved)}({pct:.0f}%)뿐이에요. 나머지는 계좌에 머물러 있어요.",
        )
    if pct < warn_pct:
        return Insight(
            "savings_execution",
            "warning",
            f"남은 돈 {format_won(surplus)} 중 {format_won(actual_saved)}({pct:.0f}%)만 저축·투자로 옮겨졌어요.",
        )
    return Insight(
        "savings_execution",
        "info",
        f"남은 돈의 {pct:.0f}%를 저축·투자로 옮겼어요. 두 분 다 잘하고 있어요!",
    )


def emergency_fund_insight(
    current_balance: Decimal | None,
    avg_monthly_fixed: Decimal,
    min_months: int | None = None,
    target_months: int | None = None,
) -> Insight | None:
    if current_balance is None or avg_monthly_fixed <= 0:
        return None
    min_months = settings.emergency_fund_min_months if min_months is None else min_months
    target_months = settings.emergency_fund_target_months if target_months is None else target_months
    months_covered = float(current_balance / avg_monthly_fixed)
    if months_covered < min_months:
        return Insight(
            "emergency_fund",
            "warning",
            f"비상금이 고정지출의 {months_covered:.1f}개월치입니다. 최소 {min_months}개월치를 목표로 해보세요.",
        )
    if months_covered < target_months:
        return Insight(
            "emergency_fund",
            "info",
            f"비상금이 고정지출의 {months_covered:.1f}개월치입니다. {target_months}개월치가 이상적이에요. 함께 조금씩 채워가요.",
        )
    return Insight(
        "emergency_fund", "info", f"비상금이 고정지출의 {months_covered:.1f}개월치로 충분합니다. 든든하게 잘 대비하고 있어요!"
    )


def account_structure_insight(structure: dict) -> Insight | None:
    """통장 구성 배분표(`account_structure_service.build`)를 보고 — 계획대로 공동 통장·용돈에 나누면 수입보다 많이 보내야
    하는 사람이 있으면 warning, 계좌 용도를 쓰기 시작했는데 공동 고정비·생활비 통장이 비었으면 info.
    수입을 모르는(`equal`) 달의 부족분은 근거가 없어 내지 않고, 용도를 하나도 정하지 않은 가구에는 권하지 않는다."""
    if structure["basis"] != "equal":
        short = [m for m in structure["members"] if m["remaining"] < 0]
        if short:
            worst = min(short, key=lambda m: m["remaining"])
            return Insight(
                "account_structure",
                "warning",
                f"계획대로 통장에 나누면 {worst['display_name']} 몫이 {format_won(-worst['remaining'])} 모자라요. "
                "공동 몫이나 용돈을 조정해 보세요.",
            )
    slots = structure["slots"]
    if any(slot["accounts"] for slot in slots):
        missing = [slot["label"] for slot in slots if slot["role"] in ("fixed", "living") and slot["status"] == "missing"]
        if missing:
            return Insight(
                "account_structure",
                "info",
                f"공동 {'·'.join(missing)}을 정하면 매달 누가 얼마를 보낼지 알려드려요.",
            )
    return None


@dataclass
class CoachingContext:
    """한 달 코칭에 필요한 값 묶음 — `compute_insights`가 한 번 모으고 규칙(`RULES`)은 여기서 읽기만 한다."""

    year_month: str
    label: str  # 문구의 달 이름(month_label)
    start: date
    end: date
    today: date
    thresholds: dict[str, float]
    totals: dict
    breakdown: list[dict]
    trailing_avg: dict[int, Decimal]
    budget_rows: list[dict]
    pace_actual: Decimal
    pace_target: Decimal
    actual_saved: Decimal
    benchmark_rows: list[dict]
    fund_context: tuple[Decimal | None, Decimal | None]
    structure: dict


def _savings_rate(ctx: CoachingContext) -> Iterable[Insight | None]:
    t = ctx.thresholds
    yield savings_rate_insight(ctx.totals, t["savings_rate_warn"], t["savings_rate_critical"], label=ctx.label)


def _fixed_cost_ratio(ctx: CoachingContext) -> Iterable[Insight | None]:
    t = ctx.thresholds
    yield fixed_cost_ratio_insight(ctx.totals, t["fixed_cost_ratio_warn"], t["fixed_cost_ratio_critical"])


def _discretionary_ratio(ctx: CoachingContext) -> Iterable[Insight | None]:
    yield discretionary_ratio_insight(ctx.totals, ctx.breakdown, ctx.thresholds["discretionary_ratio_warn"])


def _debt_ratio(ctx: CoachingContext) -> Iterable[Insight | None]:
    yield debt_ratio_insight(ctx.totals, ctx.breakdown, ctx.thresholds["debt_ratio_warn"])


def _goal_pace(ctx: CoachingContext) -> Iterable[Insight | None]:
    elapsed = month_elapsed_ratio(ctx.start, ctx.end, ctx.today)
    t = ctx.thresholds
    yield goal_pace_insight(
        ctx.pace_actual,
        ctx.pace_target,
        elapsed,
        label=ctx.label,
        info_pct=t["goal_pace_info_pct"],
        critical_pct=t["goal_pace_critical_pct"],
    )


def _savings_execution(ctx: CoachingContext) -> Iterable[Insight | None]:
    # 납입 전인 달 초에 "0원뿐" 경고가 되지 않도록 끝난 달만 본다.
    if ctx.end < ctx.today:
        t = ctx.thresholds
        yield savings_execution_insight(
            ctx.totals["savings"], ctx.actual_saved, t["savings_execution_warn_pct"], t["savings_execution_critical_pct"]
        )


def _budget_overrun(ctx: CoachingContext) -> Iterable[Insight | None]:
    return budget_overrun_insights(ctx.budget_rows)


def _variable_spend_trend(ctx: CoachingContext) -> Iterable[Insight | None]:
    return variable_spend_trend_insights(ctx.breakdown, ctx.trailing_avg, ctx.thresholds["variable_trend_flag_pct"])


def _category_benchmark(ctx: CoachingContext) -> Iterable[Insight | None]:
    return category_benchmark_insights(ctx.benchmark_rows)[: settings.category_benchmark_top_n]


def _emergency_fund(ctx: CoachingContext) -> Iterable[Insight | None]:
    current_balance, avg_fixed = ctx.fund_context
    if current_balance is not None:
        t = ctx.thresholds
        yield emergency_fund_insight(
            current_balance, avg_fixed, t["emergency_fund_min_months"], t["emergency_fund_target_months"]
        )


def _account_structure(ctx: CoachingContext) -> Iterable[Insight | None]:
    yield account_structure_insight(ctx.structure)


# 규칙 순서 = 같은 심각도 안에서 보이는 순서(정렬이 안정적이다). 새 규칙은 컨텍스트에 값을 더하고 여기에 한 줄.
RULES: tuple[Callable[[CoachingContext], Iterable[Insight | None]], ...] = (
    _savings_rate,
    _fixed_cost_ratio,
    _discretionary_ratio,
    _debt_ratio,
    _goal_pace,
    _savings_execution,
    _budget_overrun,
    _variable_spend_trend,
    _category_benchmark,
    _emergency_fund,
    _account_structure,
)


def build_context(
    db: Session,
    year_month: str | None = None,
    *,
    totals: dict | None = None,
    breakdown: list[dict] | None = None,
    goals: list[FinancialGoal] | None = None,
    actual_saved: Decimal | None = None,
    fund_context: tuple[Decimal | None, Decimal | None] | None = None,
    thresholds: dict[str, float] | None = None,
    benchmark_rows: list[dict] | None = None,
    structure: dict | None = None,
    today: date | None = None,
) -> CoachingContext:
    """호출부가 이미 같은 기간의 totals/breakdown/goals/thresholds/benchmark_rows를 조회·계산해둔
    경우, 넘겨받아 재조회·재계산을 피한다."""
    today = today or today_kst()
    year_month = year_month or year_month_str(today)
    month_start = parse_year_month(year_month)
    start, end = month_bounds(month_start)

    thresholds = thresholds if thresholds is not None else coaching_settings_service.get_thresholds(db)
    totals = totals if totals is not None else transaction_report_service.period_totals(db, start, end)
    breakdown = (
        breakdown if breakdown is not None else transaction_report_service.category_breakdown(db, start, end, "expense")
    )
    trailing_avg = transaction_trend_service.trailing_average_by_category(db, month_start, months=3, active_months_only=True)
    budget_rows = budget_service.budget_vs_actual(
        db,
        year_month,
        thresholds["budget_warn_pct"],
        thresholds["budget_critical_pct"],
        suggested=trailing_avg,
        breakdown=breakdown,
    )
    goal_rows = goals if goals is not None else goal_service.list_goals(db)
    planned_savings, deposits = savings_product_plan_service.plan_totals_for_month(db, year_month)
    pace_actual, pace_target = savings_coaching_service.savings_pace_basis(
        planned_savings, deposits, savings_coaching_service.goals_monthly_total(db, goal_rows), totals["savings"]
    )
    if actual_saved is None:
        actual_saved = savings_product_plan_service.deposits_total_for_month(db, year_month)
    if benchmark_rows is None:
        benchmark_rows = category_benchmark_rows(totals, breakdown, benchmark_pcts_from_thresholds(thresholds))
    if fund_context is None:
        fund_context = savings_coaching_service.emergency_fund_context(db, month_start)
    if structure is None:
        structure = account_structure_service.build(db, year_month, fund_context=fund_context)
    return CoachingContext(
        year_month=year_month,
        label=month_label(year_month, today),
        start=start,
        end=end,
        today=today,
        thresholds=thresholds,
        totals=totals,
        breakdown=breakdown,
        trailing_avg=trailing_avg,
        budget_rows=budget_rows,
        pace_actual=pace_actual,
        pace_target=pace_target,
        actual_saved=actual_saved,
        benchmark_rows=benchmark_rows,
        fund_context=fund_context,
        structure=structure,
    )


def run_rules(ctx: CoachingContext) -> list[Insight]:
    """`RULES`를 차례로 돌려 나온 인사이트에 그 달을 싣고 심각도순으로 정렬한다."""
    insights = [insight for rule in RULES for insight in rule(ctx) if insight]
    for insight in insights:
        insight.year_month = ctx.year_month
    insights.sort(key=lambda i: severity_rank(i.severity))
    return insights


def compute_insights(db: Session, year_month: str | None = None, **inputs) -> list[Insight]:
    """그 달(기본: 이번 달) 코칭 인사이트 — 값 모으기(`build_context`, 인자는 같다) + 규칙 실행(`run_rules`)."""
    return run_rules(build_context(db, year_month, **inputs))
