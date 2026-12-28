"""시계열·평균 집계 — 월별 추이(`monthly_trend`), 직전 N개월 평균(`trailing_average_by_*`), 카테고리 추이 차트,
연간 월별 표. 한 기간을 자르는 집계(합계·카테고리·부부별)는 `transaction_report_service`에 있고, 여기는 그걸
여러 달에 걸쳐 한 쿼리로 묶어 내는 쪽이다(`_monthly_totals_map`/`_category_breakdown_by_month`)."""

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.constants.sections import SECTIONS
from app.models.category import Category
from app.models.transaction import Transaction
from app.services import request_cache, transaction_report_service
from app.utils.dates import recent_month_starts, span_bounds, today_kst, year_bounds, year_month_str
from app.utils.money import whole_won


def _monthly_totals_map(db: Session, month_starts: list[date], until: date | None = None) -> dict[str, dict]:
    """transaction_report_service.period_totals(), batched into a single query, grouped by calendar month.
    `month_starts` must be the first-of-month dates to report on (need not be contiguous). `until`을 주면 그날 뒤 거래는 뺀다."""
    result = {year_month_str(m): transaction_report_service.empty_totals() for m in month_starts}
    if not month_starts:
        return result
    range_start, range_end = span_bounds(month_starts)
    if until is not None:
        range_end = min(range_end, until)
    rows = (
        db.query(Transaction.transaction_date, Transaction.type, Category.type, Transaction.amount)
        .join(Category, Transaction.category_id == Category.id)
        .filter(
            *transaction_report_service.period_expense_filters(range_start, range_end),
        )
        .all()
    )
    rows_by_month: dict[str, list] = {ym: [] for ym in result}
    for tx_date, *row in rows:
        bucket = rows_by_month.get(year_month_str(tx_date))
        if bucket is not None:  # month not requested (can't happen for contiguous callers, but keep it safe)
            bucket.append(row)
    return {ym: transaction_report_service.totals_from_rows(month_rows) for ym, month_rows in rows_by_month.items()}


def _category_breakdown_by_month(db: Session, month_starts: list[date], type_: str) -> dict[str, list[dict]]:
    """category_breakdown(), batched into a single query, grouped by calendar month."""
    by_month: dict[str, dict[int, dict]] = {year_month_str(m): {} for m in month_starts}
    if not month_starts:
        return by_month
    range_start, range_end = span_bounds(month_starts)
    rows = (
        db.query(
            Transaction.transaction_date,
            *transaction_report_service.CATEGORY_ROW_COLUMNS,
            Transaction.amount,
        )
        .join(Category, Transaction.category_id == Category.id)
        .filter(
            Transaction.type == type_,
            *transaction_report_service.period_expense_filters(range_start, range_end),
        )
        .all()
    )
    for tx_date, cat_id, *category_fields, amount in rows:
        bucket = by_month.get(year_month_str(tx_date))
        if bucket is None:
            continue
        entry = bucket.setdefault(cat_id, transaction_report_service.category_row(cat_id, *category_fields, Decimal("0")))
        entry["amount"] += amount or Decimal("0")
    return {ym: sorted(bucket.values(), key=lambda r: r["amount"], reverse=True) for ym, bucket in by_month.items()}


def category_breakdown_by_month(db: Session, months: list[date], type_: str = "expense") -> dict[str, list[dict]]:
    """여러 달의 카테고리별 합(`YYYY-MM` → 행 목록, 큰 순) — 한 쿼리. 기록이 없는 달은 빈 목록."""
    return _category_breakdown_by_month(db, months, type_)


def _active_count(per_month, has_data) -> int:
    """데이터가 있는 달 수(최소 1 — 전부 비면 합계도 0이라 나눠도 0)."""
    return max(sum(1 for m in per_month if has_data(m)), 1)


def monthly_trend(db: Session, months: int = 6, anchor: date | None = None) -> list[dict]:
    """Income/expense totals for the trailing `months` calendar months, oldest first."""
    anchor = anchor or today_kst()
    month_starts = recent_month_starts(anchor, months)
    return _monthly_rows(db, month_starts)


def _monthly_rows(db: Session, month_starts: list[date], until: date | None = None) -> list[dict]:
    """month_starts 순서대로 월별 합계 행(year_month + income/expense/fixed/variable/irregular/savings)."""
    totals_by_month = _monthly_totals_map(db, month_starts, until)
    return [{"year_month": ym, **totals_by_month[ym]} for ym in (year_month_str(m) for m in month_starts)]


@request_cache.memoized
def trailing_average_by_category(
    db: Session, anchor: date, months: int = 3, type_: str = "expense", *, active_months_only: bool = False
) -> dict[int, Decimal]:
    """Average per-category spend over the `months` immediately before anchor's month (excludes anchor's month).
    active_months_only: 나누는 달 수를 type_ 거래가 하나라도 있는 달로 한정한다 — 기록 시작 전 달을 0원으로
    넣어 평균이 희석되지 않게(절감 점검)."""
    month_starts = recent_month_starts(anchor, months, include_anchor=False)
    breakdown_by_month = _category_breakdown_by_month(db, month_starts, type_)
    totals: dict[int, Decimal] = {}
    for rows in breakdown_by_month.values():
        for row in rows:
            totals[row["category_id"]] = totals.get(row["category_id"], Decimal("0")) + row["amount"]
    divisor = _active_count(breakdown_by_month.values(), bool) if active_months_only else months
    return {cat_id: whole_won(total / divisor) for cat_id, total in totals.items()}


def trailing_average_by_section(
    db: Session, anchor: date, months: int = 3, *, active_months_only: bool = False
) -> dict[str, Decimal]:
    """Average income/fixed/variable/irregular totals over the `months` immediately before
    anchor's month (excludes anchor's month) — section-level counterpart to
    trailing_average_by_category, used to suggest next month's cashflow plan amounts.
    active_months_only: 수입·지출이 하나라도 있는 달만 센다(trailing_average_by_category와 같은 이유)."""
    month_starts = recent_month_starts(anchor, months, include_anchor=False)
    totals_by_month = _monthly_totals_map(db, month_starts)
    sums = {section: Decimal("0") for section in SECTIONS}
    for totals in totals_by_month.values():
        for section in SECTIONS:
            sums[section] += totals[section]
    divisor = (
        _active_count(totals_by_month.values(), lambda t: t["income"] or t["expense"]) if active_months_only else months
    )
    return {section: whole_won(total / divisor) for section, total in sums.items()}


def category_monthly_trend(
    db: Session, months: int = 6, anchor: date | None = None, type_: str = "expense", top_n: int = 6
) -> dict:
    """Per-category spend for each of the trailing `months` calendar months, for a
    multi-line trend chart. Only the top `top_n` categories (by total spend across the
    window) get their own series; everything else is folded into a '기타' series."""
    anchor = anchor or today_kst()
    month_starts = recent_month_starts(anchor, months)
    month_keys = [year_month_str(m) for m in month_starts]
    breakdown_by_month = _category_breakdown_by_month(db, month_starts, type_)
    monthly_breakdowns: list[list[dict]] = [breakdown_by_month[ym] for ym in month_keys]

    totals_by_category: dict[int, dict] = {}
    for breakdown in monthly_breakdowns:
        for row in breakdown:
            entry = totals_by_category.setdefault(
                row["category_id"], {"name": row["name"], "color": row["color"], "total": Decimal("0")}
            )
            entry["total"] += row["amount"]

    top_ids = sorted(totals_by_category, key=lambda cid: totals_by_category[cid]["total"], reverse=True)[:top_n]
    top_id_set = set(top_ids)

    series = []
    for cat_id in top_ids:
        meta = totals_by_category[cat_id]
        amounts = []
        for breakdown in monthly_breakdowns:
            row = next((r for r in breakdown if r["category_id"] == cat_id), None)
            amounts.append(row["amount"] if row else Decimal("0"))
        series.append({"category_id": cat_id, "name": meta["name"], "color": meta["color"], "amounts": amounts})

    other_amounts = [
        sum((r["amount"] for r in breakdown if r["category_id"] not in top_id_set), Decimal("0"))
        for breakdown in monthly_breakdowns
    ]
    if any(other_amounts):
        series.append({"category_id": None, "name": "기타", "color": "#888888", "amounts": other_amounts})

    return {"months": month_keys, "series": series}


def yearly_monthly_breakdown(db: Session, year: int, *, until: date | None = None) -> list[dict]:
    """Jan-Dec totals for a specific calendar year (unlike monthly_trend, which is
    a trailing window ending at an anchor date). `until`을 주면 그날 뒤 거래는 뺀다(진행 중인 해의 결산 — 미리 적은 거래)."""
    return _monthly_rows(db, [date(year, month, 1) for month in range(1, 13)], until)


def yearly_totals(db: Session, year: int) -> dict:
    start, end = year_bounds(year)
    return transaction_report_service.period_totals(db, start, end)
