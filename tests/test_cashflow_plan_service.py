from datetime import date
from decimal import Decimal

import pytest

from app.errors import InvalidInputError
from app.models.category import Category
from app.services import annual_plan_service, cashflow_plan_service, recurring_service, user_service
from app.utils.dates import year_month_str
from tests.factories import make_transaction, make_user


def _income_category(db):
    cat = Category(name="근로소득", kind="income", type="fixed", color="#22c55e", sort_order=0)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


def test_upsert_item_creates_then_updates(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    ym = "2026-07"

    created = cashflow_plan_service.upsert_item(
        db, None, "income", user.id, "근로/사업소득", Decimal("5000000"), 0, ym, user.id
    )
    assert created.id is not None
    assert created.year == 2026
    assert (created.start_month, created.end_month) == (ym, ym)

    updated = cashflow_plan_service.upsert_item(
        db, created.id, "income", user.id, "근로/사업소득", Decimal("5500000"), 0, ym, user.id
    )
    assert updated.id == created.id

    [item] = cashflow_plan_service.list_items(db, ym)
    assert item.id == created.id
    assert item.amount == Decimal("5500000")
    assert item.year_month == ym
    assert item.spans_multiple_months is False


def test_upsert_item_returns_none_for_other_year_item(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    item = cashflow_plan_service.upsert_item(db, None, "fixed", None, "월세", Decimal("1"), 0, "2026-07", user.id)

    assert cashflow_plan_service.upsert_item(db, item.id, "fixed", None, "월세", Decimal("1"), 0, "2027-01", user.id) is None
    assert cashflow_plan_service.upsert_item(db, 9999, "fixed", None, "월세", Decimal("1"), 0, "2026-07", user.id) is None


def test_list_items_filters_by_year_month(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    cashflow_plan_service.upsert_item(db, None, "fixed", None, "보장성보험", Decimal("60000"), 0, "2026-07", user.id)
    cashflow_plan_service.upsert_item(db, None, "fixed", None, "보장성보험", Decimal("60000"), 0, "2026-08", user.id)

    assert len(cashflow_plan_service.list_items(db, "2026-07")) == 1
    assert len(cashflow_plan_service.list_items(db, "2026-08")) == 1


def test_delete_month_keeps_other_months_then_deletes_item(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    item = cashflow_plan_service.upsert_item(
        db, None, "fixed", None, "보장성보험", Decimal("60000"), 0, "2026-07", user.id
    )
    cashflow_plan_service.upsert_item(db, item.id, "fixed", None, "보장성보험", Decimal("60000"), 0, "2026-08", user.id)

    assert cashflow_plan_service.delete_month(db, item.id, "2026-07") is True
    assert cashflow_plan_service.list_items(db, "2026-07") == []
    [august] = cashflow_plan_service.list_items(db, "2026-08")
    assert august.id == item.id
    db.refresh(item)
    assert (item.start_month, item.end_month) == ("2026-08", "2026-08")

    # 이미 지운 달 / 없는 항목은 False
    assert cashflow_plan_service.delete_month(db, item.id, "2026-07") is False
    assert cashflow_plan_service.delete_month(db, 9999, "2026-08") is False

    assert cashflow_plan_service.delete_month(db, item.id, "2026-08") is True
    assert annual_plan_service.list_items(db, 2026) == []


def test_copy_from_previous_month_skips_existing_section_name(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    cashflow_plan_service.upsert_item(db, None, "fixed", None, "월세", Decimal("800000"), 0, "2026-07", user.id)
    cashflow_plan_service.upsert_item(db, None, "variable", None, "식료품비", Decimal("400000"), 0, "2026-07", user.id)
    # already present in August with a different amount - should NOT be overwritten
    cashflow_plan_service.upsert_item(db, None, "fixed", None, "월세", Decimal("900000"), 0, "2026-08", user.id)

    copied = cashflow_plan_service.copy_from_previous_month(db, "2026-08", user.id)

    august_items = cashflow_plan_service.list_items(db, "2026-08")
    assert copied == 1  # only 식료품비 was missing
    rent = next(i for i in august_items if i.name == "월세")
    groceries = next(i for i in august_items if i.name == "식료품비")
    assert rent.amount == Decimal("900000")  # untouched
    assert groceries.amount == Decimal("400000")


def test_compute_summary_totals_and_available(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    cashflow_plan_service.upsert_item(
        db, None, "income", user.id, "근로/사업소득", Decimal("8000000"), 0, "2026-07", user.id
    )
    cashflow_plan_service.upsert_item(db, None, "fixed", None, "보장성보험", Decimal("600000"), 0, "2026-07", user.id)
    cashflow_plan_service.upsert_item(db, None, "variable", None, "식료품비", Decimal("400000"), 0, "2026-07", user.id)
    cashflow_plan_service.upsert_item(db, None, "irregular", None, "휴가비", Decimal("500000"), 0, "2026-07", user.id)

    summary = cashflow_plan_service.compute_summary(cashflow_plan_service.list_items(db, "2026-07"))

    assert summary["income"]["planned"] == Decimal("8000000")
    assert summary["expense_total"] == Decimal("1500000")
    assert summary["available"] == Decimal("6500000")


def test_compute_summary_empty_items_are_zero():
    summary = cashflow_plan_service.compute_summary([])

    assert summary["income"]["planned"] == Decimal("0")
    assert summary["expense_total"] == Decimal("0")
    assert summary["available"] == Decimal("0")


def test_compute_summary_irregular_without_actuals_key_is_none(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    cashflow_plan_service.upsert_item(db, None, "irregular", None, "휴가비", Decimal("500000"), 0, "2026-07", user.id)

    summary = cashflow_plan_service.compute_summary(cashflow_plan_service.list_items(db, "2026-07"), actuals={})

    assert summary["irregular"]["planned"] == Decimal("500000")
    assert summary["irregular"]["actual"] is None
    assert summary["irregular"]["pct"] is None
    assert summary["irregular"]["status"] is None


def test_compute_summary_irregular_actual_when_present(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    cashflow_plan_service.upsert_item(db, None, "irregular", None, "휴가비", Decimal("500000"), 0, "2026-07", user.id)

    summary = cashflow_plan_service.compute_summary(
        cashflow_plan_service.list_items(db, "2026-07"), actuals={"irregular": Decimal("600000")}
    )

    assert summary["irregular"]["planned"] == Decimal("500000")
    assert summary["irregular"]["actual"] == Decimal("600000")
    assert summary["irregular"]["pct"] == 120.0
    assert summary["irregular"]["status"] == "critical"


def test_suggested_totals_is_trailing_average_by_section(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, user, food, "200000", date(2026, 4, 20), type_="expense")
    make_transaction(db, user, food, "100000", date(2026, 5, 20), type_="expense")
    make_transaction(db, user, food, "300000", date(2026, 6, 20), type_="expense")

    suggested = cashflow_plan_service.suggested_totals(db, "2026-07")

    assert suggested["variable"] == Decimal("200000")  # (200000+100000+300000)/3


def test_compute_summary_includes_suggested_amount(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    cashflow_plan_service.upsert_item(db, None, "income", user.id, "근로/사업소득", Decimal("8000000"), 0, "2026-07", user.id)

    summary = cashflow_plan_service.compute_summary(
        cashflow_plan_service.list_items(db, "2026-07"),
        actuals={"income": Decimal("7000000")},
        suggested={"income": Decimal("7500000")},
    )

    assert summary["income"]["suggested_amount"] == Decimal("7500000")


def test_actuals_for_month_matches_category_type(seeded_db):
    db, user, food, rent, events = (
        seeded_db["db"],
        seeded_db["user"],
        seeded_db["food"],
        seeded_db["rent"],
        seeded_db["events"],
    )
    income_cat = _income_category(db)
    ym = year_month_str(date(2026, 7, 15))
    make_transaction(db, user, income_cat, "5000000", date(2026, 7, 5), type_="income")
    make_transaction(db, user, food, "300000", date(2026, 7, 10), type_="expense")
    make_transaction(db, user, rent, "800000", date(2026, 7, 1), type_="expense")
    make_transaction(db, user, events, "150000", date(2026, 7, 12), type_="expense")

    actuals = cashflow_plan_service.actuals_for_month(db, ym)

    assert actuals["income"] == Decimal("5000000")
    assert actuals["variable"] == Decimal("300000")
    assert actuals["fixed"] == Decimal("800000")
    assert actuals["irregular"] == Decimal("150000")


def test_section_summary_status_fixed_over_budget_is_critical(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    ym = "2026-07"
    cashflow_plan_service.upsert_item(db, None, "fixed", None, "주거비", Decimal("500000"), 0, ym, user.id)
    make_transaction(db, user, rent, "500000", date(2026, 7, 1), type_="expense")

    summary = cashflow_plan_service.compute_summary(
        cashflow_plan_service.list_items(db, ym), {"fixed": Decimal("500000")}
    )

    assert summary["fixed"]["pct"] == 100.0
    assert summary["fixed"]["status"] == "critical"


def test_split_item_rounds_fractional_total_so_installments_sum_to_it(seeded_db):
    """총액에 원 미만이 있으면(KrwAmount는 소수 둘째 자리까지 받는다) 저장 총액과 회차 합이 어긋나지 않게 먼저 반올림한다."""
    db, user = seeded_db["db"], seeded_db["user"]

    item = cashflow_plan_service.split_item_into_months(
        db, "irregular", None, "가전", Decimal("1000.60"), "2026-07", 3, 0, user.id
    )

    targets = [mt.target_amount for mt in item.monthly_targets]
    assert item.installment_total_amount == sum(targets, Decimal("0")) == Decimal("1001")
    assert targets == [Decimal("334"), Decimal("334"), Decimal("333")]


def test_split_item_into_months_distributes_remainder_and_dates(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]

    item = cashflow_plan_service.split_item_into_months(
        db, "irregular", None, "자동차보험료", Decimal("1000000"), "2026-07", 6, 0, user.id
    )

    assert (item.start_month, item.end_month) == ("2026-07", "2026-12")
    assert item.installment_total == 6
    assert item.installment_total_amount == Decimal("1000000")
    targets = [mt.target_amount for mt in item.monthly_targets]
    assert sum(targets, Decimal("0")) == Decimal("1000000")
    # 1,000,000 / 6 = 166,666.66.., remainder distributed 1원씩 to the first months
    assert targets[0] == Decimal("166667")
    assert targets[-1] == Decimal("166666")

    months = [cashflow_plan_service.list_items(db, f"2026-{m:02d}")[0] for m in range(7, 13)]
    assert [m.installment_no for m in months] == list(range(1, 7))
    assert all(m.installment_total == 6 for m in months)


def test_installment_numbers_stay_fixed_when_months_are_removed_or_added_before(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    item = cashflow_plan_service.split_item_into_months(
        db, "irregular", None, "노트북", Decimal("500000"), "2026-03", 5, 0, user.id
    )

    def no_for(ym):
        return next(i for i in cashflow_plan_service.list_items(db, ym) if i.id == item.id).installment_no

    # 1회차 달을 지우면 start_month는 4월로 옮겨가지만 4월은 여전히 2회차여야 한다.
    assert cashflow_plan_service.delete_month(db, item.id, "2026-03")
    assert no_for("2026-04") == 2
    assert no_for("2026-07") == 5

    # 앞 달(2월)에 금액을 넣어 기간이 앞으로 늘어나도 기존 회차는 그대로다.
    cashflow_plan_service.upsert_item(
        db, item.id, "irregular", None, "노트북", Decimal("1000"), 0, "2026-02", user.id
    )
    assert no_for("2026-04") == 2


def test_split_item_into_months_rejects_crossing_year(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    with pytest.raises(InvalidInputError):
        cashflow_plan_service.split_item_into_months(
            db, "irregular", None, "보험", Decimal("1200000"), "2026-07", 12, 0, user.id
        )


def test_split_item_into_months_remainder_matches_frontend(seeded_db):
    """frontend/src/utils/__tests__/monthRange.test.ts의 "distributes the remainder 1 won at a
    time" 테스트와 정확히 같은 입력(100,000원 / 3개월)을 쓴다 — 두 구현 모두 1원 단위로 나머지를
    앞쪽 달부터 배분하므로 결과가 같아야 한다. 반올림 단위가 둘 중 한쪽만 바뀌면 이 테스트와
    monthRange.test.ts를 나란히 비교해 알아챌 수 있어야 한다."""
    db, user = seeded_db["db"], seeded_db["user"]

    item = cashflow_plan_service.split_item_into_months(
        db, "irregular", None, "테스트", Decimal("100000"), "2026-09", 3, 0, user.id
    )

    assert [mt.target_amount for mt in item.monthly_targets] == [
        Decimal("33334"), Decimal("33333"), Decimal("33333")
    ]


def test_split_item_then_editing_one_month_does_not_affect_others(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    item = cashflow_plan_service.split_item_into_months(
        db, "irregular", None, "재산세", Decimal("60000"), "2026-07", 6, 0, user.id
    )

    cashflow_plan_service.upsert_item(db, item.id, "irregular", None, "재산세", Decimal("999999"), 0, "2026-09", user.id)

    amounts = {m: cashflow_plan_service.list_items(db, m)[0].amount for m in ("2026-07", "2026-08", "2026-09", "2026-10")}
    assert amounts == {
        "2026-07": Decimal("10000.00"),
        "2026-08": Decimal("10000.00"),
        "2026-09": Decimal("999999"),
        "2026-10": Decimal("10000.00"),
    }


def test_category_tagged_item_is_included_in_list_and_section_summary(seeded_db):
    """A category-tagged plan item (what used to be a budget_service-only row) must show up in the
    same list as free-text items and count toward the section's planned total."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    ym = "2026-07"
    cashflow_plan_service.upsert_item(
        db, None, food.type, None, food.name, Decimal("300000"), 0, ym, user.id, category_id=food.id
    )

    items = cashflow_plan_service.list_items(db, ym)
    assert len(items) == 1
    assert items[0].category_id == food.id

    summary = cashflow_plan_service.compute_summary(items)
    assert summary["variable"]["planned"] == Decimal("300000")


def test_copy_from_previous_month_dedups_category_tagged_items_by_category_not_name(seeded_db):
    """Two category-tagged items with different names but the same category should only copy once,
    unlike free-text items which dedup by name."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    cashflow_plan_service.upsert_item(
        db, None, food.type, None, "외식", Decimal("70000"), 0, "2026-07", user.id, category_id=food.id
    )
    # already present in August under a different name but same category - should NOT be duplicated
    cashflow_plan_service.upsert_item(
        db, None, food.type, None, "식비", Decimal("90000"), 0, "2026-08", user.id, category_id=food.id
    )

    copied = cashflow_plan_service.copy_from_previous_month(db, "2026-08", user.id)

    august_items = cashflow_plan_service.list_items(db, "2026-08")
    assert copied == 0
    assert len(august_items) == 1
    assert august_items[0].amount == Decimal("90000")  # untouched


def test_section_summary_status_income_direction_is_inverted():
    from types import SimpleNamespace

    item = SimpleNamespace(section="income", amount=Decimal("1000000"))

    # over-achieving income should never be flagged
    over = cashflow_plan_service.compute_summary([item], actuals={"income": Decimal("1500000")})
    assert over["income"]["status"] == "ok"

    # achieved only 5% of planned income -> shortfall (100-5=95) crosses warn threshold (90) but not critical (100)
    shortfall = cashflow_plan_service.compute_summary([item], actuals={"income": Decimal("50000")})
    assert shortfall["income"]["pct"] == 5.0
    assert shortfall["income"]["status"] == "warn"

    # zero income actual -> shortfall (100-0=100) crosses critical threshold (100)
    zero = cashflow_plan_service.compute_summary([item], actuals={"income": Decimal("0")})
    assert zero["income"]["status"] == "critical"


def test_link_recurring_sets_fk(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    item = cashflow_plan_service.upsert_item(
        db, None, "fixed", None, "월세", Decimal("800000"), 0, "2026-07", user.id, category_id=rent.id
    )
    recurring = recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"),
        frequency="monthly", start_date=date(2026, 7, 5), created_by=user.id,
    )

    linked = cashflow_plan_service.link_recurring(db, item.id, recurring.id)

    assert linked.recurring_expense_id == recurring.id
    assert linked.recurring_active is True


def test_link_recurring_rejects_already_linked_item(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    item = cashflow_plan_service.upsert_item(
        db, None, "fixed", None, "월세", Decimal("800000"), 0, "2026-07", user.id, category_id=rent.id
    )
    recurring = recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"),
        frequency="monthly", start_date=date(2026, 7, 5), created_by=user.id,
    )
    cashflow_plan_service.link_recurring(db, item.id, recurring.id)
    other_recurring = recurring_service.create_recurring(
        db, name="월세2", category_id=rent.id, amount=Decimal("800000"),
        frequency="monthly", start_date=date(2026, 7, 5), created_by=user.id,
    )

    with pytest.raises(cashflow_plan_service.AlreadyLinkedError):
        cashflow_plan_service.link_recurring(db, item.id, other_recurring.id)


def test_link_recurring_rejects_missing_recurring_expense(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    item = cashflow_plan_service.upsert_item(
        db, None, "fixed", None, "월세", Decimal("800000"), 0, "2026-07", user.id
    )

    with pytest.raises(cashflow_plan_service.RecurringExpenseNotFoundError):
        cashflow_plan_service.link_recurring(db, item.id, 999999)


def test_link_recurring_returns_none_for_missing_item(seeded_db):
    db = seeded_db["db"]

    assert cashflow_plan_service.link_recurring(db, 999999, 1) is None


def test_linked_item_reads_through_recurring_amount_and_category(seeded_db):
    """Once linked, the plan item's amount/category must always reflect the recurring expense's current
    values, not the value copied in at link time - editing the recurring afterwards should show up
    immediately without touching the plan item again."""
    db, user, rent, food = seeded_db["db"], seeded_db["user"], seeded_db["rent"], seeded_db["food"]
    item = cashflow_plan_service.upsert_item(
        db, None, "fixed", None, "월세", Decimal("800000"), 0, "2026-07", user.id, category_id=rent.id
    )
    recurring = recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"),
        frequency="monthly", start_date=date(2026, 7, 5), created_by=user.id,
    )
    cashflow_plan_service.link_recurring(db, item.id, recurring.id)

    recurring_service.update_recurring(db, recurring.id, amount=Decimal("850000"), category_id=food.id)

    [refreshed] = cashflow_plan_service.list_items(db, "2026-07")
    assert refreshed.amount == Decimal("850000")
    assert refreshed.category_id == food.id
    assert refreshed.category_name == food.name

    summary = cashflow_plan_service.compute_summary([refreshed])
    assert summary["fixed"]["planned"] == Decimal("850000")


def test_copy_from_previous_month_carries_recurring_link_forward(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    item = cashflow_plan_service.upsert_item(
        db, None, "fixed", None, "월세", Decimal("800000"), 0, "2026-07", user.id, category_id=rent.id
    )
    recurring = recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"),
        frequency="monthly", start_date=date(2026, 7, 5), created_by=user.id,
    )
    cashflow_plan_service.link_recurring(db, item.id, recurring.id)

    cashflow_plan_service.copy_from_previous_month(db, "2026-08", user.id)

    august_items = cashflow_plan_service.list_items(db, "2026-08")
    rent_item = next(i for i in august_items if i.name == "월세")
    assert rent_item.recurring_expense_id == recurring.id


@pytest.mark.parametrize("ended", ["deactivated", "past_end_date"])
def test_copy_from_previous_month_skips_items_linked_to_finished_recurring(seeded_db, ended):
    """연동 금액은 반복거래 read-through — 꺼졌거나 끝난 반복거래의 항목을 다음 달로 옮기면 끝난 월세가 계획에 남는다."""
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    item = cashflow_plan_service.upsert_item(
        db, None, "fixed", None, "월세", Decimal("800000"), 0, "2026-07", user.id, category_id=rent.id
    )
    recurring = recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"), frequency="monthly",
        start_date=date(2026, 1, 5), end_date=date(2026, 7, 31) if ended == "past_end_date" else None, created_by=user.id,
    )
    cashflow_plan_service.link_recurring(db, item.id, recurring.id)
    if ended == "deactivated":
        recurring_service.deactivate_recurring(db, recurring.id)

    assert cashflow_plan_service.copy_from_previous_month(db, "2026-08", user.id) == 0
    assert cashflow_plan_service.list_items(db, "2026-08") == []


def test_copy_into_january_drops_a_removed_spouse_as_owner(seeded_db):
    """1월로 넘기며 새로 만드는 항목은 제거된 배우자를 소유자로 두지 않는다(저장 경로라면 400)."""
    db, user = seeded_db["db"], seeded_db["user"]
    spouse = make_user(db)
    cashflow_plan_service.upsert_item(db, None, "variable", spouse.id, "용돈", Decimal("300000"), 0, "2026-12", user.id)
    user_service.remove_user(db, spouse, user)

    assert cashflow_plan_service.copy_from_previous_month(db, "2027-01", user.id) == 1
    [item] = annual_plan_service.list_items(db, 2027)
    assert item.name == "용돈" and item.owner_user_id is None


def test_annual_item_appears_in_month_list_with_its_own_id(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    annual = annual_plan_service.upsert_item(
        db, None, 2026, "fixed", None, "월세", rent.id, 0, user.id, "2026-01", "2026-12",
        monthly_targets=[
            {"year_month": "2026-07", "target_amount": Decimal("800000")},
            {"year_month": "2026-08", "target_amount": Decimal("800000")},
        ],
    )

    [item] = cashflow_plan_service.list_items(db, "2026-07")

    assert item.id == annual.id
    assert item.amount == Decimal("800000")
    assert item.category_id == rent.id
    assert item.spans_multiple_months is True
    assert cashflow_plan_service.list_items(db, "2026-06") == []

    summary = cashflow_plan_service.compute_summary([item])
    assert summary["fixed"]["planned"] == Decimal("800000")


def test_editing_month_amount_updates_only_that_month_of_the_annual_item(seeded_db):
    """이번 달 화면에서 금액을 바꾸면 연간계획의 그 달 값이 바뀐다(원본이 하나) — 다른 달과 연간 합계도
    같은 원본을 보므로 이후 연간계획을 고쳐도 "끊긴 달"이 생기지 않는다(구 폴백 승격 모델의 문제)."""
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    annual = annual_plan_service.upsert_item(
        db, None, 2026, "fixed", None, "월세", rent.id, 0, user.id, "2026-01", "2026-12",
        monthly_targets=[{"year_month": f"2026-{m:02d}", "target_amount": Decimal("800000")} for m in range(1, 13)],
    )

    cashflow_plan_service.upsert_item(
        db, annual.id, "fixed", None, "월세", Decimal("900000"), 0, "2026-07", user.id, category_id=rent.id
    )

    [out] = annual_plan_service.list_items(db, 2026)
    by_month = {mt.year_month: mt.target_amount for mt in out.monthly_targets}
    assert by_month["2026-07"] == Decimal("900000")
    assert by_month["2026-06"] == Decimal("800000")
    assert annual_plan_service.item_to_out(out)["annual_target"] == Decimal("800000") * 11 + Decimal("900000")

    # 연간 화면에서 다시 고치면 이번 달 화면도 그대로 따라온다
    annual_plan_service.upsert_item(
        db, annual.id, 2026, "fixed", None, "월세", rent.id, 0, user.id, "2026-01", "2026-12",
        monthly_targets=[{"year_month": "2026-07", "target_amount": Decimal("1000000")}],
    )
    [item] = cashflow_plan_service.list_items(db, "2026-07")
    assert item.amount == Decimal("1000000")


def test_upsert_month_outside_range_extends_item_range(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    annual = annual_plan_service.upsert_item(
        db, None, 2026, "irregular", None, "재산세", None, 0, user.id, "2026-07", "2026-07",
        monthly_targets=[{"year_month": "2026-07", "target_amount": Decimal("300000")}],
    )

    cashflow_plan_service.upsert_item(db, annual.id, "irregular", None, "재산세", Decimal("50000"), 0, "2026-09", user.id)

    db.refresh(annual)
    assert (annual.start_month, annual.end_month) == ("2026-07", "2026-09")


def test_copy_into_january_reuses_or_creates_this_years_item(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    cashflow_plan_service.upsert_item(db, None, "fixed", None, "월세", Decimal("800000"), 0, "2026-12", user.id, category_id=rent.id)
    cashflow_plan_service.upsert_item(db, None, "irregular", None, "재산세", Decimal("300000"), 1, "2026-12", user.id)
    # 2027년에 이미 월세 항목(다른 달)이 있으면 그 항목에 1월을 더한다
    existing_2027 = annual_plan_service.upsert_item(
        db, None, 2027, "fixed", None, "월세", rent.id, 0, user.id, "2027-03", "2027-03",
        monthly_targets=[{"year_month": "2027-03", "target_amount": Decimal("850000")}],
    )

    copied = cashflow_plan_service.copy_from_previous_month(db, "2027-01", user.id)

    assert copied == 2
    january = {i.name: i for i in cashflow_plan_service.list_items(db, "2027-01")}
    assert january["월세"].id == existing_2027.id
    assert january["월세"].amount == Decimal("800000")
    assert january["재산세"].amount == Decimal("300000")
    assert {i.year for i in annual_plan_service.list_items(db, 2027)} == {2027}




def test_list_items_loads_monthly_targets_without_n_plus_one(seeded_db, count_selects):
    db, user = seeded_db["db"], seeded_db["user"]
    for i in range(5):
        cashflow_plan_service.split_item_into_months(
            db, "irregular", None, f"할부{i}", Decimal("300000"), "2026-07", 3, i, user.id
        )
    db.expire_all()

    with count_selects() as n:
        items = cashflow_plan_service.list_items(db, "2026-08")
        assert all(i.spans_multiple_months for i in items)

    assert len(items) == 5
    assert n[0] <= 2  # 항목 조인 1 + monthly_targets selectin 1 (항목 수와 무관)


def test_split_item_for_rest_of_year_uses_remaining_months(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    months = cashflow_plan_service.split_item_for_rest_of_year(
        db, "irregular", None, "가전 할부", Decimal("600000"), "2026-07", 0, user.id
    )
    assert months == 6
    item = annual_plan_service.list_items(db, 2026)[0]
    assert sorted(t.year_month for t in item.monthly_targets) == [f"2026-{m:02d}" for m in range(7, 13)]
    assert sum(t.target_amount for t in item.monthly_targets) == Decimal("600000")


def test_link_recurring_rejects_weekly_and_multi_day_and_wrong_kind(seeded_db):
    db, user, rent, salary = seeded_db["db"], seeded_db["user"], seeded_db["rent"], seeded_db["salary"]
    item = cashflow_plan_service.upsert_item(
        db, None, "fixed", None, "헬스", Decimal("130000"), 0, "2026-07", user.id, category_id=rent.id
    )
    weekly = recurring_service.create_recurring(
        db, name="헬스", category_id=rent.id, amount=Decimal("30000"),
        frequency="weekly", start_date=date(2026, 7, 1), created_by=user.id,
    )
    twice = recurring_service.create_recurring(
        db, name="용돈", category_id=rent.id, amount=Decimal("100000"),
        frequency="monthly", start_date=date(2026, 7, 1), created_by=user.id, days_of_month=[5, 25],
    )
    income = recurring_service.create_recurring(
        db, name="급여", category_id=salary.id, amount=Decimal("3000000"), type_="income",
        frequency="monthly", start_date=date(2026, 7, 25), created_by=user.id,
    )
    for recurring in (weekly, twice, income):
        with pytest.raises(cashflow_plan_service.RecurringNotLinkableError):
            cashflow_plan_service.link_recurring(db, item.id, recurring.id)


def test_copy_from_previous_month_skips_installments(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    cashflow_plan_service.split_item_into_months(
        db, "variable", None, "노트북", Decimal("1000000"), "2026-09", 4, 0, user.id, category_id=food.id
    )

    assert cashflow_plan_service.copy_from_previous_month(db, "2027-01", user.id) == 0
    assert cashflow_plan_service.list_items(db, "2027-01") == []


def test_upsert_item_rejects_unknown_owner_category_and_kind_mismatch(seeded_db):
    import uuid

    from app.services.user_service import InvalidOwnerError

    db, user, food, salary = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["salary"]
    with pytest.raises(InvalidOwnerError):
        cashflow_plan_service.upsert_item(
            db, None, "variable", uuid.uuid4(), "식비", Decimal("1"), 0, "2026-07", user.id, category_id=food.id
        )
    with pytest.raises(annual_plan_service.InvalidPlanReferenceError):
        cashflow_plan_service.upsert_item(
            db, None, "variable", None, "식비", Decimal("1"), 0, "2026-07", user.id, category_id=999999
        )
    with pytest.raises(annual_plan_service.InvalidPlanReferenceError):
        cashflow_plan_service.upsert_item(
            db, None, "variable", None, "급여", Decimal("1"), 0, "2026-07", user.id, category_id=salary.id
        )


def test_suggested_totals_ignores_months_before_recording_started(seeded_db):
    # 6월부터 기록을 시작했으면 4·5월을 0원으로 넣어 3으로 나누지 않는다.
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, user, food, "300000", date(2026, 6, 20), type_="expense")

    suggested = cashflow_plan_service.suggested_totals(db, "2026-07")

    assert suggested["variable"] == Decimal("300000")
