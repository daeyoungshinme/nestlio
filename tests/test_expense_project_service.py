from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import event
from sqlalchemy.dialects import postgresql

from app.models.category import Category
from app.models.transaction import Transaction
from app.schemas.expense_project import ExpenseProjectItemIn
from app.services import expense_project_service as service
from app.services import transaction_report_service, transaction_service, transaction_trash_service
from app.services.transaction_validation import InvalidProjectItemError
from tests.factories import make_transaction, make_user

NOW = datetime(2026, 8, 20, 12, 0)


def _wedding(db, *names):
    names = names or ("예식장", "신혼여행")
    return service.create_project(
        db, "결혼 준비", [ExpenseProjectItemIn(name=name, budget_amount=Decimal("1000000")) for name in names]
    )


def _payload(project, **renames):
    return [
        ExpenseProjectItemIn(id=i["id"], name=renames.get(i["name"], i["name"]), budget_amount=i["budget_amount"])
        for i in project["items"]
    ]


def _savings_category(db):
    category = Category(name="저축", type="fixed", color="#000000", is_savings=True)
    db.add(category)
    db.commit()
    return category


def test_detail_sums_by_item_and_owner_across_months(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    spouse = make_user(db)
    project = _wedding(db)
    hall, trip = (i["id"] for i in project["items"])
    make_transaction(db, user, seeded_db["events"], "300000", date(2026, 3, 1), expense_project_item_id=hall)
    make_transaction(
        db, user, seeded_db["events"], "500000", date(2026, 8, 1), expense_project_item_id=hall, owner_user_id=spouse.id
    )
    make_transaction(
        db, user, seeded_db["food"], "20000", date(2026, 7, 1), expense_project_item_id=trip, owner_user_id=user.id
    )
    make_transaction(db, user, seeded_db["food"], "9999")  # 묶지 않은 지출

    out = service.detail(db, project["id"])

    assert (out["total_budget"], out["total_spent"], out["transaction_count"]) == (Decimal("2000000"), Decimal("820000"), 3)
    assert [(i["name"], i["spent"], i["transaction_count"]) for i in out["items"]] == [
        ("예식장", Decimal("800000"), 2),
        ("신혼여행", Decimal("20000"), 1),
    ]
    assert [(o["display_name"], o["amount"]) for o in out["owners"]] == [
        ("Spouse 1", Decimal("20000")),
        ("Spouse 2", Decimal("500000")),
        ("공통", Decimal("300000")),
    ]
    assert [t.transaction_date.month for t in out["transactions"]] == [8, 7, 3]


def test_list_puts_active_first_with_constant_queries(seeded_db, count_selects):
    db = seeded_db["db"]
    old, new = _wedding(db), _wedding(db)
    service.set_active(db, new["id"], False)
    assert [p["id"] for p in service.list_projects(db)] == [old["id"], new["id"]]
    db.expire_all()
    with count_selects() as few:
        service.list_projects(db)
    for _ in range(3):
        _wedding(db)
    db.expire_all()
    with count_selects() as many:
        service.list_projects(db)
    assert few[0] == many[0]


def test_linking_does_not_change_monthly_totals(seeded_db):
    db = seeded_db["db"]
    tx = make_transaction(db, seeded_db["user"], seeded_db["events"], "300000")
    period = (date(2026, 8, 1), date(2026, 8, 31))
    before = transaction_report_service.period_totals(db, *period)
    service.assign_transactions(db, [tx.id], _wedding(db)["items"][0]["id"])
    assert transaction_report_service.period_totals(db, *period) == before


def test_only_non_savings_expenses_can_be_linked(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    item_id = _wedding(db)["items"][0]["id"]
    with pytest.raises(InvalidProjectItemError):
        make_transaction(db, user, _savings_category(db), expense_project_item_id=item_id)
    with pytest.raises(InvalidProjectItemError):
        make_transaction(db, user, seeded_db["salary"], type_="income", expense_project_item_id=item_id)
    with pytest.raises(InvalidProjectItemError):
        make_transaction(db, user, seeded_db["food"], expense_project_item_id=9999)


def test_assign_is_all_or_nothing_and_moves_and_releases(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    hall, trip = (i["id"] for i in _wedding(db)["items"])
    expense = make_transaction(db, user, seeded_db["food"])
    income = make_transaction(db, user, seeded_db["salary"], type_="income")

    with pytest.raises(InvalidProjectItemError):
        service.assign_transactions(db, [expense.id, income.id], hall)
    with pytest.raises(service.AssignTransactionNotFoundError):
        service.assign_transactions(db, [expense.id, 9999], hall)
    db.rollback()
    assert db.get(Transaction, expense.id).expense_project_item_id is None

    for target in (hall, trip, None):
        assert service.assign_transactions(db, [expense.id, expense.id], target) == 1
        assert db.get(Transaction, expense.id).expense_project_item_id == target


def test_archived_project_rejects_new_links_but_keeps_existing_ones_editable(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    project = _wedding(db)
    hall, trip = (i["id"] for i in project["items"])
    linked = make_transaction(db, user, seeded_db["food"], expense_project_item_id=hall)
    other = make_transaction(db, user, seeded_db["food"])
    service.set_active(db, project["id"], False)

    updated = transaction_service.update_transaction(db, linked.id, description="잔금", expense_project_item_id=hall)
    assert (updated.description, updated.expense_project_item_id) == ("잔금", hall)
    for tx_id, item_id in ((other.id, hall), (linked.id, trip)):
        with pytest.raises(InvalidProjectItemError):
            service.assign_transactions(db, [tx_id], item_id)
    assert service.assign_transactions(db, [linked.id], None) == 1


def test_update_without_field_keeps_link_unless_no_longer_allowed(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    hall = _wedding(db)["items"][0]["id"]
    tx = make_transaction(db, user, seeded_db["food"], expense_project_item_id=hall)
    assert transaction_service.update_transaction(db, tx.id, amount=Decimal("5")).expense_project_item_id == hall
    income = {"type": "income", "category_id": seeded_db["salary"].id}
    with pytest.raises(InvalidProjectItemError):
        transaction_service.update_transaction(db, tx.id, **income, expense_project_item_id=hall)
    assert transaction_service.update_transaction(db, tx.id, **income).expense_project_item_id is None


def test_update_project_swaps_names_adds_and_removes_items(seeded_db):
    db = seeded_db["db"]
    project = _wedding(db, "예식장", "신혼여행", "예물")
    items = _payload(project, 예식장="신혼여행", 신혼여행="예식장")[:2]
    out = service.update_project(db, project["id"], "결혼", [*items, ExpenseProjectItemIn(name="예물")])
    assert (out["name"], [i["name"] for i in out["items"]]) == ("결혼", ["신혼여행", "예식장", "예물"])
    assert [i["id"] for i in out["items"][:2]] == [i["id"] for i in project["items"][:2]]
    assert out["total_budget"] == Decimal("2000000")


def test_item_ids_must_belong_to_the_project(seeded_db):
    db = seeded_db["db"]
    project, other = _wedding(db), _wedding(db)
    with pytest.raises(service.InvalidExpenseProjectItemsError):
        service.update_project(db, project["id"], "결혼", _payload(other))
    with pytest.raises(service.InvalidExpenseProjectItemsError):
        service.create_project(db, "새 묶음", _payload(other))


def test_items_in_use_cannot_be_removed(seeded_db):
    db = seeded_db["db"]
    project = _wedding(db)
    tx = make_transaction(db, seeded_db["user"], seeded_db["food"], expense_project_item_id=project["items"][0]["id"])
    with pytest.raises(service.ExpenseProjectInUseError, match="예식장"):
        service.update_project(db, project["id"], "결혼", _payload(project)[1:])
    with pytest.raises(service.ExpenseProjectInUseError):
        service.delete_project(db, project["id"])
    db.rollback()
    service.assign_transactions(db, [tx.id], None)
    assert service.delete_project(db, project["id"]) is True
    assert service.list_projects(db) == []


def test_refund_only_item_reports_zero_count_but_has_transactions(seeded_db):
    """연결 없는 환불만 묶인 항목은 건수가 0이어도 거래가 있다 — 화면이 삭제 버튼을 켰다가 409를 받지 않게."""
    db = seeded_db["db"]
    project = _wedding(db)
    item_id = project["items"][0]["id"]
    make_transaction(db, seeded_db["user"], seeded_db["food"], "-5000", expense_project_item_id=item_id)

    listed = service.list_projects(db)[0]

    assert (listed["items"][0]["transaction_count"], listed["items"][0]["has_transactions"]) == (0, True)
    assert (listed["items"][1]["transaction_count"], listed["items"][1]["has_transactions"]) == (0, False)
    assert (listed["transaction_count"], listed["has_transactions"]) == (0, True)
    with pytest.raises(service.ExpenseProjectInUseError):
        service.delete_project(db, project["id"])


def test_transaction_that_became_savings_is_hidden_and_does_not_block_delete(seeded_db):
    db = seeded_db["db"]
    project = _wedding(db)
    tx = make_transaction(db, seeded_db["user"], seeded_db["food"], expense_project_item_id=project["items"][0]["id"])
    seeded_db["food"].is_savings = True
    db.commit()
    assert service.detail(db, project["id"])["transactions"] == []
    assert service.delete_project(db, project["id"]) is True
    assert db.get(Transaction, tx.id).expense_project_item_id is None


def test_missing_project(seeded_db):
    db = seeded_db["db"]
    assert service.detail(db, 999) is None
    assert service.update_project(db, 999, "x", [ExpenseProjectItemIn(name="y")]) is None
    assert service.set_active(db, 999, False) is None
    assert service.delete_project(db, 999) is False


@pytest.mark.parametrize("change", ["none", "archived", "deleted", "savings"])
def test_restoring_deleted_transaction_keeps_or_clears_link(seeded_db, change):
    db = seeded_db["db"]
    project = _wedding(db)
    item_id = project["items"][0]["id"]
    tx_id = make_transaction(db, seeded_db["user"], seeded_db["food"], expense_project_item_id=item_id).id
    transaction_service.delete_transaction(db, tx_id)
    db.get(transaction_trash_service.DeletedTransaction, tx_id).deleted_at = NOW
    if change == "archived":
        service.set_active(db, project["id"], False)
    elif change == "deleted":
        service.delete_project(db, project["id"])
    elif change == "savings":
        seeded_db["food"].is_savings = True
    db.commit()

    tx, warnings = transaction_trash_service.restore_deleted(db, tx_id, now=NOW + timedelta(days=1))

    if change == "none":
        assert (tx.expense_project_item_id, warnings) == (item_id, [])
    else:
        assert tx.expense_project_item_id is None
        assert len(warnings) == 1 and "지출 묶음" in warnings[0]


def test_bulk_paths_lock_transactions_in_id_order(seeded_db):
    """일괄 묶기와 일괄 삭제가 서로 다른 순서로 잠그면 Postgres에서 교착된다(SQLite는 FOR UPDATE를 무시해 문장만 본다)."""
    db = seeded_db["db"]
    ids = [make_transaction(db, seeded_db["user"], seeded_db["food"]).id for _ in range(2)]
    locks = []

    def record(conn, clause, multiparams, params, execution_options):
        if getattr(clause, "_for_update_arg", None) is not None:
            locks.append(str(clause.compile(dialect=postgresql.dialect())))

    event.listen(db.get_bind(), "before_execute", record)
    try:
        service.assign_transactions(db, ids[::-1], None)
        transaction_service.bulk_delete_transactions(db, ids[::-1])
    finally:
        event.remove(db.get_bind(), "before_execute", record)

    assert len(locks) == 2
    assert all("ORDER BY household.transactions.id FOR UPDATE" in " ".join(sql.split()) for sql in locks)


def test_detail_sums_foreign_amounts_by_currency_in_list_order(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    project = _wedding(db, "신혼여행")
    trip = project["items"][0]["id"]
    for currency, amount in (("USD", "120"), ("JPY", "30000"), ("JPY", "12000"), (None, None)):
        make_transaction(
            db, user, food, "10000", expense_project_item_id=trip,
            foreign_currency=currency, foreign_amount=Decimal(amount) if amount else None,
        )

    out = service.detail(db, project["id"])

    assert out["foreign_totals"] == [
        {"currency": "USD", "amount": Decimal("120")},
        {"currency": "JPY", "amount": Decimal("42000")},
    ]
