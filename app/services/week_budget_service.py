"""이번 주 생활비(변동 지출) — 이번 달 변동비 예산을 남은 날에 나눠 이번 주 몫과 남은 돈을 보인다.

- 주는 월요일 ~ 일요일(`dates.week_bounds`, 주간 메일과 같은 기준)을 이번 달 안으로 자른다 — 월초·월말 주는 짧다.
- 달 예산은 이번 달 계획의 변동비 섹션 합, 없으면 직전 3개월 변동비 평균(기록 있는 달만). 둘 다 0이면 없음.
- 실적은 변동 카테고리 지출(환불 차감·저축 제외, 부부 합쳐 — `transaction_report_service.period_totals`의 `variable`).
- 이번 주 몫 = (달 예산 − 이번 주 전까지 쓴 돈, 0 아래면 0) × 이번 주 날 수 ÷ 이번 주 시작부터 말일까지 날 수.
  주 시작 시점으로 고정한다 — 이번 주에 많이 써도 몫은 줄지 않고 남은 돈이 준다(다음 주 몫이 줄어든다).
- 이번 주 쓴 돈은 주 시작 ~ 오늘(미래 날짜로 미리 적은 거래는 빼고).
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy.orm import Session

from app.services import cashflow_plan_service, request_cache, transaction_report_service, transaction_trend_service
from app.utils.dates import month_bounds, week_bounds, year_month_str
from app.utils.money import whole_won

Basis = Literal["plan", "average"]


@dataclass(frozen=True)
class WeekSpan:
    start: date  # 이번 달 안으로 자른 주 시작
    end: date  # 이번 달 안으로 자른 주 끝


def week_span(today: date) -> WeekSpan:
    """오늘이 든 월~일 주를 이번 달 안으로 자른 기간."""
    month_start, month_end = month_bounds(today)
    start, end = week_bounds(today)
    return WeekSpan(max(start, month_start), min(end, month_end))


def compute(
    today: date, month_budget: Decimal, spent_before_week: Decimal, spent_this_week: Decimal, basis: Basis
) -> dict:
    """달 예산·이번 주 전까지 쓴 돈·이번 주 쓴 돈으로 이번 주 몫과 남은 돈. 순수 계산."""
    span = week_span(today)
    month_end = month_bounds(today)[1]
    week_days = (span.end - span.start).days + 1
    rest_days = (month_end - span.start).days + 1
    remaining = max(month_budget - spent_before_week, Decimal("0"))
    budget = whole_won(remaining * week_days / rest_days)
    left = budget - spent_this_week
    days_left = (span.end - today).days + 1
    return {
        "basis": basis,
        "week_start": span.start,
        "week_end": span.end,
        "month_budget": month_budget,
        "budget": budget,
        "spent": spent_this_week,
        "left": left,
        "days_left": days_left,
        # 내림 — 하루 금액 × 남은 날이 남은 돈을 넘지 않게(이번 달 남은 돈과 같은 규칙)
        "daily_left": whole_won(left / days_left, floor=True) if left > 0 else None,
    }


def month_budget(db: Session, today: date) -> tuple[Decimal, Basis] | None:
    """이번 달 변동비 예산과 그 기준 — 계획의 변동비 섹션 합, 없으면 직전 3개월 평균. 둘 다 0이면 None."""
    items = cashflow_plan_service.list_items(db, year_month_str(today))
    planned = sum((item.amount for item in items if item.section == "variable"), Decimal("0"))
    if planned > 0:
        return planned, "plan"
    average = transaction_trend_service.trailing_average_by_section(db, today, active_months_only=True)["variable"]
    if average > 0:
        return average, "average"
    return None


@request_cache.scoped
def build(db: Session, today: date) -> dict | None:
    """오늘 기준 이번 주 생활비. 변동비 계획도 지난 기록도 없으면 None."""
    found = month_budget(db, today)
    if found is None:
        return None
    budget, basis = found
    span = week_span(today)
    month_start = month_bounds(today)[0]
    before = (
        transaction_report_service.period_totals(db, month_start, span.start - timedelta(days=1))["variable"]
        if span.start > month_start
        else Decimal("0")
    )
    this_week = transaction_report_service.period_totals(db, span.start, today)["variable"]
    return compute(today, budget, before, this_week, basis)
