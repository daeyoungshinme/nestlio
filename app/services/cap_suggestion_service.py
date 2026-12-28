"""지출 상한 챌린지의 상한 제안 — 고른 카테고리를 지난 3개월에 보통 얼마 썼는지를 챌린지 기간 길이로 환산한다.

- 지난 3개월은 오늘이 든 달 **앞** 3개월(이번 달은 아직 덜 써서 뺀다). 지출은 예산 실적과 같은 기준(환불 차감·저축 제외,
  부부 합쳐 — `transaction_trend_service.category_breakdown_by_month`).
- 가구에 지출 기록이 하나도 없는 달은 세지 않는다(기록을 시작하기 전 달이 0원으로 들어가 평균이 낮아지지 않게 — 절감
  점검의 `active_months_only`와 같은 이유). 기록이 있는 달에 고른 카테고리를 안 썼으면 그 달은 0원으로 센다.
- 하루 평균 = 센 달들의 합 ÷ 센 달들의 날 수, 기간 환산 = 하루 평균 × 기간 일수. 칩은 [평균만큼 | 10% 덜 | 20% 덜]을 천 원
  단위로 내려 준다(0원이 되는 칩은 뺀다).
- 묶을 카테고리 검사(`goal_service._cap_categories`)와 달리 쓰지 않게 된 카테고리도 받는다 — 예전 챌린지를 다시 할 때 그
  카테고리의 평균도 볼 수 있게. 저장하지 않는 안내 전용이다.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.category import Category
from app.services import goal_service, transaction_trend_service
from app.utils.dates import month_bounds, recent_month_starts, today_kst, year_month_str
from app.utils.money import whole_won

LOOKBACK_MONTHS = 3
# 이만큼 덜 쓰는 상한을 칩으로 — 0은 평균만큼
OFF_PCTS = (0, 10, 20)
# 칩 금액을 내리는 단위(원)
ROUND_UNIT = Decimal("1000")
# 상한 챌린지 기간의 상한 — 무지출 챌린지 목표 날 수와 같은 한 해
MAX_PERIOD_DAYS = 366


class CapSuggestionError(goal_service.CapChallengeError):
    pass


@dataclass(frozen=True)
class MonthSpend:
    """센 달 하나 — 그 달 날 수와 고른 카테고리 지출 합."""

    days: int
    amount: Decimal


def round_down(amount: Decimal) -> Decimal:
    return (amount // ROUND_UNIT) * ROUND_UNIT


def compute(months: list[MonthSpend], period_days: int) -> dict:
    """센 달들로 기간 환산 평균과 칩. 센 달이 없으면 평균 None·칩 없음."""
    if not months:
        return {"months_counted": 0, "period_days": period_days, "average_amount": None, "options": []}
    total = sum((m.amount for m in months), Decimal("0"))
    days = sum(m.days for m in months)
    average = whole_won(max(total, Decimal("0")) * period_days / days)
    options = []
    for off_pct in OFF_PCTS:
        amount = round_down(average * (100 - off_pct) / 100)
        if amount > 0:
            options.append({"off_pct": off_pct, "amount": amount})
    return {"months_counted": len(months), "period_days": period_days, "average_amount": average, "options": options}


def _check(db: Session, category_ids: list[int], start: date, end: date) -> list[int]:
    ids = list(dict.fromkeys(category_ids))
    if not ids:
        raise CapSuggestionError("카테고리를 하나 이상 골라 주세요.")
    if len(ids) > goal_service.MAX_CAP_CATEGORIES:
        raise CapSuggestionError(f"카테고리는 {goal_service.MAX_CAP_CATEGORIES}개까지 고를 수 있어요.")
    if start > end:
        raise CapSuggestionError("종료일은 시작일보다 앞설 수 없어요.")
    if (end - start).days + 1 > MAX_PERIOD_DAYS:
        raise CapSuggestionError(f"챌린지 기간은 {MAX_PERIOD_DAYS}일까지예요.")
    found = {c.id: c for c in db.query(Category).filter(Category.id.in_(ids))}
    for category_id in ids:
        category = found.get(category_id)
        if category is None:
            raise CapSuggestionError("고른 카테고리를 찾을 수 없어요.")
        if category.kind != "expense" or category.is_savings:
            raise CapSuggestionError(f"'{category.name}'은(는) 지출 카테고리가 아니라 상한을 정할 수 없어요.")
    return ids


def build(db: Session, category_ids: list[int], start: date, end: date, today: date | None = None) -> dict:
    ids = set(_check(db, category_ids, start, end))
    month_starts = recent_month_starts(today or today_kst(), LOOKBACK_MONTHS, include_anchor=False)
    by_month = transaction_trend_service.category_breakdown_by_month(db, month_starts)
    months = [
        MonthSpend(
            days=(month_bounds(month_start)[1] - month_start).days + 1,
            amount=sum((row["amount"] for row in rows if row["category_id"] in ids), Decimal("0")),
        )
        for month_start, rows in ((m, by_month[year_month_str(m)]) for m in month_starts)
        # 가구에 지출 기록이 하나라도 있는 달만 센다
        if rows
    ]
    return compute(months, (end - start).days + 1)
