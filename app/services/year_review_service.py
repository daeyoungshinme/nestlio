"""연말 부부 결산 — 한 해를 한 장으로 돌아본다(`GET /reports/year-review`).

계획 › 연간의 실적 분석(`dashboard_service.yearly_report` — 월별 표·카테고리·벤치마크)이 "계획 대비 숫자"라면 이쪽은 부부가
함께 돌아보는 요약이다: 한 해 수입·지출·저축률, 각자 모은 돈, 가장 많이 쓴 달·카테고리·태그, 이룬 목표, 순자산 변화,
정산한 달. 집계는 기존 함수(`period_snapshot`·`yearly_monthly_breakdown`·`tag_service.summary`)를 그대로 쓴다 — 가계부·
월간 회고와 같은 기준(저축 제외·환불 차감)이다. 읽기만 한다."""

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.constants.sections import SECTIONS
from app.models.financial_goal import FinancialGoal
from app.models.net_worth_snapshot import NetWorthSnapshot
from app.services import (
    annual_plan_service,
    gift_ledger_service,
    request_cache,
    settlement_service,
    tag_service,
    transaction_report_service,
    transaction_trend_service,
)
from app.utils.dates import year_bounds

TOP_CATEGORIES = 5
TOP_TAGS = 5
TOP_PLAN_CATEGORIES = 3


def _savings_rate(income: Decimal, expense: Decimal) -> Decimal | None:
    """수입 대비 남긴 돈(수입 − 지출)의 % — 수입이 없으면 None. 소수 첫째 자리."""
    if income <= 0:
        return None
    return ((income - expense) / income * 100).quantize(Decimal("0.1"))


def _net_worth_change(db: Session, year: int) -> dict | None:
    """그해 순자산 변화. 스냅샷 `YYYY-MM`은 그달 1일에 찍은 값(`monthly-net-worth-snapshot` — 전달 말 잔액)이라 한 해는
    그해 1월 스냅샷(연초)부터 이듬해 1월 스냅샷(연말)까지다. 연초 기록이 없으면 그해 첫 스냅샷, 연말 기록이 아직 없으면
    (올해·1월 1일 아침) 마지막 스냅샷. 둘이 같거나 없으면 None."""
    snapshots = (
        db.query(NetWorthSnapshot)
        .filter(NetWorthSnapshot.year_month >= f"{year}-01", NetWorthSnapshot.year_month <= f"{year + 1}-01")
        .order_by(NetWorthSnapshot.year_month)
        .all()
    )
    if len(snapshots) < 2:
        return None
    first, last = snapshots[0], snapshots[-1]
    return {
        "start_date": first.snapshot_date,
        "start": first.net_worth,
        "end_date": last.snapshot_date,
        "end": last.net_worth,
        "change": last.net_worth - first.net_worth,
    }


def _goals_achieved(db: Session, start: date, end: date) -> list[dict]:
    """그해 처음 목표액에 닿은 목표(보관한 것 포함 — 이룬 건 기록이다). 이룬 날 순."""
    goals = (
        db.query(FinancialGoal)
        .filter(FinancialGoal.achieved_on >= start, FinancialGoal.achieved_on <= end)
        .order_by(FinancialGoal.achieved_on, FinancialGoal.id)
        .all()
    )
    return [
        {
            "goal_id": g.id,
            "name": g.name,
            "kind": g.kind,
            "required_amount": g.required_amount,
            "achieved_on": g.achieved_on,
            # 무지출 챌린지만 — 금액 대신 "무지출 N일"
            "target_days": g.target_days if g.kind == "challenge" and g.challenge_metric == "no_spend_days" else None,
            "challenge_metric": g.challenge_metric if g.kind == "challenge" else "amount",
        }
        for g in goals
    ]


def _category_row(row: dict) -> dict:
    return {"category_id": row["category_id"], "name": row["name"], "budget": row["budget"], "actual": row["actual"]}


def _plan_vs_actual(db: Session, year: int, today: date) -> dict | None:
    """그해 연간계획 대비 실적 — 계획 › 연간과 같은 계산(`summary_for_year`·`category_budget_vs_actual`). 계획이 없으면 None.
    섹션은 지나간 달까지의 계획(`target_to_date`) 대비 실적. 카테고리는 한 해 예산 대비 실적이라, 진행 중인 해의 "덜 쓴 곳"은
    아직 남은 달 몫이 섞여 의미가 없어 끝난 해에만 준다(많이 쓴 곳 = 이미 한 해 예산을 넘긴 곳)."""
    items = annual_plan_service.list_items(db, year)
    if not items:
        return None
    # 카테고리 없이 이름만 적은 지출 항목("생활비" 등)이 있는 섹션은 그 섹션 카테고리 지출이 그 항목으로 계획돼 있다 —
    # 카테고리 예산이 없다고 "계획에 없던 지출"로 부르지 않는다
    free_sections = {
        item.section
        for item in items
        if item.section != "income"
        and item.effective_category_id is None
        and any(mt.target_amount > 0 for mt in item.monthly_targets)
    }
    summary = annual_plan_service.summary_for_year(db, year, today)
    sections = [
        {"section": section, "planned": summary[section]["target_to_date"], "actual": summary[section]["actual"]}
        for section in SECTIONS
        if summary[section]["annual_target"] or summary[section]["actual"]
    ]
    rows = annual_plan_service.category_budget_vs_actual(db, year)
    over = [r for r in rows if r["budget"] > 0 and r["actual"] > r["budget"]]
    unplanned = [r for r in rows if r["budget"] <= 0 and r["actual"] > 0 and r["type"] not in free_sections]
    under = [] if year >= today.year else [r for r in rows if r["budget"] > 0 and r["actual"] < r["budget"]]
    return {
        "sections": sections,
        "over_categories": [
            _category_row(r) for r in sorted(over, key=lambda r: r["actual"] - r["budget"], reverse=True)
        ][:TOP_PLAN_CATEGORIES],
        "unplanned_categories": [
            _category_row(r) for r in sorted(unplanned, key=lambda r: r["actual"], reverse=True)
        ][:TOP_PLAN_CATEGORIES],
        "under_categories": [
            _category_row(r) for r in sorted(under, key=lambda r: r["budget"] - r["actual"], reverse=True)
        ][:TOP_PLAN_CATEGORIES],
    }


def _same_day_last_year(day: date) -> date:
    """1년 전 같은 날 — 2월 29일은 28일로."""
    try:
        return day.replace(year=day.year - 1)
    except ValueError:
        return day.replace(year=day.year - 1, day=28)


def _previous_year(db: Session, year: int, end: date) -> dict | None:
    """지난해 같은 기간(1월 1일 ~ 그해 `end`의 1년 전 날)의 합계 — 진행 중인 올해를 지난해 한 해 전체와 비교하면 늘 적어
    보인다. 그 기간 수입·지출 기록이 없으면 None."""
    start, prev_end = date(year - 1, 1, 1), _same_day_last_year(end)
    totals = transaction_report_service.period_totals(db, start, prev_end)
    if totals["income"] == 0 and totals["expense"] == 0:
        return None
    owner_totals = transaction_report_service.totals_by_owner(db, start, prev_end)
    return {
        "start": start,
        "end": prev_end,
        "income": totals["income"],
        "expense": totals["expense"],
        "savings": totals["savings"],
        "savings_investment": sum((o["savings_investment"] for o in owner_totals), Decimal("0")),
        "savings_rate_pct": _savings_rate(totals["income"], totals["expense"]),
    }


@request_cache.scoped
def build(db: Session, year: int, *, today: date) -> dict:
    """`year`의 결산. 올해면 1월 1일 ~ 오늘(`in_progress`, `end`) — 미래 날짜로 미리 적은 거래는 합계·달·태그·지난해 비교에서
    뺀다(지난해 쪽은 1년 전 오늘까지라 같은 기간끼리). 계획 대비(`plan`)만은 계획 › 연간과 숫자가 같도록 그 화면 기준 그대로다."""
    in_progress = year == today.year
    start, end = year_bounds(year)
    if in_progress:
        end = min(end, today)
    snapshot = transaction_report_service.period_snapshot(db, start, end)
    totals, owner_totals = snapshot["totals"], snapshot["owner_totals"]
    monthly = transaction_trend_service.yearly_monthly_breakdown(db, year, until=end)
    active = [row for row in monthly if row["income"] != 0 or row["expense"] != 0]
    biggest = max(active, key=lambda row: row["expense"], default=None)
    tags = [row for row in tag_service.summary(db, start, end) if row["expense"] > 0]
    settled = settlement_service.settled_in_year(db, year)
    return {
        "year": year,
        "in_progress": in_progress,
        "end": end,
        "months_with_records": len(active),
        "totals": totals,
        "savings_investment": sum((o["savings_investment"] for o in owner_totals), Decimal("0")),
        "savings_rate_pct": _savings_rate(totals["income"], totals["expense"]),
        "owner_totals": owner_totals,
        "biggest_expense_month": None if biggest is None or biggest["expense"] <= 0 else {
            "year_month": biggest["year_month"],
            "expense": biggest["expense"],
        },
        "monthly_average_expense": (
            None if not active else (totals["expense"] / len(active)).quantize(Decimal("1"))
        ),
        "top_categories": snapshot["breakdown"][:TOP_CATEGORIES],
        "top_tags": tags[:TOP_TAGS],
        "goals_achieved": _goals_achieved(db, start, end),
        "net_worth": _net_worth_change(db, year),
        "settled_months": len(settled),
        "settled_total": sum((s["amount"] for s in settled), Decimal("0")),
        # 그해 경조사 장부(장부 날짜 기준, 올해면 오늘까지) — 기록이 없으면 None
        "gifts": gift_ledger_service.period_summary(db, start, end),
        "plan": _plan_vs_actual(db, year, today),
        # 올해(진행 중)면 지난해도 오늘의 1년 전 날까지
        "previous_year": _previous_year(db, year, end),
    }
