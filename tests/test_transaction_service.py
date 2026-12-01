import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import ANY, patch

import pytest

from app.models.account import Account
from app.models.category import Category
from app.models.deleted_transaction import DeletedTransaction
from app.models.growlio_push_queue import GrowlioPushQueue
from app.models.savings_product import SavingsProduct
from app.models.transaction import Transaction
from app.models.user import User
from app.services import (
    growlio_client,
    growlio_push_service,
    transaction_report_service,
    transaction_service,
    transaction_trash_service,
    transaction_trend_service,
    transaction_validation,
)


def test_period_totals_splits_fixed_and_variable(seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]

    transaction_service.create_transaction(db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("800000"), transaction_date=date(2026, 7, 1))
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("50000"), transaction_date=date(2026, 7, 10))
    transaction_service.create_transaction(db, user_id=user.id, category_id=seeded_db["salary"].id, type_="income", amount=Decimal("3000000"), transaction_date=date(2026, 7, 25))

    totals = transaction_report_service.period_totals(db, date(2026, 7, 1), date(2026, 7, 31))

    assert totals["income"] == Decimal("3000000")
    assert totals["expense"] == Decimal("850000")
    assert totals["fixed"] == Decimal("800000")
    assert totals["variable"] == Decimal("50000")
    assert totals["irregular"] == Decimal("0")
    assert totals["savings"] == Decimal("2150000")


def test_period_totals_splits_irregular_separately(seeded_db):
    db, user, rent, events = seeded_db["db"], seeded_db["user"], seeded_db["rent"], seeded_db["events"]

    transaction_service.create_transaction(db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("800000"), transaction_date=date(2026, 7, 1))
    transaction_service.create_transaction(db, user_id=user.id, category_id=events.id, type_="expense", amount=Decimal("150000"), transaction_date=date(2026, 7, 12))

    totals = transaction_report_service.period_totals(db, date(2026, 7, 1), date(2026, 7, 31))

    assert totals["expense"] == Decimal("950000")
    assert totals["fixed"] == Decimal("800000")
    assert totals["variable"] == Decimal("0")
    assert totals["irregular"] == Decimal("150000")


def test_period_totals_excludes_out_of_range_transactions(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]

    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("10000"), transaction_date=date(2026, 6, 30))
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("20000"), transaction_date=date(2026, 7, 15))
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("30000"), transaction_date=date(2026, 8, 1))

    totals = transaction_report_service.period_totals(db, date(2026, 7, 1), date(2026, 7, 31))

    assert totals["expense"] == Decimal("20000")


def test_monthly_trend_orders_oldest_first(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("10000"), transaction_date=date(2026, 7, 15))

    trend = transaction_trend_service.monthly_trend(db, months=3, anchor=date(2026, 7, 20))

    assert [row["year_month"] for row in trend] == ["2026-05", "2026-06", "2026-07"]
    assert trend[-1]["expense"] == Decimal("10000")
    assert trend[0]["expense"] == Decimal("0")


def test_category_monthly_trend_orders_oldest_first_and_fills_gaps(seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("50000"), transaction_date=date(2026, 6, 10))
    transaction_service.create_transaction(db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("800000"), transaction_date=date(2026, 7, 1))

    trend = transaction_trend_service.category_monthly_trend(db, months=3, anchor=date(2026, 7, 20))

    assert trend["months"] == ["2026-05", "2026-06", "2026-07"]
    by_name = {s["name"]: s["amounts"] for s in trend["series"]}
    assert by_name["식비"] == [Decimal("0"), Decimal("50000"), Decimal("0")]
    assert by_name["주거비"] == [Decimal("0"), Decimal("0"), Decimal("800000")]


def test_category_monthly_trend_folds_extra_categories_into_other(seeded_db):
    db, user, food, rent, events = (
        seeded_db["db"],
        seeded_db["user"],
        seeded_db["food"],
        seeded_db["rent"],
        seeded_db["events"],
    )
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("300000"), transaction_date=date(2026, 7, 1))
    transaction_service.create_transaction(db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("200000"), transaction_date=date(2026, 7, 1))
    transaction_service.create_transaction(db, user_id=user.id, category_id=events.id, type_="expense", amount=Decimal("100000"), transaction_date=date(2026, 7, 1))

    trend = transaction_trend_service.category_monthly_trend(db, months=1, anchor=date(2026, 7, 1), top_n=2)

    names = [s["name"] for s in trend["series"]]
    assert names == ["식비", "주거비", "기타"]
    other_series = trend["series"][-1]
    assert other_series["category_id"] is None
    assert other_series["amounts"] == [Decimal("100000")]


def _add_savings_category_and_product(db, growlio_account_id=None):
    category = Category(name="저축/투자", type="fixed", color="#10b981", is_savings=True, sort_order=0)
    product = SavingsProduct(
        name="적금",
        current_balance=Decimal("100000"),
        monthly_saving_amount=Decimal("0"),
        growlio_account_id=growlio_account_id,
    )
    db.add_all([category, product])
    db.commit()
    db.refresh(category)
    db.refresh(product)
    return category, product


def test_create_transaction_with_savings_product_link_increments_balance(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db)

    transaction_service.create_transaction(
        db,
        user_id=user.id,
        category_id=savings_category.id,
        type_="expense",
        amount=Decimal("50000"),
        transaction_date=date(2026, 7, 1),
        savings_product_id=product.id,
    )

    db.refresh(product)
    assert product.current_balance == Decimal("150000")


def test_create_transaction_savings_link_rejects_non_savings_category(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    _, product = _add_savings_category_and_product(db)

    with pytest.raises(transaction_validation.InvalidSavingsLinkError):
        transaction_service.create_transaction(
            db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("10000"), transaction_date=date(2026, 7, 1), savings_product_id=product.id
        )


def test_create_transaction_savings_link_rejects_income_type(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db)

    with pytest.raises(transaction_validation.InvalidSavingsLinkError):
        transaction_service.create_transaction(
            db,
            user_id=user.id,
            category_id=seeded_db["salary"].id,
            type_="income",
            amount=Decimal("10000"),
            transaction_date=date(2026, 7, 1),
            savings_product_id=product.id,
        )


def test_update_transaction_savings_link_amount_change_adjusts_balance(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db)
    tx = transaction_service.create_transaction(
        db,
        user_id=user.id,
        category_id=savings_category.id,
        type_="expense",
        amount=Decimal("50000"),
        transaction_date=date(2026, 7, 1),
        savings_product_id=product.id,
    )

    transaction_service.update_transaction(
        db,
        tx.id,
        amount=Decimal("80000"),
        type="expense",
        category_id=savings_category.id,
        transaction_date=date(2026, 7, 1),
        description=None,
        payment_method=None,
        account_id=None,
        savings_product_id=product.id,
    )

    db.refresh(product)
    assert product.current_balance == Decimal("180000")


def test_update_transaction_removing_savings_link_reverts_balance(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db)
    tx = transaction_service.create_transaction(
        db,
        user_id=user.id,
        category_id=savings_category.id,
        type_="expense",
        amount=Decimal("50000"),
        transaction_date=date(2026, 7, 1),
        savings_product_id=product.id,
    )

    transaction_service.update_transaction(
        db,
        tx.id,
        amount=Decimal("50000"),
        type="expense",
        category_id=savings_category.id,
        transaction_date=date(2026, 7, 1),
        description=None,
        payment_method=None,
        account_id=None,
        savings_product_id=None,
    )

    db.refresh(product)
    assert product.current_balance == Decimal("100000")


def test_delete_transaction_with_savings_link_reverts_balance(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db)
    tx = transaction_service.create_transaction(
        db,
        user_id=user.id,
        category_id=savings_category.id,
        type_="expense",
        amount=Decimal("50000"),
        transaction_date=date(2026, 7, 1),
        savings_product_id=product.id,
    )

    transaction_service.delete_transaction(db, tx.id)

    db.refresh(product)
    assert product.current_balance == Decimal("100000")


def test_period_totals_excludes_savings_linked_transactions(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    savings_category, product = _add_savings_category_and_product(db)
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("50000"), transaction_date=date(2026, 7, 10))
    transaction_service.create_transaction(
        db,
        user_id=user.id,
        category_id=savings_category.id,
        type_="expense",
        amount=Decimal("300000"),
        transaction_date=date(2026, 7, 1),
        savings_product_id=product.id,
    )

    totals = transaction_report_service.period_totals(db, date(2026, 7, 1), date(2026, 7, 31))

    assert totals["expense"] == Decimal("50000")
    assert totals["fixed"] == Decimal("0")


def test_category_breakdown_excludes_savings_linked_transactions(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db)
    transaction_service.create_transaction(
        db,
        user_id=user.id,
        category_id=savings_category.id,
        type_="expense",
        amount=Decimal("300000"),
        transaction_date=date(2026, 7, 1),
        savings_product_id=product.id,
    )

    breakdown = transaction_report_service.category_breakdown(db, date(2026, 7, 1), date(2026, 7, 31), "expense")

    assert breakdown == []


def test_category_breakdown_filters_by_user(seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    spouse2 = User(email="spouse2@example.com", display_name="Spouse 2")
    db.add(spouse2)
    db.commit()
    db.refresh(spouse2)

    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("50000"), transaction_date=date(2026, 7, 5))
    transaction_service.create_transaction(db, user_id=spouse2.id, category_id=rent.id, type_="expense", amount=Decimal("800000"), transaction_date=date(2026, 7, 1))

    breakdown = transaction_report_service.category_breakdown(db, date(2026, 7, 1), date(2026, 7, 31), "expense", user.id)

    assert len(breakdown) == 1
    assert breakdown[0]["category_id"] == food.id
    assert breakdown[0]["amount"] == Decimal("50000")


def test_totals_by_owner_splits_per_spouse_and_shared(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    spouse2 = User(email="spouse2@example.com", display_name="Spouse 2")
    db.add(spouse2)
    db.commit()
    db.refresh(spouse2)

    # recorded by user, but owned by spouse2 - totals_by_owner must follow owner_user_id, not
    # who recorded it (that's Transaction.user_id, the wrong axis for this).
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("30000"), transaction_date=date(2026, 7, 6), owner_user_id=spouse2.id
    )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=seeded_db["salary"].id, type_="income", amount=Decimal("2000000"), transaction_date=date(2026, 7, 1), owner_user_id=user.id
    )
    # no owner_user_id -> shared ("공통")
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("100000"), transaction_date=date(2026, 7, 10))

    by_owner = transaction_report_service.totals_by_owner(db, date(2026, 7, 1), date(2026, 7, 31))

    by_name = {row["display_name"]: row for row in by_owner}
    assert set(by_name) == {"Spouse 1", "Spouse 2", "공통"}
    assert by_name["Spouse 1"]["income"] == Decimal("2000000")
    assert by_name["Spouse 1"]["expense"] == Decimal("0")
    assert by_name["Spouse 2"]["expense"] == Decimal("30000")
    assert by_name["Spouse 2"]["income"] == Decimal("0")
    assert by_name["공통"]["owner_user_id"] is None
    assert by_name["공통"]["expense"] == Decimal("100000")
    assert by_name["공통"]["savings"] == Decimal("-100000")


def test_totals_by_owner_always_includes_shared_bucket_even_with_no_transactions(seeded_db):
    db = seeded_db["db"]

    by_owner = transaction_report_service.totals_by_owner(db, date(2026, 7, 1), date(2026, 7, 31))

    by_name = {row["display_name"]: row for row in by_owner}
    assert by_name["공통"]["income"] == Decimal("0")
    assert by_name["Spouse 1"]["income"] == Decimal("0")


def test_totals_by_owner_tracks_savings_investment_separately_from_expense(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db)
    transaction_service.create_transaction(
        db,
        user_id=user.id,
        category_id=savings_category.id,
        type_="expense",
        amount=Decimal("300000"),
        transaction_date=date(2026, 7, 1),
        savings_product_id=product.id,
        owner_user_id=user.id,
    )

    by_owner = transaction_report_service.totals_by_owner(db, date(2026, 7, 1), date(2026, 7, 31))

    by_name = {row["display_name"]: row for row in by_owner}
    assert by_name["Spouse 1"]["savings_investment"] == Decimal("300000")
    # savings-linked transactions must not leak into expense/savings (period_totals convention)
    assert by_name["Spouse 1"]["expense"] == Decimal("0")


def test_category_breakdown_by_owner_splits_per_spouse_and_shared(seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    spouse2 = User(email="spouse2@example.com", display_name="Spouse 2")
    db.add(spouse2)
    db.commit()
    db.refresh(spouse2)

    transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("30000"), transaction_date=date(2026, 7, 6), owner_user_id=spouse2.id
    )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("800000"), transaction_date=date(2026, 7, 1), owner_user_id=user.id
    )
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("100000"), transaction_date=date(2026, 7, 10))

    spouse2_breakdown = transaction_report_service.category_breakdown_by_owner(
        db, date(2026, 7, 1), date(2026, 7, 31), "expense", spouse2.id
    )
    shared_breakdown = transaction_report_service.category_breakdown_by_owner(
        db, date(2026, 7, 1), date(2026, 7, 31), "expense", "shared"
    )
    all_breakdown = transaction_report_service.category_breakdown_by_owner(
        db, date(2026, 7, 1), date(2026, 7, 31), "expense", None
    )

    assert [row["amount"] for row in spouse2_breakdown] == [Decimal("30000")]
    assert [row["amount"] for row in shared_breakdown] == [Decimal("100000")]
    assert sum((row["amount"] for row in all_breakdown), Decimal("0")) == Decimal("930000")


@pytest.mark.parametrize(
    "owner_totals",
    [
        [],
        [{"owner_user_id": None, "display_name": "공통", "savings": Decimal("100000")}],
        [{"owner_user_id": uuid.uuid4(), "display_name": "혼자", "savings": Decimal("100000")}],
    ],
)
def test_rank_owner_contributions_none_when_fewer_than_two_contributors(owner_totals):
    assert transaction_report_service.rank_owner_contributions(owner_totals) is None


def test_rank_owner_contributions_marks_sole_leader():
    id1, id2 = uuid.uuid4(), uuid.uuid4()
    owner_totals = [
        {"owner_user_id": id1, "display_name": "민준", "savings": Decimal("300000")},
        {"owner_user_id": id2, "display_name": "서연", "savings": Decimal("500000")},
    ]

    ranked = transaction_report_service.rank_owner_contributions(owner_totals)

    assert [o["display_name"] for o in ranked] == ["서연", "민준"]  # savings 내림차순
    assert ranked[0]["is_leader"] is True
    assert ranked[1]["is_leader"] is False


def test_rank_owner_contributions_no_leader_on_tie():
    id1, id2 = uuid.uuid4(), uuid.uuid4()
    owner_totals = [
        {"owner_user_id": id1, "display_name": "민준", "savings": Decimal("400000")},
        {"owner_user_id": id2, "display_name": "서연", "savings": Decimal("400000")},
    ]

    ranked = transaction_report_service.rank_owner_contributions(owner_totals)

    assert all(o["is_leader"] is False for o in ranked)


def test_owner_spending_detail_batches_across_owners(seeded_db):
    """owner_spending_detail()이 owner마다 반복 쿼리하지 않고 배치 조회한 결과가, 여전히
    owner별 최근 3개월 평균 대비 초과 지출만 하이라이트하는지 확인한다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    spouse2 = User(email="spouse2@example.com", display_name="Spouse 2")
    db.add(spouse2)
    db.commit()
    db.refresh(spouse2)

    # spouse2: 최근 3개월(4~6월) 식비 평균 10,000원, 이번 달(7월)은 40,000원 -> 초과 하이라이트
    for month in (4, 5, 6):
        transaction_service.create_transaction(
            db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("10000"), transaction_date=date(2026, month, 5), owner_user_id=spouse2.id
        )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("40000"), transaction_date=date(2026, 7, 10), owner_user_id=spouse2.id
    )
    # spouse1(user): 매달 동일 금액 -> 평균과 같아 하이라이트 없음
    for month in (4, 5, 6, 7):
        transaction_service.create_transaction(
            db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("20000"), transaction_date=date(2026, month, 15), owner_user_id=user.id
        )

    owner_totals = transaction_report_service.totals_by_owner(db, date(2026, 7, 1), date(2026, 7, 31))
    highlights = transaction_report_service.owner_spending_detail(
        db, date(2026, 7, 1), date(2026, 7, 31), owner_totals, date(2026, 7, 1)
    )

    by_owner = {h["owner_user_id"]: h for h in highlights}
    assert user.id not in by_owner
    assert spouse2.id in by_owner
    assert by_owner[spouse2.id]["category_name"] == "식비"
    assert by_owner[spouse2.id]["amount"] == Decimal("40000")
    assert by_owner[spouse2.id]["avg_amount"] == Decimal("10000")


def test_top_overspend_categories_only_returns_categories_above_average():
    current = [
        {"category_id": 1, "name": "식비", "amount": Decimal("150000")},
        {"category_id": 2, "name": "교통비", "amount": Decimal("40000")},
    ]
    avg = {1: Decimal("100000"), 2: Decimal("50000")}

    highlights = transaction_report_service.top_overspend_categories(current, avg, top_n=2)

    assert len(highlights) == 1
    assert highlights[0]["category_name"] == "식비"
    assert highlights[0]["delta"] == Decimal("50000")


def test_frequent_unique_transactions_dedupes_same_combo_keeping_latest(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("4500"), transaction_date=date(2026, 7, 1), description="커피"
    )
    latest = transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("4500"), transaction_date=date(2026, 7, 10), description="커피"
    )

    recent = transaction_service.frequent_unique_transactions(db, "expense", today=date(2026, 7, 15))

    assert len(recent) == 1
    assert recent[0].id == latest.id


def test_frequent_unique_transactions_filters_by_type_and_is_savings(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    savings_category, product = _add_savings_category_and_product(db)
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("10000"), transaction_date=date(2026, 7, 1))
    transaction_service.create_transaction(db, user_id=user.id, category_id=seeded_db["salary"].id, type_="income", amount=Decimal("3000000"), transaction_date=date(2026, 7, 2))
    transaction_service.create_transaction(
        db,
        user_id=user.id,
        category_id=savings_category.id,
        type_="expense",
        amount=Decimal("300000"),
        transaction_date=date(2026, 7, 3),
        savings_product_id=product.id,
    )

    today = date(2026, 7, 15)
    expense_only = transaction_service.frequent_unique_transactions(db, "expense", today, is_savings=False)
    savings_only = transaction_service.frequent_unique_transactions(db, "expense", today, is_savings=True)
    income_only = transaction_service.frequent_unique_transactions(db, "income", today)

    assert [tx.category_id for tx in expense_only] == [food.id]
    assert [tx.category_id for tx in savings_only] == [savings_category.id]
    assert [tx.category_id for tx in income_only] == [seeded_db["salary"].id]


def test_frequent_unique_transactions_respects_limit_and_recency_tiebreak(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    for day, amount in enumerate([1000, 2000, 3000], start=1):
        transaction_service.create_transaction(
            db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal(amount), transaction_date=date(2026, 7, day), description=f"item-{amount}"
        )

    recent = transaction_service.frequent_unique_transactions(db, "expense", today=date(2026, 7, 15), limit=2)

    assert len(recent) == 2
    assert recent[0].amount == Decimal("3000")
    assert recent[1].amount == Decimal("2000")


def test_frequent_unique_transactions_ranks_by_registration_count_over_recency(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    for day in (1, 5, 10):
        transaction_service.create_transaction(
            db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("4500"), transaction_date=date(2026, 7, day), description="커피"
        )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("9000"), transaction_date=date(2026, 7, 12), description="장보기"
    )

    ranked = transaction_service.frequent_unique_transactions(db, "expense", today=date(2026, 7, 15))

    assert [tx.description for tx in ranked] == ["커피", "장보기"]


def test_frequent_unique_transactions_ignores_entries_outside_since_days_window(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("4500"), transaction_date=date(2026, 1, 1), description="옛날 커피"
    )

    ranked = transaction_service.frequent_unique_transactions(
        db, "expense", today=date(2026, 7, 15), since_days=90
    )

    assert ranked == []


def test_trailing_average_by_section_averages_months_before_anchor(seeded_db):
    db, user, salary, food, rent = (
        seeded_db["db"],
        seeded_db["user"],
        seeded_db["salary"],
        seeded_db["food"],
        seeded_db["rent"],
    )
    transaction_service.create_transaction(db, user_id=user.id, category_id=salary.id, type_="income", amount=Decimal("3000000"), transaction_date=date(2026, 5, 15))
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("100000"), transaction_date=date(2026, 5, 20))
    transaction_service.create_transaction(db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("800000"), transaction_date=date(2026, 6, 1))
    # anchor 월(7월) 거래는 평균 계산에서 제외돼야 한다
    transaction_service.create_transaction(db, user_id=user.id, category_id=salary.id, type_="income", amount=Decimal("9000000"), transaction_date=date(2026, 7, 1))

    avg = transaction_trend_service.trailing_average_by_section(db, anchor=date(2026, 7, 15), months=2)

    assert avg["income"] == Decimal("1500000")  # (3M + 0) / 2
    assert avg["variable"] == Decimal("50000")  # (100000 + 0) / 2
    assert avg["fixed"] == Decimal("400000")  # (0 + 800000) / 2
    assert avg["irregular"] == Decimal("0")


def test_create_transaction_pushes_deposit_to_linked_growlio_account(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db, growlio_account_id="growlio-acct-1")

    with patch.object(growlio_client, "push_transaction") as mock_push:
        tx = transaction_service.create_transaction(
            db,
            user_id=user.id,
            category_id=savings_category.id,
            type_="expense",
            amount=Decimal("50000"),
            transaction_date=date(2026, 7, 1),
            savings_product_id=product.id,
            bearer_token="token-abc",
        )

    mock_push.assert_called_once_with("token-abc", "growlio-acct-1", "DEPOSIT", Decimal("50000"), date(2026, 7, 1), external_ref=ANY)
    assert getattr(tx, "growlio_sync_failed", False) is False


def test_create_transaction_without_bearer_token_skips_growlio_push(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db, growlio_account_id="growlio-acct-1")

    with patch.object(growlio_client, "push_transaction") as mock_push:
        transaction_service.create_transaction(
            db,
            user_id=user.id,
            category_id=savings_category.id,
            type_="expense",
            amount=Decimal("50000"),
            transaction_date=date(2026, 7, 1),
            savings_product_id=product.id,
        )

    mock_push.assert_not_called()


def test_create_transaction_savings_product_without_growlio_link_skips_push(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db)  # growlio_account_id=None

    with patch.object(growlio_client, "push_transaction") as mock_push:
        transaction_service.create_transaction(
            db,
            user_id=user.id,
            category_id=savings_category.id,
            type_="expense",
            amount=Decimal("50000"),
            transaction_date=date(2026, 7, 1),
            savings_product_id=product.id,
            bearer_token="token-abc",
        )

    mock_push.assert_not_called()


def test_create_transaction_growlio_push_failure_does_not_raise_and_flags_tx(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db, growlio_account_id="growlio-acct-1")

    with patch.object(
        growlio_client, "push_transaction", side_effect=growlio_client.GrowlioRequestError("boom")
    ):
        tx = transaction_service.create_transaction(
            db,
            user_id=user.id,
            category_id=savings_category.id,
            type_="expense",
            amount=Decimal("50000"),
            transaction_date=date(2026, 7, 1),
            savings_product_id=product.id,
            bearer_token="token-abc",
        )

    db.refresh(product)
    assert product.current_balance == Decimal("150000")  # 로컬 저장/잔액 조정은 정상 완료
    assert tx.growlio_sync_failed is True


def test_bulk_delete_stops_sending_after_first_growlio_failure(seeded_db):
    """growlio가 응답하지 않으면 행마다 타임아웃을 기다리지 않는다 — 나머지는 큐에 남겨 다음 화면 로드 때 보낸다."""
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db, growlio_account_id="growlio-acct-1")
    with patch.object(growlio_client, "push_transaction"):
        ids = [
            transaction_service.create_transaction(
                db,
                user_id=user.id,
                category_id=savings_category.id,
                type_="expense",
                amount=Decimal("10000"),
                transaction_date=date(2026, 7, 1),
                savings_product_id=product.id,
                bearer_token="token-abc",
            ).id
            for _ in range(3)
        ]

    with patch.object(
        growlio_client, "push_transaction", side_effect=growlio_client.GrowlioRequestError("down")
    ) as mock_push:
        deleted, missing = transaction_service.bulk_delete_transactions(db, ids, bearer_token="token-abc")

    assert (deleted, missing) == (3, [])
    assert mock_push.call_count == 1
    unsent = db.query(GrowlioPushQueue).filter(GrowlioPushQueue.sent_at.is_(None)).count()
    assert unsent == 3


def test_update_transaction_pushes_withdrawal_then_deposit_symmetrically(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db, growlio_account_id="growlio-acct-1")
    with patch.object(growlio_client, "push_transaction"):
        tx = transaction_service.create_transaction(
            db,
            user_id=user.id,
            category_id=savings_category.id,
            type_="expense",
            amount=Decimal("50000"),
            transaction_date=date(2026, 7, 1),
            savings_product_id=product.id,
            bearer_token="token-abc",
        )

    with patch.object(growlio_client, "push_transaction") as mock_push:
        transaction_service.update_transaction(
            db,
            tx.id,
            bearer_token="token-abc",
            amount=Decimal("80000"),
            type="expense",
            category_id=savings_category.id,
            transaction_date=date(2026, 7, 2),
            description=None,
            payment_method=None,
            account_id=None,
            savings_product_id=product.id,
        )

    assert mock_push.call_count == 2
    mock_push.assert_any_call("token-abc", "growlio-acct-1", "WITHDRAWAL", Decimal("50000"), date(2026, 7, 1), external_ref=ANY)
    mock_push.assert_any_call("token-abc", "growlio-acct-1", "DEPOSIT", Decimal("80000"), date(2026, 7, 2), external_ref=ANY)


def test_update_transaction_memo_only_edit_skips_balance_and_growlio(seeded_db):
    """수정 폼은 모든 필드를 다시 보낸다 — 금액·상품·날짜가 그대로면 잔액조정/growlio 출금+입금을 하지 않는다."""
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db, growlio_account_id="growlio-acct-1")
    with patch.object(growlio_client, "push_transaction"):
        tx = transaction_service.create_transaction(
            db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("50000"), transaction_date=date(2026, 7, 1),
            savings_product_id=product.id, bearer_token="token-abc",
        )
    db.refresh(product)
    balance_before = product.current_balance

    with patch.object(growlio_client, "push_transaction") as mock_push:
        transaction_service.update_transaction(
            db, tx.id, bearer_token="token-abc",
            amount=Decimal("50000"), type="expense", category_id=savings_category.id,
            transaction_date=date(2026, 7, 1), description="메모만 수정", payment_method=None,
            account_id=None, savings_product_id=product.id,
        )

    mock_push.assert_not_called()
    db.refresh(product)
    assert product.current_balance == balance_before
    assert tx.description == "메모만 수정"


def test_delete_transaction_pushes_withdrawal(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db, growlio_account_id="growlio-acct-1")
    with patch.object(growlio_client, "push_transaction"):
        tx = transaction_service.create_transaction(
            db,
            user_id=user.id,
            category_id=savings_category.id,
            type_="expense",
            amount=Decimal("50000"),
            transaction_date=date(2026, 7, 1),
            savings_product_id=product.id,
            bearer_token="token-abc",
        )

    with patch.object(growlio_client, "push_transaction") as mock_push:
        transaction_service.delete_transaction(db, tx.id, bearer_token="token-abc")

    mock_push.assert_called_once_with("token-abc", "growlio-acct-1", "WITHDRAWAL", Decimal("50000"), date(2026, 7, 1), external_ref=ANY)


def test_trailing_averages_are_whole_won(seeded_db):
    """평균이 33333.333…으로 나가면 Numeric(12,2)에 33333.33으로 저장돼 제안값과 영원히 달라진다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("100000"), transaction_date=date(2026, 6, 10))

    by_category = transaction_trend_service.trailing_average_by_category(db, date(2026, 7, 15), months=3)
    by_section = transaction_trend_service.trailing_average_by_section(db, date(2026, 7, 15), months=3)

    assert by_category[food.id] == Decimal("33333")
    assert by_section["variable"] == Decimal("33333")


def test_create_transaction_rolls_back_with_balance_adjustment_failure(seeded_db):
    """거래 저장과 잔액 조정은 한 커밋 — 잔액 조정이 실패하면 거래도 남지 않아야 한다."""
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db)

    with patch.object(transaction_service.savings_product_service, "adjust_balance", side_effect=RuntimeError("boom")):
        with pytest.raises(RuntimeError):
            transaction_service.create_transaction(
                db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("50000"), transaction_date=date(2026, 7, 1),
                savings_product_id=product.id,
            )
    db.rollback()

    assert db.query(Transaction).count() == 0
    db.refresh(product)
    assert product.current_balance == Decimal("100000")


def test_delete_transaction_pushes_growlio_only_after_commit(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db, growlio_account_id="growlio-acct-1")
    with patch.object(growlio_client, "push_transaction"):
        tx = transaction_service.create_transaction(
            db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("50000"), transaction_date=date(2026, 7, 1),
            savings_product_id=product.id, bearer_token="tok",
        )
    tx_id = tx.id

    with patch.object(db, "commit", side_effect=RuntimeError("db down")), patch.object(
        growlio_client, "push_transaction"
    ) as mock_push:
        with pytest.raises(RuntimeError):
            transaction_service.delete_transaction(db, tx_id, bearer_token="tok")

    mock_push.assert_not_called()


def test_create_transaction_queue_row_survives_crash_right_after_commit(seeded_db):
    """아웃박스 원자성: 커밋 직후(전송 전) 죽어도 거래와 growlio 큐 행이 함께 남아 있어야 재전송된다.
    예전엔 큐 행을 거래 커밋 뒤 별도 커밋으로 남겨, 그 사이에 죽으면 입금이 growlio에 영영 빠졌다."""
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db, growlio_account_id="growlio-acct-1")

    with patch.object(growlio_push_service, "send_staged", side_effect=RuntimeError("process died")):
        with pytest.raises(RuntimeError):
            transaction_service.create_transaction(
                db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("50000"), transaction_date=date(2026, 7, 1),
                savings_product_id=product.id, bearer_token="tok",
            )
    db.rollback()

    tx = db.query(Transaction).one()
    row = db.query(GrowlioPushQueue).one()
    assert (row.transaction_id, row.transaction_type, row.amount, row.sent_at) == (
        tx.id, "DEPOSIT", Decimal("50000"), None
    )


def test_create_transaction_commit_failure_leaves_neither_transaction_nor_queue_row(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db, growlio_account_id="growlio-acct-1")

    with patch.object(db, "commit", side_effect=RuntimeError("db down")), patch.object(
        growlio_client, "push_transaction"
    ) as mock_push:
        with pytest.raises(RuntimeError):
            transaction_service.create_transaction(
                db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("50000"), transaction_date=date(2026, 7, 1),
                savings_product_id=product.id, bearer_token="tok",
            )
    db.rollback()

    mock_push.assert_not_called()
    assert db.query(Transaction).count() == 0
    assert db.query(GrowlioPushQueue).count() == 0


def test_update_transaction_stages_withdrawal_and_deposit_in_same_commit(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db, growlio_account_id="growlio-acct-1")
    tx = transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("50000"), transaction_date=date(2026, 7, 1),
        savings_product_id=product.id,
    )

    with patch.object(growlio_push_service, "send_staged", side_effect=RuntimeError("process died")):
        with pytest.raises(RuntimeError):
            transaction_service.update_transaction(db, tx.id, bearer_token="tok", amount=Decimal("70000"))
    db.rollback()

    rows = db.query(GrowlioPushQueue).order_by(GrowlioPushQueue.id).all()
    assert [(r.transaction_type, r.amount) for r in rows] == [
        ("DEPOSIT", Decimal("50000")),
        ("WITHDRAWAL", Decimal("50000")),
        ("DEPOSIT", Decimal("70000")),
    ]
    assert db.get(Transaction, tx.id).amount == Decimal("70000")


def test_delete_transaction_queue_row_survives_crash_right_after_commit(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db, growlio_account_id="growlio-acct-1")
    tx = transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("50000"), transaction_date=date(2026, 7, 1),
        savings_product_id=product.id,
    )
    tx_id = tx.id

    with patch.object(growlio_push_service, "send_staged", side_effect=RuntimeError("process died")):
        with pytest.raises(RuntimeError):
            transaction_service.delete_transaction(db, tx_id, bearer_token="tok")
    db.rollback()

    assert db.get(Transaction, tx_id) is None
    withdrawal = db.query(GrowlioPushQueue).filter(GrowlioPushQueue.transaction_type == "WITHDRAWAL").one()
    assert (withdrawal.transaction_id, withdrawal.amount, withdrawal.sent_at) == (tx_id, Decimal("50000"), None)


def test_bulk_delete_commit_failure_leaves_no_withdrawal_rows(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db, growlio_account_id="growlio-acct-1")
    ids = [
        transaction_service.create_transaction(
            db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("10000"), transaction_date=date(2026, 7, day),
            savings_product_id=product.id,
        ).id
        for day in (1, 2)
    ]

    with patch.object(db, "commit", side_effect=RuntimeError("db down")):
        with pytest.raises(RuntimeError):
            transaction_service.bulk_delete_transactions(db, ids, bearer_token="tok")

    assert db.query(Transaction).count() == 2
    assert db.query(GrowlioPushQueue).filter(GrowlioPushQueue.transaction_type == "WITHDRAWAL").count() == 0


def test_period_snapshot_bundles_totals_owner_and_category(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("12000"), transaction_date=date(2026, 7, 3), description="점심")

    snapshot = transaction_report_service.period_snapshot(db, date(2026, 7, 1), date(2026, 7, 31))

    assert snapshot["totals"]["expense"] == Decimal("12000")
    assert [row["name"] for row in snapshot["breakdown"]] == ["식비"]
    assert {o["display_name"] for o in snapshot["owner_totals"]} >= {"공통"}


# --- 지운 거래 되돌리기(DeletedTransaction 스냅샷) ---

_NOW = datetime(2026, 8, 10, 12, 0)


def test_delete_keeps_snapshot_and_restore_recreates_same_id(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("12345.50"),
        transaction_date=date(2026, 8, 3), description="점심", owner_user_id=user.id,
    )
    tx_id, created_at = tx.id, tx.created_at

    assert transaction_service.delete_transaction(db, tx_id, caller_id=user.id)
    assert db.get(Transaction, tx_id) is None
    rows = transaction_trash_service.list_deleted(db, now=_NOW)
    assert [r.id for r in rows] == [tx_id]
    out = transaction_trash_service.deleted_out(rows[0])
    assert out["category_name"] == "식비" and out["amount"] == "12345.50" and out["deleted_by_name"] == user.display_name

    restored, warnings = transaction_trash_service.restore_deleted(db, tx_id, caller_id=user.id)
    assert warnings == []
    assert restored.id == tx_id
    assert (restored.amount, restored.description, restored.owner_user_id) == (Decimal("12345.50"), "점심", user.id)
    assert restored.created_at == created_at
    assert db.get(DeletedTransaction, tx_id) is None
    # 이미 되돌렸으면 None(404)
    assert transaction_trash_service.restore_deleted(db, tx_id) is None


def test_restore_refuses_snapshot_past_retention(seeded_db):
    """정리 잡이 실패해 남은 30일 지난 스냅샷은 목록에 없다 — API로 id를 찍어도 되살리지 않는다(404)."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"),
        transaction_date=date(2026, 8, 3),
    )
    transaction_service.delete_transaction(db, tx.id, caller_id=user.id)
    db.get(DeletedTransaction, tx.id).deleted_at = _NOW - timedelta(days=31)
    db.commit()

    assert transaction_trash_service.restore_deleted(db, tx.id, now=_NOW) is None
    assert db.get(Transaction, tx.id) is None

    db.get(DeletedTransaction, tx.id).deleted_at = _NOW - timedelta(days=29)
    db.commit()
    restored, _ = transaction_trash_service.restore_deleted(db, tx.id, now=_NOW)
    assert restored.id == tx.id


def test_search_treats_like_wildcards_literally(seeded_db):
    """검색어의 `%`·`_`는 글자 그대로 — "50%"가 "50"으로 시작하는 모든 메모와 맞으면 안 된다. 합계도 같은 집합."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    for memo in ("50% 할인", "500원 커피", "a_b", "axb"):
        transaction_service.create_transaction(
            db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("100"),
            transaction_date=date(2026, 8, 3), description=memo,
        )
    period = (date(2026, 8, 1), date(2026, 8, 31))

    assert [t.description for t in transaction_service.list_transactions(db, *period, q="50%")] == ["50% 할인"]
    assert [t.description for t in transaction_service.list_transactions(db, *period, q="a_b")] == ["a_b"]
    assert transaction_report_service.period_totals(db, *period, q="50%")["expense"] == Decimal("100")


def test_snapshot_covers_every_transaction_column(seeded_db):
    """스냅샷은 손 목록이 아니라 테이블 칸 전체 — 새 칸을 더해도 되돌릴 때 기본값으로 바뀌지 않는다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"),
        transaction_date=date(2026, 8, 3), payment_method="cash",
    )
    expected = {c.key for c in Transaction.__table__.columns} - {"id", "updated_at"} | {"category_name"}
    assert set(transaction_trash_service.snapshot_of(tx)) == expected

    transaction_service.delete_transaction(db, tx.id, caller_id=user.id)
    restored, _ = transaction_trash_service.restore_deleted(db, tx.id, caller_id=user.id)
    assert (restored.payment_method, restored.source, restored.user_id) == ("cash", "manual", user.id)


def test_restore_without_created_at_in_snapshot_uses_default(seeded_db):
    """created_at이 빈 옛 스냅샷도 NOT NULL 칸을 None으로 넣지 않고 기본값으로 되살린다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"), transaction_date=date(2026, 8, 3),
    )
    transaction_service.delete_transaction(db, tx.id, caller_id=user.id)
    row = db.get(DeletedTransaction, tx.id)
    row.snapshot = {k: v for k, v in row.snapshot.items() if k not in ("created_at", "source")}
    db.commit()

    restored, _ = transaction_trash_service.restore_deleted(db, tx.id, caller_id=user.id)
    assert restored.created_at is not None and restored.source == "manual"


def test_restore_savings_transaction_reapplies_balance_and_growlio_deposit(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category, product = _add_savings_category_and_product(db, growlio_account_id="g-1")
    tx = transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("50000"),
        transaction_date=date(2026, 8, 1), savings_product_id=product.id,
    )
    transaction_service.delete_transaction(db, tx.id)
    db.refresh(product)
    assert product.current_balance == Decimal("100000")

    transaction_trash_service.restore_deleted(db, tx.id)

    db.refresh(product)
    assert product.current_balance == Decimal("150000")
    kinds = [row.transaction_type for row in db.query(GrowlioPushQueue).filter_by(transaction_id=tx.id).order_by(GrowlioPushQueue.id)]
    assert kinds == ["DEPOSIT", "WITHDRAWAL", "DEPOSIT"]


def test_restore_clears_inactive_account_with_warning_and_rejects_missing_category(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    account = Account(name="생활비 통장", account_type="bank", initial_balance=Decimal("0"))
    db.add(account)
    db.commit()
    tx = transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"),
        transaction_date=date(2026, 8, 1), account_id=account.id,
    )
    transaction_service.delete_transaction(db, tx.id)
    account.is_active = False
    db.commit()

    restored, warnings = transaction_trash_service.restore_deleted(db, tx.id)
    assert restored.account_id is None
    assert len(warnings) == 1 and "계좌" in warnings[0]

    # 스냅샷의 카테고리 구분이 어긋나면(카테고리가 없어진 경우와 같은 취급) 409
    transaction_service.delete_transaction(db, tx.id)
    snap = db.get(DeletedTransaction, tx.id)
    snap.snapshot = {**snap.snapshot, "category_id": 999999}
    db.commit()
    with pytest.raises(transaction_trash_service.TransactionNotRestorableError):
        transaction_trash_service.restore_deleted(db, tx.id)


def test_bulk_delete_snapshots_every_row_and_redelete_overwrites(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    a = transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"), transaction_date=date(2026, 8, 1))
    b = transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("2000"), transaction_date=date(2026, 8, 2))

    deleted, failed = transaction_service.bulk_delete_transactions(db, [a.id, b.id], caller_id=user.id)
    assert (deleted, failed) == (2, [])
    assert {r.id for r in transaction_trash_service.list_deleted(db, now=_NOW)} == {a.id, b.id}

    restored, _ = transaction_trash_service.restore_deleted(db, a.id)
    restored.amount = Decimal("1500")
    db.commit()
    transaction_service.delete_transaction(db, a.id)
    assert db.get(DeletedTransaction, a.id).snapshot["amount"] == "1500.00"


def test_purge_deleted_drops_snapshots_older_than_retention(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    old = transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"), transaction_date=date(2026, 7, 1))
    recent = transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"), transaction_date=date(2026, 8, 1))
    transaction_service.delete_transaction(db, old.id)
    transaction_service.delete_transaction(db, recent.id)
    db.get(DeletedTransaction, old.id).deleted_at = _NOW - timedelta(days=31)
    db.get(DeletedTransaction, recent.id).deleted_at = _NOW - timedelta(days=29)
    db.commit()

    assert [r.id for r in transaction_trash_service.list_deleted(db, now=_NOW)] == [recent.id]
    assert transaction_trash_service.purge_deleted(db, now=_NOW) == 1
    assert transaction_trash_service.purge_deleted(db, now=_NOW) == 0
    assert db.get(DeletedTransaction, recent.id) is not None


def test_source_marks_manual_import_recurring_and_survives_restore(seeded_db):
    """거래 출처(source) — 손 입력은 manual, CSV 가져오기는 import, 반복거래 자동 생성은 recurring. 지웠다 되돌려도 유지."""
    from app.services import recurring_service, transaction_import_service

    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    manual = transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("12000"), transaction_date=date(2026, 7, 5)
    )
    transaction_import_service.import_csv(db, "날짜,구분,카테고리,금액,메모\n2026-07-06,지출,식비,5000,커피\n", user.id)
    imported = db.query(Transaction).filter(Transaction.description == "커피").one()
    recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"), frequency="monthly",
        start_date=date(2026, 7, 1), created_by=user.id,
    )
    (auto,) = recurring_service.generate_due_transactions(db, today=date(2026, 7, 1))

    assert (manual.source, imported.source, auto.source) == ("manual", "import", "recurring")

    imported_id = imported.id
    transaction_service.delete_transaction(db, imported_id)
    restored, _ = transaction_trash_service.restore_deleted(db, imported_id)
    assert restored.source == "import"


def test_restore_drops_savings_link_when_category_is_no_longer_savings(seeded_db):
    """지운 뒤 카테고리의 저축 표시를 끄면, 되돌릴 때 저축상품 연결만 비운다 — 생성 때와 같은 규칙(저축 카테고리 지출에만
    상품 연결)이고 상품 잔액에도 다시 더하지 않는다."""
    db, user = seeded_db["db"], seeded_db["user"]
    category = Category(name="저축/투자", type="fixed", color="#10b981", is_savings=True, sort_order=0)
    product = SavingsProduct(name="적금", current_balance=Decimal("0"), monthly_saving_amount=Decimal("0"))
    db.add_all([category, product])
    db.commit()
    tx = transaction_service.create_transaction(
        db, user_id=user.id, category_id=category.id, type_="expense", amount=Decimal("50000"),
        transaction_date=date(2026, 8, 1), savings_product_id=product.id,
    )
    transaction_service.delete_transaction(db, tx.id)
    assert product.current_balance == Decimal("0")
    category.is_savings = False
    db.commit()

    restored, warnings = transaction_trash_service.restore_deleted(db, tx.id)

    assert restored.savings_product_id is None
    assert any("저축상품 연결" in w for w in warnings)
    db.refresh(product)
    assert product.current_balance == Decimal("0")


def test_bulk_delete_can_skip_snapshots(seeded_db):
    """CSV 가져오기 되돌리기는 스냅샷을 남기지 않는다 — 수백 건이 지운 거래 목록을 덮지 않게."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    a = transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"), transaction_date=date(2026, 8, 1))
    assert transaction_service.bulk_delete_transactions(db, [a.id], keep_snapshots=False) == (1, [])
    assert transaction_trash_service.list_deleted(db, now=_NOW) == []
