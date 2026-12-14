"""다가오는 큰 지출 — 다음 달부터 몇 달 안에 올 비정기 지출을 미리 모아 보인다(명절·자동차세·연납 보험 등).

세 곳에서 찾고 같은 돈은 한 번만 센다: 연간계획의 비정기 항목(몇 달에만 있는 것), 매년 반복거래, 그리고 계획에도 반복거래에도
없는 **작년 같은 달**의 비정기 지출. 이번 달 안의 일은 `month_outlook_service`가 본다."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from sqlalchemy.orm import Session

from app.config import settings
from app.models.category import Category
from app.models.transaction import Transaction
from app.services import annual_plan_service, recurring_service
from app.services.transaction_report_service import period_expense_filters
from app.utils.dates import month_bounds, shift_month, year_month_str
from app.utils.money import whole_won

UpcomingSource = Literal["plan", "recurring", "last_year"]

MONTHS_AHEAD = 3
# 이보다 여러 달에 금액이 있는 계획 항목은 매달 나눠 잡은 예산(평균·할부)이지 한 번에 나갈 돈이 아니다 — 분기마다 내는 것까지
_ONE_OFF_MAX_MONTHS = 4


@dataclass(frozen=True)
class UpcomingExpense:
    source: UpcomingSource
    name: str
    amount: Decimal
    category_id: int | None = None
    due_date: date | None = None  # 매년 반복거래만 날짜를 안다
    memo: str | None = None  # 작년 지출 중 가장 큰 것의 메모


def monthly_reserve(totals: list[Decimal]) -> Decimal:
    """다음 달부터의 달별 합(`totals`)을 모자라지 않게 내려면 이번 달부터 매달 떼어 둘 금액 — n달 뒤 지출까지 n번 모은다."""
    best = cumulative = Decimal("0")
    for months, total in enumerate(totals, start=1):
        cumulative += total
        best = max(best, cumulative / months)
    return whole_won(best)


def _planned(db: Session, year_month: str) -> list[UpcomingExpense]:
    result = []
    for item, amount in annual_plan_service.monthly_targets_for_month(db, year_month):
        if item.section != "irregular" or item.recurring_expense_id is not None or item.installment_total is not None:
            continue
        if amount <= 0 or sum(1 for t in item.monthly_targets if t.target_amount > 0) > _ONE_OFF_MAX_MONTHS:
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


def _last_year(db: Session, start: date, end: date) -> list[UpcomingExpense]:
    """작년 그 달의 비정기 카테고리 지출(카테고리별, 환불 차감). 반복거래로 적힌 것은 지금 살아 있으면 반복거래로 잡히고,
    지출 묶음(결혼 준비 등)은 한 번뿐인 일이라 뺀다."""
    rows = (
        db.query(Category.id, Category.name, Transaction.amount, Transaction.description)
        .join(Category, Transaction.category_id == Category.id)
        .filter(
            *period_expense_filters(start, end),
            Transaction.type == "expense",
            Category.type == "irregular",
            Category.is_active.is_(True),
            Transaction.recurring_expense_id.is_(None),
            Transaction.expense_project_item_id.is_(None),
        )
        .order_by(Transaction.amount.desc(), Transaction.id)
        .all()
    )
    totals: dict[tuple[int, str], Decimal] = defaultdict(lambda: Decimal("0"))
    memos: dict[int, str | None] = {}
    for category_id, name, amount, memo in rows:
        totals[(category_id, name)] += amount
        memos.setdefault(category_id, (memo or "").strip() or None)  # 금액이 큰 순이라 첫 행이 가장 큰 지출
    return [
        UpcomingExpense("last_year", name, amount, category_id, memo=memos[category_id])
        for (category_id, name), amount in totals.items()
    ]


def combine(
    planned: list[UpcomingExpense], recurring: list[UpcomingExpense], last_year: list[UpcomingExpense]
) -> list[UpcomingExpense]:
    """한 달 치를 겹치지 않게 합친다(금액 큰 순). 반복거래는 이름이 같거나 카테고리·금액이 같은 계획과 같은 돈이고, 작년 지출은
    그 카테고리를 계획·반복거래가 이미 다루면 뺀다."""

    def same(a: UpcomingExpense, b: UpcomingExpense) -> bool:
        return a.name.strip() == b.name.strip() or (
            a.category_id is not None and a.category_id == b.category_id and a.amount == b.amount
        )

    known = [*recurring, *(p for p in planned if not any(same(p, r) for r in recurring))]
    covered_ids = {k.category_id for k in known}
    covered_names = {k.name.strip() for k in known}
    known += [e for e in last_year if e.category_id not in covered_ids and e.name.strip() not in covered_names]
    return sorted(known, key=lambda e: (-e.amount, e.name))


def build(db: Session, today: date) -> dict:
    """다음 달부터 `MONTHS_AHEAD`개월. 큰 지출(`upcoming_expense_min_amount` 이상)이 없는 달은 뺀다."""
    minimum = Decimal(settings.upcoming_expense_min_amount)
    this_month = month_bounds(today)[0]
    months = []
    for ahead in range(1, MONTHS_AHEAD + 1):
        start, end = month_bounds(shift_month(this_month, ahead))
        last_start, last_end = month_bounds(shift_month(start, -12))
        items = [
            e
            for e in combine(
                _planned(db, year_month_str(start)), _recurring(db, start, end), _last_year(db, last_start, last_end)
            )
            if e.amount >= minimum
        ]
        months.append(
            {
                "year_month": year_month_str(start),
                "total": sum((e.amount for e in items), Decimal("0")),
                "items": items,
            }
        )
    return {
        "months": [m for m in months if m["items"]],
        "total": sum((m["total"] for m in months), Decimal("0")),
        "monthly_reserve": monthly_reserve([m["total"] for m in months]),
    }
