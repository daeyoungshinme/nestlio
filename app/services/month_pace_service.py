"""지난달 같은 날까지와 견준 이번 달 생활비(변동 지출) — 홈 "이번 달 흐름"의 한 줄.

고정비(월세·통신비)는 내는 날이 달마다 달라 날짜까지 끊어 견주면 엉뚱하게 늘고 줄며, 비정기는 목돈이라 페이스가 아니다.
그래서 변동 지출만 본다(환불 차감·저축 제외 — `transaction_report_service.category_breakdown`과 같은 기준).
"""

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.services import transaction_report_service
from app.utils.dates import month_bounds, shift_month

_MIN_DAY = 3  # 월초 하루이틀은 견줄 만큼 쌓이지 않는다
_TOP = 2
_MIN_CATEGORY_DIFF = Decimal("10000")


def same_day_last_month(today: date) -> date:
    """지난달의 같은 날 — 지난달이 더 짧으면 그 달 말일(3월 31일 → 2월 28일)."""
    last_start = shift_month(month_bounds(today)[0], -1)
    return last_start.replace(day=min(today.day, month_bounds(last_start)[1].day))


def compute(day: int, this_rows: list[dict], last_rows: list[dict]) -> dict | None:
    """카테고리별 합계 행 두 묶음(이번 달·지난달 같은 날까지)에서 변동 지출 합·차이와 가장 많이 늘어난 카테고리.
    지난달 같은 기간에 변동 지출 기록이 없으면 None."""
    this = {r["category_id"]: r for r in this_rows if r["type"] == "variable"}
    last = {r["category_id"]: r for r in last_rows if r["type"] == "variable"}
    last_total = sum((r["amount"] for r in last.values()), Decimal("0"))
    if last_total <= 0:
        return None
    this_total = sum((r["amount"] for r in this.values()), Decimal("0"))
    increases = []
    for category_id in this.keys() | last.keys():
        now = this[category_id]["amount"] if category_id in this else Decimal("0")
        before = last[category_id]["amount"] if category_id in last else Decimal("0")
        if now - before >= _MIN_CATEGORY_DIFF:
            name = (this.get(category_id) or last[category_id])["name"]
            increases.append(
                {"category_id": category_id, "name": name, "amount": now, "last_amount": before, "diff": now - before}
            )
    increases.sort(key=lambda r: (-r["diff"], r["name"]))
    return {
        "day": day,
        "this_total": this_total,
        "last_total": last_total,
        "diff": this_total - last_total,
        "increases": increases[:_TOP],
    }


def build(db: Session, today: date) -> dict | None:
    """이번 달 1일~오늘과 지난달 1일~같은 날의 변동 지출. 월초 이틀과 지난달 기록이 없으면 None."""
    if today.day < _MIN_DAY:
        return None
    start = month_bounds(today)[0]
    last_start = shift_month(start, -1)
    last_end = same_day_last_month(today)
    result = compute(
        today.day,
        transaction_report_service.category_breakdown(db, start, today, "expense"),
        transaction_report_service.category_breakdown(db, last_start, last_end, "expense"),
    )
    if result is not None:
        result["year_month"] = start.strftime("%Y-%m")
        result["last_day"] = last_end.day
    return result
