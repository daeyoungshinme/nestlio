"""비정기 카테고리에 실제로 쓴 돈 — "언제 다시 나갈지"를 어림하는 쪽(다가오는 큰 지출, 새해 계획 마법사)이 함께 쓴다."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session, aliased

from app.models.category import Category
from app.models.transaction import Transaction
from app.services.transaction_report_service import period_expense_filters
from app.utils import lunar_holidays
from app.utils.dates import shift_month, year_month_of, year_month_str
from app.utils.money import whole_won

# 한 해에 이보다 여러 달 쓰거나 잡은 것은 매달 나눠 쓰는 돈(평균·할부)이지 한 번에 나갈 돈이 아니다 — 분기마다 내는 것까지
ONE_OFF_MAX_MONTHS = 4


@dataclass(frozen=True)
class IrregularSpending:
    category_id: int
    category_name: str
    amount: Decimal  # 환불은 음수
    spent_on: date
    memo: str | None  # 환불은 원 거래의 메모

    @property
    def next_year_month(self) -> str:
        """이듬해 이 돈이 다시 나갈 달 — 설·추석 지출은 이듬해 그 명절이 있는 달, 나머지는 같은 달."""
        # 메모가 어느 명절인지 말하면 메모로, 아니면 카테고리 이름("명절비")으로
        moved = lunar_holidays.next_year_date(self.spent_on, self.memo or "") or lunar_holidays.next_year_date(
            self.spent_on, self.category_name
        )
        return year_month_str(moved or shift_month(self.spent_on, 12))


def list_spending(db: Session, start: date, end: date, *, include_recurring: bool) -> list[IrregularSpending]:
    """기간 안의 비정기 카테고리 지출(금액 큰 순). 지출 묶음(결혼 준비 등)은 한 번뿐인 일이라 뺀다."""
    original = aliased(Transaction)
    query = (
        db.query(
            Category.id,
            Category.name,
            Transaction.amount,
            Transaction.transaction_date,
            func.coalesce(original.description, Transaction.description),
        )
        .join(Category, Transaction.category_id == Category.id)
        .outerjoin(original, Transaction.refund_of_id == original.id)
        .filter(
            *period_expense_filters(start, end),
            Transaction.type == "expense",
            Category.type == "irregular",
            Category.is_active.is_(True),
            Transaction.expense_project_item_id.is_(None),
        )
        .order_by(Transaction.amount.desc(), Transaction.id)
    )
    if not include_recurring:
        query = query.filter(Transaction.recurring_expense_id.is_(None))
    return [IrregularSpending(*row) for row in query.all()]


def _recorded_months(db: Session, start: date, end: date) -> int:
    """기간 안에 지출 기록이 하나라도 있는 달 수 — 가계부를 쓰기 전 달은 0원이 아니라 모르는 달이다."""
    days = db.query(Transaction.transaction_date).filter(
        *period_expense_filters(start, end), Transaction.type == "expense"
    )
    return len({year_month_str(day) for (day,) in days.distinct()})


def plan_months(db: Session, start: date, end: date, year: int) -> dict[int, dict[str, Decimal]]:
    """기간(1년)에 쓴 비정기 지출을 `year`년 계획으로 옮긴다 — 카테고리 → 달별 금액.

    기록한 달의 1/3(`ONE_OFF_MAX_MONTHS`/12) 이하에만 쓴 카테고리는 쓴 달에 그 금액을 넣고(작년에 쓴 명절 돈은 `year`년의 그
    명절이 있는 달), 더 자주 쓴 카테고리는 기록한 달의 평균을 매달 넣는다."""
    spent: dict[int, dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: Decimal("0")))
    for row in list_spending(db, start, end, include_recurring=True):
        month = int(row.next_year_month[5:]) if row.spent_on.year == year - 1 else row.spent_on.month
        spent[row.category_id][year_month_of(year, month)] += row.amount
    recorded = _recorded_months(db, start, end)
    result = {}
    for category_id, months in spent.items():
        paid = {ym: whole_won(amount) for ym, amount in sorted(months.items()) if amount > 0}
        if len(paid) * 12 > recorded * ONE_OFF_MAX_MONTHS:
            average = whole_won(sum(months.values(), Decimal("0")) / recorded)
            paid = {year_month_of(year, m): average for m in range(1, 13)} if average > 0 else {}
        if paid:
            result[category_id] = paid
    return result
