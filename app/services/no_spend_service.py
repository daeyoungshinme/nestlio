"""무지출 데이 — 생활비(변동·비정기 지출)를 한 푼도 안 쓴 날. 홈 "이번 달 흐름"의 한 줄과 가계부 달력 표시가 쓴다.

- 고정비(월세·통신비·자동이체)와 저축은 보지 않는다 — 정해진 돈이라 "안 쓴 날"을 깨지 않는다. 환불(음수 지출)만 있는 날도
  무지출이다(쓴 게 아니라 돌아온 돈). 부부 합쳐 센다(누가 썼든 그날 쓴 날).
- 센 기간: 그 달 1일 ~ 어제(이번 달 — 오늘은 아직 끝나지 않았다) 또는 말일(지난 달). 가구의 첫 거래 날짜보다 앞선 날은
  세지 않는다 — 쓰기 시작한 달에 기록하기 전 날들이 무지출로 잡히지 않게.
- 지난달 비교는 같은 길이(이번 달이면 1일 ~ 어제와 같은 날, 지난달이 짧으면 말일). 그 기간을 하나도 셀 수 없으면 None.
"""

from datetime import date, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.transaction import Transaction
from app.services.transaction_report_service import period_expense_filters
from app.utils.dates import month_bounds, parse_year_month, shift_month

# 생활비로 보는 카테고리 유형 — 고정비는 정해진 돈이라 뺀다
SPENDING_CATEGORY_TYPES = ("variable", "irregular")


def compute(spent_days: set[date], start: date, end: date) -> list[date]:
    """`start`~`end`(둘 다 포함) 중 쓴 날이 아닌 날. `end`가 `start`보다 앞이면 빈 목록."""
    days = []
    day = start
    while day <= end:
        if day not in spent_days:
            days.append(day)
        day += timedelta(days=1)
    return days


def _span(month_start: date, month_end: date, last_day: int | None, first_day: date | None) -> tuple[date, date] | None:
    """센 기간 — 그 달 `last_day`일(없으면 말일)까지, 첫 거래 날 전은 빼고. 셀 날이 없으면 None."""
    if first_day is None:
        return None
    end = month_end if last_day is None else month_start.replace(day=min(last_day, month_end.day))
    start = max(month_start, first_day)
    return (start, end) if start <= end else None


def _spent_days(db: Session, start: date, end: date) -> set[date]:
    rows = (
        db.query(Transaction.transaction_date)
        .join(Category, Transaction.category_id == Category.id)
        .filter(
            *period_expense_filters(start, end),
            Transaction.type == "expense",
            Transaction.amount > 0,  # 환불만 있는 날은 무지출
            Category.type.in_(SPENDING_CATEGORY_TYPES),
        )
        .distinct()
        .all()
    )
    return {day for (day,) in rows}


def build(db: Session, year_month: str, *, today: date) -> dict:
    """그 달의 무지출 날짜·개수·센 날 수와 지난달 같은 기간 비교. 오지 않은 달은 빈 결과(미래 날을 무지출로 세지 않는다)."""
    month_start, month_end = month_bounds(parse_year_month(year_month))
    empty = {"year_month": year_month, "days": [], "count": 0, "counted_days": 0, "previous": None}
    current = month_start <= today <= month_end
    if month_start > today or (current and today.day == 1):
        return empty  # 이번 달은 어제까지 — 1일엔 셀 날이 없다
    last_day = today.day - 1 if current else None
    prev_start, prev_end = month_bounds(shift_month(month_start, -1))
    first_day = db.query(func.min(Transaction.transaction_date)).scalar()

    span = _span(month_start, month_end, last_day, first_day)
    prev_span = _span(prev_start, prev_end, last_day, first_day)
    spans = [s for s in (span, prev_span) if s is not None]
    if not spans:
        return empty
    spent = _spent_days(db, min(s[0] for s in spans), max(s[1] for s in spans))

    days = compute(spent, *span) if span else []
    previous = None
    if prev_span is not None:
        prev_days = compute(spent, *prev_span)
        previous = {"count": len(prev_days), "counted_days": (prev_span[1] - prev_span[0]).days + 1}
    return {
        "year_month": year_month,
        "days": days,
        "count": len(days),
        "counted_days": (span[1] - span[0]).days + 1 if span else 0,
        "previous": previous,
    }
