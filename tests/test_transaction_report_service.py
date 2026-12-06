"""transaction_report_service 전용 — 기본 합계·분류는 test_transaction_service.py, 환불 음수는
test_transaction_refund_service.py가 본다. 여기는 가계부 목록 필터와 같은 의미여야 하는 합계 필터."""

from datetime import date
from decimal import Decimal

from app.services import transaction_report_service, transaction_service
from tests.factories import make_transaction, make_user

AUG = (date(2026, 8, 1), date(2026, 8, 31))


def test_period_totals_filters_match_transaction_list(seeded_db):
    """목록 아래 합계는 같은 필터의 목록과 같은 집합을 더한다 — 필터마다 목록 금액 합과 대조한다."""
    db, me, food, rent, salary = (seeded_db[k] for k in ("db", "user", "food", "rent", "salary"))
    spouse = make_user(db)
    make_transaction(db, me, food, "10000")
    make_transaction(db, spouse, food, "20000")
    make_transaction(db, me, rent, "500000")
    make_transaction(db, spouse, salary, "3000000", type_="income")

    for filters, expense, income in (
        ({"category_id": food.id}, "30000", "0"),
        ({"type_": "income"}, "0", "3000000"),
        ({"user_id": spouse.id}, "20000", "3000000"),
        ({"category_id": food.id, "user_id": me.id}, "10000", "0"),
    ):
        totals = transaction_report_service.period_totals(db, *AUG, **filters)
        listed = transaction_service.list_transactions(db, *AUG, **filters)
        assert (totals["expense"], totals["income"]) == (Decimal(expense), Decimal(income)), filters
        assert sum(t.amount for t in listed) == Decimal(expense) + Decimal(income), filters
