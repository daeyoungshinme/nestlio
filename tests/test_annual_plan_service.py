from datetime import date
from decimal import Decimal

import pytest

from app.errors import InvalidInputError
from app.models.annual_plan_item_monthly_target import AnnualPlanItemMonthlyTarget
from app.services import (
    annual_plan_service,
    budget_service,
    coaching_settings_service,
    transaction_service,
    transaction_trend_service,
    user_service,
)
from tests.factories import make_user


def _breakdown(db, year: int) -> list[dict]:
    return transaction_trend_service.yearly_monthly_breakdown(db, year)


def _monthly(*, jan=None, feb=None, mar=None) -> list[dict]:
    targets = []
    if jan is not None:
        targets.append({"year_month": "2026-01", "target_amount": Decimal(jan)})
    if feb is not None:
        targets.append({"year_month": "2026-02", "target_amount": Decimal(feb)})
    if mar is not None:
        targets.append({"year_month": "2026-03", "target_amount": Decimal(mar)})
    return targets


def test_upsert_creates_new_item_with_monthly_targets(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    item = annual_plan_service.upsert_item(
        db,
        None,
        2026,
        "income",
        None,
        "월급",
        None,
        0,
        user.id,
        "2026-01",
        "2026-12",
        monthly_targets=_monthly(jan="3000000", feb="3000000"),
    )

    assert item.id is not None
    assert item.year == 2026
    assert item.section == "income"
    assert item.name == "월급"
    assert item.start_month == "2026-01"
    assert item.end_month == "2026-12"
    assert len(item.monthly_targets) == 2
    assert {mt.year_month for mt in item.monthly_targets} == {"2026-01", "2026-02"}


def test_upsert_updates_existing_item_and_monthly_targets_preserve_others(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    item = annual_plan_service.upsert_item(
        db,
        None,
        2026,
        "variable",
        None,
        "식비",
        food.id,
        0,
        user.id,
        "2026-01",
        "2026-12",
        monthly_targets=_monthly(jan="500000", feb="500000"),
    )

    updated = annual_plan_service.upsert_item(
        db,
        item.id,
        2026,
        "variable",
        None,
        "식비(수정)",
        food.id,
        0,
        user.id,
        "2026-01",
        "2026-12",
        monthly_targets=_monthly(jan="600000", feb="500000"),
    )

    assert updated.id == item.id
    assert updated.name == "식비(수정)"
    jan = next(mt for mt in updated.monthly_targets if mt.year_month == "2026-01")
    assert jan.target_amount == Decimal("600000")


def test_upsert_drops_removed_months(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    item = annual_plan_service.upsert_item(
        db,
        None,
        2026,
        "income",
        None,
        "부수입",
        None,
        0,
        user.id,
        "2026-01",
        "2026-12",
        monthly_targets=_monthly(jan="100000", feb="100000"),
    )

    updated = annual_plan_service.upsert_item(
        db,
        item.id,
        2026,
        "income",
        None,
        "부수입",
        None,
        0,
        user.id,
        "2026-01",
        "2026-12",
        monthly_targets=_monthly(jan="100000"),
    )

    assert len(updated.monthly_targets) == 1
    assert updated.monthly_targets[0].year_month == "2026-01"


def test_upsert_narrows_period_and_drops_out_of_range_months(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    item = annual_plan_service.upsert_item(
        db,
        None,
        2026,
        "income",
        None,
        "상여금",
        None,
        0,
        user.id,
        "2026-01",
        "2026-12",
        monthly_targets=_monthly(jan="100000", feb="100000", mar="100000"),
    )

    updated = annual_plan_service.upsert_item(
        db,
        item.id,
        2026,
        "income",
        None,
        "상여금",
        None,
        0,
        user.id,
        "2026-01",
        "2026-02",
        monthly_targets=_monthly(jan="100000", feb="100000"),
    )

    assert updated.start_month == "2026-01"
    assert updated.end_month == "2026-02"
    assert {mt.year_month for mt in updated.monthly_targets} == {"2026-01", "2026-02"}


def test_delete_item_cascades_monthly_targets(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    item = annual_plan_service.upsert_item(
        db,
        None,
        2026,
        "income",
        None,
        "월급",
        None,
        0,
        user.id,
        "2026-01",
        "2026-12",
        monthly_targets=_monthly(jan="3000000"),
    )
    item_id = item.id

    annual_plan_service.delete_item(db, item_id)

    assert db.get(annual_plan_service.AnnualPlanItem, item_id) is None
    remaining = db.query(AnnualPlanItemMonthlyTarget).filter(AnnualPlanItemMonthlyTarget.item_id == item_id).count()
    assert remaining == 0


def test_delete_item_is_noop_when_missing(seeded_db):
    db = seeded_db["db"]
    annual_plan_service.delete_item(db, 1999)  # should not raise


def test_list_items_filters_by_year_and_section(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    annual_plan_service.upsert_item(db, None, 2025, "income", None, "작년 수입", None, 0, user.id, "2025-01", "2025-12")
    annual_plan_service.upsert_item(db, None, 2026, "income", None, "올해 수입", None, 0, user.id, "2026-01", "2026-12")
    annual_plan_service.upsert_item(db, None, 2026, "fixed", None, "올해 고정지출", None, 0, user.id, "2026-01", "2026-12")

    items_2026 = annual_plan_service.list_items(db, 2026)
    assert {i.name for i in items_2026} == {"올해 수입", "올해 고정지출"}

    income_2026 = annual_plan_service.list_items(db, 2026, section="income")
    assert [i.name for i in income_2026] == ["올해 수입"]


def test_item_to_out_includes_derived_annual_target_and_category(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    item = annual_plan_service.upsert_item(
        db,
        None,
        2026,
        "variable",
        None,
        "식비",
        food.id,
        0,
        user.id,
        "2026-01",
        "2026-12",
        monthly_targets=_monthly(jan="500000", feb="500000"),
    )

    out = annual_plan_service.item_to_out(item)

    assert out["annual_target"] == Decimal("1000000")
    assert out["category_name"] == "식비"
    assert out["start_month"] == "2026-01"
    assert out["end_month"] == "2026-12"


def test_section_summary_derives_target_from_item_sum(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    annual_plan_service.upsert_item(
        db,
        None,
        2026,
        "income",
        None,
        "월급",
        None,
        0,
        user.id,
        "2026-01",
        "2026-12",
        monthly_targets=_monthly(jan="3000000", feb="3000000"),
    )
    annual_plan_service.upsert_item(
        db,
        None,
        2026,
        "income",
        None,
        "부수입",
        None,
        0,
        user.id,
        "2026-01",
        "2026-12",
        monthly_targets=_monthly(jan="500000", feb="500000"),
    )

    summary = annual_plan_service.section_summary(db, 2026, "income", today=date(2026, 2, 28), breakdown=_breakdown(db, 2026))

    assert summary["elapsed_months"] == 2
    assert summary["target_to_date"] == Decimal("7000000")  # (3M+0.5M)*2
    assert summary["annual_target"] == Decimal("7000000")  # 1~12월 전체 합 — 3~12월은 미입력이라 0


def test_section_summary_annual_target_includes_months_beyond_elapsed(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    annual_plan_service.upsert_item(
        db,
        None,
        2026,
        "income",
        None,
        "월급",
        None,
        0,
        user.id,
        "2026-01",
        "2026-12",
        monthly_targets=_monthly(jan="1000000", mar="1000000"),
    )

    summary = annual_plan_service.section_summary(db, 2026, "income", today=date(2026, 1, 31), breakdown=_breakdown(db, 2026))

    assert summary["elapsed_months"] == 1
    assert summary["target_to_date"] == Decimal("1000000")  # 1월치만
    assert summary["annual_target"] == Decimal("2000000")  # 1월 + 3월, 경과 여부와 무관하게 전체 합


def test_section_summary_annual_pct_uses_full_year_target_unlike_pct(seeded_db):
    """pct는 '지금까지 목표'(target_to_date) 대비라 몰아서 계획된 미래 달 때문에 100%를 넘게
    보일 수 있는데, annual_pct는 연간 전체 목표 대비라 같은 상황에서도 낮게 나온다 — 두 값이
    서로 다른 질문에 답한다는 걸 확인한다."""
    db, user, salary = seeded_db["db"], seeded_db["user"], seeded_db["salary"]
    annual_plan_service.upsert_item(
        db,
        None,
        2026,
        "income",
        None,
        "월급",
        None,
        0,
        user.id,
        "2026-01",
        "2026-12",
        monthly_targets=_monthly(jan="500000", mar="9500000"),
    )
    transaction_service.create_transaction(db, user_id=user.id, category_id=salary.id, type_="income", amount=Decimal("2000000"), transaction_date=date(2026, 1, 15))

    summary = annual_plan_service.section_summary(db, 2026, "income", today=date(2026, 1, 31), breakdown=_breakdown(db, 2026))

    assert summary["target_to_date"] == Decimal("500000")
    assert summary["annual_target"] == Decimal("10000000")
    assert summary["pct"] == 400.0
    assert summary["annual_pct"] == 20.0


def test_section_summary_income_actual_from_transactions(seeded_db):
    db, user, salary = seeded_db["db"], seeded_db["user"], seeded_db["salary"]
    annual_plan_service.upsert_item(
        db,
        None,
        2026,
        "income",
        None,
        "월급",
        None,
        0,
        user.id,
        "2026-01",
        "2026-12",
        monthly_targets=_monthly(jan="3000000", feb="3000000"),
    )
    transaction_service.create_transaction(db, user_id=user.id, category_id=salary.id, type_="income", amount=Decimal("3000000"), transaction_date=date(2026, 1, 15))
    transaction_service.create_transaction(db, user_id=user.id, category_id=salary.id, type_="income", amount=Decimal("3000000"), transaction_date=date(2026, 2, 15))
    # 아직 오지 않은 3월 거래 — today가 2월이므로 집계에 포함되면 안 된다
    transaction_service.create_transaction(db, user_id=user.id, category_id=salary.id, type_="income", amount=Decimal("9000000"), transaction_date=date(2026, 3, 1))

    summary = annual_plan_service.section_summary(db, 2026, "income", today=date(2026, 2, 28), breakdown=_breakdown(db, 2026))

    assert summary["actual"] == Decimal("6000000")
    assert summary["pct"] == 100.0
    assert summary["status"] == "ok"
    mar = next(m for m in summary["monthly"] if m["year_month"] == "2026-03")
    assert mar["actual"] is None


def test_section_summary_expense_over_target_is_critical(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    annual_plan_service.upsert_item(
        db, None, 2026, "variable", None, "식비", food.id, 0, user.id, "2026-01", "2026-12", monthly_targets=_monthly(jan="100000")
    )
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("200000"), transaction_date=date(2026, 1, 10))

    summary = annual_plan_service.section_summary(db, 2026, "variable", today=date(2026, 1, 31), breakdown=_breakdown(db, 2026))

    assert summary["actual"] == Decimal("200000")
    assert summary["target_to_date"] == Decimal("100000")
    assert summary["status"] == "critical"


def test_section_summary_income_under_target_is_critical(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    annual_plan_service.upsert_item(
        db, None, 2026, "income", None, "월급", None, 0, user.id, "2026-01", "2026-12", monthly_targets=_monthly(jan="1000000")
    )

    summary = annual_plan_service.section_summary(db, 2026, "income", today=date(2026, 1, 31), breakdown=_breakdown(db, 2026))

    assert summary["actual"] == Decimal("0")
    assert summary["status"] == "critical"


def test_section_summary_future_year_has_null_pct(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    annual_plan_service.upsert_item(
        db, None, 2027, "income", None, "월급", None, 0, user.id, "2027-01", "2027-12", monthly_targets=_monthly(jan="1000000")
    )

    summary = annual_plan_service.section_summary(db, 2027, "income", today=date(2026, 6, 1), breakdown=_breakdown(db, 2027))

    assert summary["elapsed_months"] == 0
    assert summary["actual"] == Decimal("0")
    assert summary["pct"] is None
    assert summary["status"] is None


def test_section_summary_empty_section_has_zero_targets(seeded_db):
    db = seeded_db["db"]
    summary = annual_plan_service.section_summary(db, 2026, "fixed", today=date(2026, 3, 1), breakdown=_breakdown(db, 2026))
    assert summary["target_to_date"] == Decimal("0")
    assert all(m["target_amount"] == Decimal("0.00") for m in summary["monthly"])


def test_summary_for_year_includes_all_four_sections(seeded_db):
    db = seeded_db["db"]
    summary = annual_plan_service.summary_for_year(db, 2026, today=date(2026, 1, 1))
    assert set(summary.keys()) == {"income", "fixed", "variable", "irregular", "expense_total", "available"}


def test_summary_for_year_computes_expense_total_and_available(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    annual_plan_service.upsert_item(
        db, None, 2026, "income", None, "월급", None, 0, user.id, "2026-01", "2026-12", monthly_targets=_monthly(jan="3000000")
    )
    annual_plan_service.upsert_item(
        db, None, 2026, "fixed", None, "월세", None, 0, user.id, "2026-01", "2026-12", monthly_targets=_monthly(jan="1000000")
    )
    annual_plan_service.upsert_item(
        db, None, 2026, "variable", None, "식비", food.id, 0, user.id, "2026-01", "2026-12", monthly_targets=_monthly(jan="500000")
    )
    annual_plan_service.upsert_item(
        db, None, 2026, "irregular", None, "경조사", None, 0, user.id, "2026-01", "2026-12", monthly_targets=_monthly(jan="200000")
    )

    summary = annual_plan_service.summary_for_year(db, 2026, today=date(2026, 1, 1))

    assert summary["expense_total"] == Decimal("1700000")  # 1M + 0.5M + 0.2M
    assert summary["available"] == Decimal("1300000")  # 3M - 1.7M


def test_category_budget_vs_actual_sums_item_targets_by_category(seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    annual_plan_service.upsert_item(
        db, None, 2026, "variable", None, "식비1", food.id, 0, user.id, "2026-01", "2026-12", monthly_targets=_monthly(jan="300000")
    )
    annual_plan_service.upsert_item(
        db, None, 2026, "variable", None, "식비2", food.id, 0, user.id, "2026-01", "2026-12", monthly_targets=_monthly(jan="200000")
    )
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("400000"), transaction_date=date(2026, 1, 10))

    rows = annual_plan_service.category_budget_vs_actual(db, 2026)

    food_row = next(r for r in rows if r["category_id"] == food.id)
    assert food_row["budget"] == Decimal("500000")  # 300000 + 200000
    assert food_row["actual"] == Decimal("400000")
    assert food_row["status"] == "ok"

    rent_row = next(r for r in rows if r["category_id"] == rent.id)
    assert rent_row["budget"] == Decimal("0")
    assert rent_row["actual"] == Decimal("0")
    assert rent_row["status"] == "ok"


def test_category_budget_vs_actual_over_budget_is_critical(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    annual_plan_service.upsert_item(
        db, None, 2026, "variable", None, "식비", food.id, 0, user.id, "2026-01", "2026-12", monthly_targets=_monthly(jan="100000")
    )
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("200000"), transaction_date=date(2026, 1, 10))

    rows = annual_plan_service.category_budget_vs_actual(db, 2026)

    food_row = next(r for r in rows if r["category_id"] == food.id)
    assert food_row["status"] == "critical"


def test_category_budget_status_matches_monthly_under_household_threshold_override(seeded_db):
    """월간(budget_service.budget_vs_actual)과 연간(category_budget_vs_actual)이 같은 초과율에서
    같은 status를 매겨야 한다 — 특히 가구가 임계값을 조정했을 때. 예전에는 연간이 env 기본값만
    써서 월간과 갈렸다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    # 연간계획: 식비 1월 목표 100000 — 이번 달 계획은 이 연간계획의 1월 단면이라 월간 예산도 100000이다.
    annual_plan_service.upsert_item(
        db, None, 2026, "variable", None, "식비", food.id, 0, user.id, "2026-01", "2026-12", monthly_targets=_monthly(jan="100000")
    )
    # 실적 80000 → pct 80%. env 기본값(warn 90)이면 ok, 가구가 warn=70으로 낮추면 warn.
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("80000"), transaction_date=date(2026, 1, 10))
    coaching_settings_service.set_thresholds(db, {"budget_warn_pct": 70.0, "budget_critical_pct": 100.0}, user.id)
    thresholds = coaching_settings_service.get_thresholds(db)
    warn, crit = thresholds["budget_warn_pct"], thresholds["budget_critical_pct"]

    monthly = next(
        r for r in budget_service.budget_vs_actual(db, "2026-01", warn, crit) if r["category_id"] == food.id
    )
    yearly = next(
        r for r in annual_plan_service.category_budget_vs_actual(db, 2026, warn, crit) if r["category_id"] == food.id
    )
    assert monthly["status"] == yearly["status"] == "warn"


def test_seed_year_from_previous_year_copies_items_into_new_year(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    annual_plan_service.upsert_item(
        db, None, 2026, "fixed", None, "월세", rent.id, 0, user.id, "2026-01", "2026-12",
        monthly_targets=[{"year_month": "2026-03", "target_amount": Decimal("800000")}],
    )

    created = annual_plan_service.seed_year(db, 2027, "previous_year", user.id, date(2026, 12, 20))

    assert created == 1
    [item] = annual_plan_service.list_items(db, 2027)
    assert item.name == "월세"
    assert [(mt.year_month, mt.target_amount) for mt in item.monthly_targets] == [("2027-03", Decimal("800000"))]


def test_seed_year_from_recurring_links_monthly_items_and_skips_savings(seeded_db):
    from app.models.category import Category
    from app.services import recurring_service

    db, user, rent, salary = seeded_db["db"], seeded_db["user"], seeded_db["rent"], seeded_db["salary"]
    savings_cat = Category(name="적금", type="fixed", color="#000", sort_order=0, is_savings=True)
    db.add(savings_cat)
    db.commit()
    rent_rec = recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"),
        frequency="monthly", start_date=date(2026, 1, 5), created_by=user.id,
    )
    recurring_service.create_recurring(
        db, name="월급", category_id=salary.id, amount=Decimal("3000000"),
        frequency="monthly", start_date=date(2026, 1, 25), created_by=user.id, type_="income",
    )
    recurring_service.create_recurring(
        db, name="적금 이체", category_id=savings_cat.id, amount=Decimal("500000"),
        frequency="monthly", start_date=date(2026, 1, 10), created_by=user.id,
    )

    created = annual_plan_service.seed_year(db, 2027, "recurring", user.id, date(2026, 12, 20))

    assert created == 2
    items = {i.name: i for i in annual_plan_service.list_items(db, 2027)}
    assert items["월세"].recurring_expense_id == rent_rec.id
    assert items["월세"].section == "fixed"
    assert len(items["월세"].monthly_targets) == 12
    assert items["월급"].section == "income"
    assert "적금 이체" not in items


def test_seed_year_from_recent_average_uses_trailing_three_months(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    for month, amount in ((9, "300000"), (10, "330000"), (11, "360000")):
        transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal(amount), transaction_date=date(2026, month, 5))

    created = annual_plan_service.seed_year(db, 2027, "recent_average", user.id, date(2026, 12, 20))

    assert created == 1
    [item] = annual_plan_service.list_items(db, 2027)
    assert item.section == "variable"
    assert {mt.target_amount for mt in item.monthly_targets} == {Decimal("330000")}


def test_seed_year_from_recent_year_average_covers_twelve_months_with_records(seeded_db):
    """12개월 평균은 비정기 지출(경조사 등)까지 담고, 이번 달·기록이 없는 달은 나누지 않는다."""
    db, user, food, events = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["events"]
    for month in range(3, 12):  # 2026-03 ~ 11, 기록 있는 달 9개
        transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("300000"), transaction_date=date(2026, month, 5))
    transaction_service.create_transaction(db, user_id=user.id, category_id=events.id, type_="expense", amount=Decimal("900000"), transaction_date=date(2026, 5, 10))
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("5000000"), transaction_date=date(2026, 12, 1))  # 이번 달 — 제외

    assert annual_plan_service.seed_year(db, 2027, "recent_year_average", user.id, date(2026, 12, 20)) == 2

    by_name = {item.name: item for item in annual_plan_service.list_items(db, 2027)}
    assert {mt.target_amount for mt in by_name[food.name].monthly_targets} == {Decimal("300000")}
    assert {mt.target_amount for mt in by_name[events.name].monthly_targets} == {Decimal("100000")}  # 90만 / 9
    assert by_name[events.name].section == "irregular" and len(by_name[events.name].monthly_targets) == 12


def test_seed_preview_lists_candidates_without_saving_and_seed_keeps_only_chosen(seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    for category, amount in ((food, "300000"), (rent, "800000")):
        transaction_service.create_transaction(db, user_id=user.id, category_id=category.id, type_="expense", amount=Decimal(amount), transaction_date=date(2026, 11, 5))

    preview = annual_plan_service.seed_preview(db, 2027, "recent_average", date(2026, 12, 20))

    assert preview["has_items"] is False and annual_plan_service.list_items(db, 2027) == []
    rows = {row["name"]: row for row in preview["items"]}
    assert rows[rent.name]["key"] == f"category:{rent.id}" and rows[rent.name]["section"] == "fixed"
    assert (rows[rent.name]["months"], rows[rent.name]["monthly_average"], rows[rent.name]["year_total"]) == (
        12, Decimal("800000"), Decimal("9600000"),
    )

    assert annual_plan_service.seed_year(
        db, 2027, "recent_average", user.id, date(2026, 12, 20), keys=[f"category:{rent.id}", "category:999"]
    ) == 1
    assert [item.name for item in annual_plan_service.list_items(db, 2027)] == [rent.name]
    assert annual_plan_service.seed_preview(db, 2027, "recent_average", date(2026, 12, 20))["has_items"] is True


def test_seed_year_with_no_chosen_keys_is_rejected(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"), transaction_date=date(2026, 11, 5))
    with pytest.raises(InvalidInputError):
        annual_plan_service.seed_year(db, 2027, "recent_average", user.id, date(2026, 12, 20), keys=["category:999"])
    assert annual_plan_service.list_items(db, 2027) == []


def test_seed_year_from_previous_year_drops_a_removed_spouse_as_owner(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    spouse = make_user(db)
    annual_plan_service.upsert_item(
        db, None, 2026, "variable", spouse.id, "용돈", None, 0, user.id, "2026-01", "2026-01",
        monthly_targets=[{"year_month": "2026-01", "target_amount": Decimal("300000")}],
    )
    user_service.remove_user(db, spouse, user)

    [row] = annual_plan_service.seed_preview(db, 2027, "previous_year", date(2026, 12, 20))["items"]
    assert row["owner_user_id"] is None
    annual_plan_service.seed_year(db, 2027, "previous_year", user.id, date(2026, 12, 20))
    [item] = annual_plan_service.list_items(db, 2027)
    assert item.owner_user_id is None


def test_seed_year_refuses_when_year_already_has_items(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    annual_plan_service.upsert_item(
        db, None, 2027, "fixed", None, "월세", None, 0, user.id, "2027-01", "2027-01",
        monthly_targets=[{"year_month": "2027-01", "target_amount": Decimal("1")}],
    )
    with pytest.raises(annual_plan_service.PlanAlreadyExistsError):
        annual_plan_service.seed_year(db, 2027, "previous_year", user.id, date(2026, 12, 20))


def test_set_month_target_updates_existing_month_only():
    from app.models.annual_plan_item import AnnualPlanItem

    item = AnnualPlanItem(year=2026, section="fixed", name="월세", start_month="2026-01", end_month="2026-12")
    item.monthly_targets = [
        AnnualPlanItemMonthlyTarget(year_month="2026-03", target_amount=Decimal("500000")),
        AnnualPlanItemMonthlyTarget(year_month="2026-04", target_amount=Decimal("500000")),
    ]

    annual_plan_service.set_month_target(item, "2026-03", Decimal("550000"))

    by_month = {mt.year_month: mt.target_amount for mt in item.monthly_targets}
    assert by_month == {"2026-03": Decimal("550000"), "2026-04": Decimal("500000")}
    assert (item.start_month, item.end_month) == ("2026-01", "2026-12")


def test_set_month_target_outside_period_appends_and_widens_range():
    # 이번 달 화면에서 적용 기간 밖의 달을 조정하면 그 달까지 기간을 넓혀야 연간 합계에 잡힌다.
    from app.models.annual_plan_item import AnnualPlanItem

    item = AnnualPlanItem(year=2026, section="fixed", name="보험", start_month="2026-03", end_month="2026-06")
    item.monthly_targets = []

    annual_plan_service.set_month_target(item, "2026-09", Decimal("120000"))
    annual_plan_service.set_month_target(item, "2026-01", Decimal("120000"))

    assert sorted(mt.year_month for mt in item.monthly_targets) == ["2026-01", "2026-09"]
    assert (item.start_month, item.end_month) == ("2026-01", "2026-09")


def test_seed_year_from_previous_year_skips_finished_installments(seeded_db):
    from app.services import cashflow_plan_service

    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    cashflow_plan_service.split_item_into_months(
        db, "variable", None, "노트북", Decimal("1000000"), "2026-09", 4, 0, user.id, category_id=food.id
    )
    annual_plan_service.upsert_item(
        db, None, 2026, "fixed", None, "월세", rent.id, 0, user.id, "2026-01", "2026-12",
        monthly_targets=[{"year_month": "2026-03", "target_amount": Decimal("800000")}],
    )

    assert annual_plan_service.seed_year(db, 2027, "previous_year", user.id, date(2026, 12, 20)) == 1
    assert [item.name for item in annual_plan_service.list_items(db, 2027)] == ["월세"]


def _savings_category(db):
    from app.models.category import Category

    cat = Category(name="청약저축", type="fixed", color="#000", sort_order=0, is_savings=True)
    db.add(cat)
    db.commit()
    return cat


def test_plan_item_rejects_newly_assigned_savings_category(seeded_db):
    # 저축 카테고리 거래는 지출 실적에서 빠지므로 계획 항목에 두면 실적이 영원히 0이다.
    db, user = seeded_db["db"], seeded_db["user"]
    savings_cat = _savings_category(db)

    with pytest.raises(annual_plan_service.InvalidPlanReferenceError):
        annual_plan_service.upsert_item(
            db, None, 2026, "fixed", None, "청약", savings_cat.id, 0, user.id, "2026-01", "2026-12",
            monthly_targets=_monthly(jan="300000"),
        )


def test_budget_rows_skip_savings_categories(seeded_db):
    db = seeded_db["db"]
    savings_cat = _savings_category(db)

    rows = budget_service.budget_vs_actual(db, "2026-07")

    assert savings_cat.id not in {r["category_id"] for r in rows}
    assert seeded_db["food"].id in {r["category_id"] for r in rows}


def test_seed_year_from_recurring_respects_start_and_end_dates(seeded_db):
    from app.services import recurring_service

    db, user, rent, events = seeded_db["db"], seeded_db["user"], seeded_db["rent"], seeded_db["events"]
    recurring_service.create_recurring(
        db, name="자동차 할부", category_id=rent.id, amount=Decimal("400000"),
        frequency="monthly", start_date=date(2025, 4, 10), end_date=date(2027, 3, 10), created_by=user.id,
    )
    recurring_service.create_recurring(
        db, name="학원비", category_id=rent.id, amount=Decimal("200000"),
        frequency="monthly", start_date=date(2027, 6, 1), created_by=user.id,
    )
    recurring_service.create_recurring(
        db, name="자동차세", category_id=events.id, amount=Decimal("300000"),
        frequency="yearly", start_date=date(2025, 6, 16), end_date=date(2026, 6, 16), created_by=user.id,
    )

    annual_plan_service.seed_year(db, 2027, "recurring", user.id, date(2026, 12, 20))

    items = {i.name: i for i in annual_plan_service.list_items(db, 2027)}
    assert sorted(mt.year_month for mt in items["자동차 할부"].monthly_targets) == ["2027-01", "2027-02", "2027-03"]
    assert [mt.year_month for mt in items["학원비"].monthly_targets][0] == "2027-06"
    assert len(items["학원비"].monthly_targets) == 7
    assert "자동차세" not in items  # 2027년에 해당하는 달이 없다


def test_seed_year_from_previous_year_drops_ended_or_inactive_recurring_months(seeded_db):
    """연동 금액은 반복거래에서 read-through — 끝난 달·꺼진 반복거래까지 옮기면 올해 계획이 부풀어진다."""
    from app.services import cashflow_plan_service, recurring_service

    db, user, rent, food = seeded_db["db"], seeded_db["user"], seeded_db["rent"], seeded_db["food"]
    ending = recurring_service.create_recurring(
        db, name="할부금", category_id=rent.id, amount=Decimal("100000"),
        frequency="monthly", start_date=date(2026, 1, 5), end_date=date(2027, 3, 5), created_by=user.id,
    )
    stopped = recurring_service.create_recurring(
        db, name="구독", category_id=food.id, amount=Decimal("10000"),
        frequency="monthly", start_date=date(2026, 1, 5), created_by=user.id,
    )
    for name, rec, section, category in (("할부금", ending, "fixed", rent), ("구독", stopped, "variable", food)):
        item = annual_plan_service.upsert_item(
            db, None, 2026, section, None, name, category.id, 0, user.id, "2026-01", "2026-12",
            monthly_targets=[{"year_month": f"2026-{m:02d}", "target_amount": rec.amount} for m in range(1, 13)],
        )
        cashflow_plan_service.link_recurring(db, item.id, rec.id)
    stopped.is_active = False
    db.commit()

    assert annual_plan_service.seed_year(db, 2027, "previous_year", user.id, date(2026, 12, 20)) == 1
    [item] = annual_plan_service.list_items(db, 2027)
    assert item.name == "할부금"
    assert [mt.year_month for mt in item.monthly_targets] == ["2027-01", "2027-02", "2027-03"]


def test_seed_preview_from_previous_year_uses_current_amount_of_linked_recurring(seeded_db):
    """연동 금액은 read-through라 작년에 저장된 금액은 그새 오른 월세를 모른다 — 미리보기 합계가 저장 뒤 계획과 같아야 한다."""
    from app.services import cashflow_plan_service, recurring_service

    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    rec = recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"),
        frequency="monthly", start_date=date(2026, 1, 5), created_by=user.id,
    )
    item = annual_plan_service.upsert_item(
        db, None, 2026, "fixed", None, "월세", rent.id, 0, user.id, "2026-01", "2026-12",
        monthly_targets=[{"year_month": f"2026-{m:02d}", "target_amount": Decimal("800000")} for m in range(1, 13)],
    )
    cashflow_plan_service.link_recurring(db, item.id, rec.id)
    recurring_service.update_recurring(db, rec.id, today=date(2026, 12, 1), amount=Decimal("850000"))

    [row] = annual_plan_service.seed_preview(db, 2027, "previous_year", date(2026, 12, 20))["items"]
    assert row["monthly_average"] == Decimal("850000")
    assert row["year_total"] == Decimal("10200000")
    annual_plan_service.seed_year(db, 2027, "previous_year", user.id, date(2026, 12, 20))
    view = annual_plan_service.plan_view(db, 2027, date(2026, 12, 20))
    assert view["summary"]["fixed"]["annual_target"] == row["year_total"]


def test_plan_year_to_start_only_in_season_while_the_new_year_is_empty(seeded_db):
    """12월엔 이듬해, 1월엔 올해 — 그해 계획이 비어 있을 때만. 다른 달은 안내하지 않는다."""
    db, user = seeded_db["db"], seeded_db["user"]
    assert annual_plan_service.plan_year_to_start(db, date(2026, 12, 9)) == 2027
    assert annual_plan_service.plan_year_to_start(db, date(2027, 1, 20)) == 2027
    assert annual_plan_service.plan_year_to_start(db, date(2026, 11, 30)) is None
    assert annual_plan_service.plan_year_to_start(db, date(2027, 2, 1)) is None

    annual_plan_service.upsert_item(
        db, None, 2027, "fixed", None, "월세", None, 0, user.id, "2027-01", "2027-01",
        monthly_targets=[{"year_month": "2027-01", "target_amount": Decimal("1")}],
    )
    assert annual_plan_service.plan_year_to_start(db, date(2026, 12, 9)) is None
    assert annual_plan_service.plan_year_to_start(db, date(2027, 1, 20)) is None


def test_progress_to_date_sums_plan_and_actual_from_january_through_the_month(seeded_db):
    """지난달(7월)까지 누적 — 8월 계획·거래는 안 들어가고, 지출은 고정·변동·비정기 합(계획 › 연간 머리글과 같은 계산)."""
    db, user, rent, food, salary = (
        seeded_db["db"], seeded_db["user"], seeded_db["rent"], seeded_db["food"], seeded_db["salary"],
    )
    assert annual_plan_service.progress_to_date(db, date(2026, 7, 31)) is None  # 계획 없음

    for section, name, category, amount in (
        ("income", "월급", salary, "3000000"), ("fixed", "월세", rent, "800000"), ("variable", "식비", food, "400000"),
    ):
        annual_plan_service.upsert_item(
            db, None, 2026, section, None, name, category.id, 0, user.id, "2026-01", "2026-12",
            monthly_targets=[{"year_month": f"2026-{m:02d}", "target_amount": Decimal(amount)} for m in range(1, 13)],
        )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=salary.id, type_="income", amount=Decimal("2900000"),
        transaction_date=date(2026, 7, 25),
    )
    for day, amount in ((date(2026, 7, 5), "800000"), (date(2026, 7, 10), "500000"), (date(2026, 8, 3), "999999")):
        category = rent if amount == "800000" else food
        transaction_service.create_transaction(
            db, user_id=user.id, category_id=category.id, type_="expense", amount=Decimal(amount), transaction_date=day,
        )

    progress = annual_plan_service.progress_to_date(db, date(2026, 7, 31))

    assert progress == {
        "year": 2026,
        "through_month": 7,
        "income": {"planned": Decimal("21000000"), "actual": Decimal("2900000")},
        "expense": {"planned": Decimal("8400000"), "actual": Decimal("1300000")},
    }
