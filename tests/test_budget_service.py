from datetime import date
from decimal import Decimal

from app.services import budget_service, cashflow_plan_service, recurring_service
from app.utils.dates import year_month_str
from tests.factories import make_transaction


def _set_budget(db, category, year_month, amount, updated_by, name=None):
    return cashflow_plan_service.upsert_item(
        db, None, category.type, None, name or category.name, Decimal(amount), 0, year_month, updated_by,
        category_id=category.id,
    )


def test_budget_vs_actual_percentage(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    ym = year_month_str(date(2026, 7, 15))
    _set_budget(db, food, ym, "100000", user.id)
    make_transaction(db, user, food, "60000", date(2026, 7, 5))
    make_transaction(db, user, food, "30000", date(2026, 7, 20))

    rows = budget_service.budget_vs_actual(db, ym)
    food_row = next(r for r in rows if r["category_id"] == food.id)

    assert food_row["actual"] == Decimal("90000")
    assert food_row["pct"] == 90.0
    assert food_row["status"] == "warn"  # >= 90% warn threshold


def test_budget_vs_actual_critical_at_100(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    ym = year_month_str(date(2026, 7, 15))
    _set_budget(db, food, ym, "50000", user.id)
    make_transaction(db, user, food, "50000", date(2026, 7, 5))

    rows = budget_service.budget_vs_actual(db, ym)
    food_row = next(r for r in rows if r["category_id"] == food.id)

    assert food_row["pct"] == 100.0
    assert food_row["status"] == "critical"


def test_budget_vs_actual_no_spend_is_ok(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    ym = year_month_str(date(2026, 7, 15))
    _set_budget(db, food, ym, "50000", user.id)

    rows = budget_service.budget_vs_actual(db, ym)
    food_row = next(r for r in rows if r["category_id"] == food.id)

    assert food_row["actual"] == Decimal("0")
    assert food_row["pct"] == 0.0
    assert food_row["status"] == "ok"


def test_budget_vs_actual_sums_multiple_items_tagged_to_same_category(seeded_db):
    """Two differently-named plan items both tagged with the same category (e.g. two subscriptions
    under "식비") should sum into a single budget cap for that category."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    ym = year_month_str(date(2026, 7, 15))
    _set_budget(db, food, ym, "70000", user.id, name="외식")
    _set_budget(db, food, ym, "30000", user.id, name="배달")
    make_transaction(db, user, food, "90000", date(2026, 7, 5))

    rows = budget_service.budget_vs_actual(db, ym)
    food_row = next(r for r in rows if r["category_id"] == food.id)

    assert food_row["pct"] == 90.0  # 90000 / (70000+30000)
    assert food_row["status"] == "warn"


def test_budget_reflects_updated_recurring_amount_for_linked_item(seeded_db):
    """get_budgets_for_month is a raw SQL aggregate, so it must join through to the linked recurring
    expense too - not just the Python-side amount property that cashflow_plan_service uses."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    ym = year_month_str(date(2026, 7, 15))
    item = _set_budget(db, food, ym, "70000", user.id)
    recurring = recurring_service.create_recurring(
        db, name="식비", category_id=food.id, amount=Decimal("70000"),
        frequency="monthly", start_date=date(2026, 7, 5), created_by=user.id,
    )
    cashflow_plan_service.link_recurring(db, item.id, recurring.id)

    recurring_service.update_recurring(db, recurring.id, amount=Decimal("120000"))

    budgets = budget_service.get_budgets_for_month(db, ym)
    assert budgets[food.id] == Decimal("120000")


def test_budget_vs_actual_suggested_amount_is_trailing_average(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, user, food, "150000", date(2026, 4, 5))
    make_transaction(db, user, food, "100000", date(2026, 5, 5))
    make_transaction(db, user, food, "200000", date(2026, 6, 5))
    ym = year_month_str(date(2026, 7, 15))
    _set_budget(db, food, ym, "100000", user.id)

    rows = budget_service.budget_vs_actual(db, ym)
    food_row = next(r for r in rows if r["category_id"] == food.id)

    assert food_row["suggested_amount"] == Decimal("150000")  # (150000+100000+200000)/3


def test_budget_vs_actual_suggested_amount_is_none_without_history(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    ym = year_month_str(date(2026, 7, 15))
    _set_budget(db, food, ym, "50000", user.id)

    rows = budget_service.budget_vs_actual(db, ym)
    food_row = next(r for r in rows if r["category_id"] == food.id)

    assert food_row["suggested_amount"] is None


def test_copy_from_previous_month_skips_existing(seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    july = year_month_str(date(2026, 7, 15))
    august = year_month_str(date(2026, 8, 15))
    _set_budget(db, food, july, "100000", user.id)
    _set_budget(db, rent, july, "800000", user.id)
    _set_budget(db, rent, august, "900000", user.id)  # already set, should not be overwritten

    copied = cashflow_plan_service.copy_from_previous_month(db, august, user.id)

    august_budgets = budget_service.get_budgets_for_month(db, august)
    assert copied == 1  # only food was missing
    assert august_budgets[food.id] == Decimal("100000")
    assert august_budgets[rent.id] == Decimal("900000")  # untouched


def test_budget_includes_category_budgeted_only_in_annual_plan(seeded_db):
    """회귀: 구 모델에선 월간 행만 읽어 연간계획에만 있는 카테고리 예산이 0으로 빠졌다(예산 경고·코칭 누락)."""
    from app.services import annual_plan_service

    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    annual_plan_service.upsert_item(
        db, None, 2026, "variable", None, "식비", food.id, 0, user.id, "2026-01", "2026-12",
        monthly_targets=[{"year_month": "2026-07", "target_amount": Decimal("500000")}],
    )

    assert budget_service.get_budgets_for_month(db, "2026-07") == {food.id: Decimal("500000")}
    assert budget_service.get_budgets_for_month(db, "2026-08") == {}


def test_get_budgets_for_months_matches_single_month_lookup(seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    _set_budget(db, food, "2026-07", "100000", user.id)
    _set_budget(db, food, "2026-08", "120000", user.id)
    _set_budget(db, rent, "2026-08", "800000", user.id)

    months = ["2026-06", "2026-07", "2026-08"]
    batched = budget_service.get_budgets_for_months(db, months)

    assert batched == {m: budget_service.get_budgets_for_month(db, m) for m in months}
    assert batched["2026-06"] == {}


def test_build_category_rows_keeps_inactive_category_with_spending(seeded_db):
    db, food, rent = seeded_db["db"], seeded_db["food"], seeded_db["rent"]
    food.is_active = False
    rent.is_active = False
    db.commit()

    rows = budget_service.build_category_rows(db, actuals={food.id: Decimal("50000")}, budgets={})

    ids = [row["category_id"] for row in rows]
    assert food.id in ids  # 비활성이지만 이번 달 지출이 있다
    assert rent.id not in ids  # 비활성이고 실적·예산 없음


def test_budget_vs_actual_suggested_amount_ignores_months_before_recording_started(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, user, food, "150000", date(2026, 6, 5))

    rows = budget_service.budget_vs_actual(db, year_month_str(date(2026, 7, 15)))
    food_row = next(r for r in rows if r["category_id"] == food.id)

    assert food_row["suggested_amount"] == Decimal("150000")


def test_build_category_rows_refund_only_month_is_not_negative_or_warning(seeded_db):
    """환불만 들어온 달은 실적이 음수다 — 비율을 "-10%"로 내거나, 예산 없는 카테고리를 "주의"로 보지 않는다."""
    db, food, rent = seeded_db["db"], seeded_db["food"], seeded_db["rent"]

    rows = budget_service.build_category_rows(
        db, actuals={food.id: Decimal("-30000"), rent.id: Decimal("-10000")}, budgets={food.id: Decimal("300000")}
    )

    by_id = {row["category_id"]: row for row in rows}
    assert (by_id[food.id]["pct"], by_id[food.id]["status"]) == (0.0, "ok")
    assert (by_id[rent.id]["pct"], by_id[rent.id]["status"]) == (0.0, "ok")  # 예산 없음 + 환불만


def _rollover(db, category, on=True):
    category.budget_rollover = on
    db.commit()


def _food_row(db, food, ym):
    return next(r for r in budget_service.budget_vs_actual(db, ym) if r["category_id"] == food.id)


def test_rollover_adds_what_was_left_last_month(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    _rollover(db, food)
    _set_budget(db, food, "2026-06", "100000", user.id)
    _set_budget(db, food, "2026-07", "100000", user.id)
    make_transaction(db, user, food, "70000", date(2026, 6, 10))
    make_transaction(db, user, food, "110000", date(2026, 7, 5))

    row = _food_row(db, food, "2026-07")
    assert (row["planned_budget"], row["carried"], row["budget"]) == (Decimal("100000"), Decimal("30000"), Decimal("130000"))
    assert abs(row["pct"] - 110000 / 130000 * 100) < 0.01
    assert row["status"] == "ok"  # 이월이 없으면 110% critical


def test_rollover_subtracts_last_months_overspend_and_floors_at_zero(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    _rollover(db, food)
    _set_budget(db, food, "2026-06", "100000", user.id)
    _set_budget(db, food, "2026-07", "100000", user.id)
    make_transaction(db, user, food, "130000", date(2026, 6, 10))
    assert _food_row(db, food, "2026-07")["budget"] == Decimal("70000")

    make_transaction(db, user, food, "100000", date(2026, 6, 20))  # 6월 230,000 — 130,000 넘침
    row = _food_row(db, food, "2026-07")
    assert (row["carried"], row["budget"], row["status"]) == (Decimal("-130000"), Decimal("0"), "ok")
    make_transaction(db, user, food, "1000", date(2026, 7, 1))
    assert _food_row(db, food, "2026-07")["status"] == "critical"  # 상한 0원에서 조금이라도 쓰면 넘친 것


def test_rollover_needs_a_budget_in_both_months_and_only_one_month(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    _rollover(db, food)
    _set_budget(db, food, "2026-07", "100000", user.id)
    row = _food_row(db, food, "2026-07")  # 6월 예산 없음 → 넘길 것 없음
    assert (row["carried"], row["budget"]) == (None, Decimal("100000"))
    assert _food_row(db, food, "2026-08")["carried"] is None  # 8월 예산 없음 → 그 달은 보지 않는다

    _set_budget(db, food, "2026-08", "100000", user.id)
    # 7월에 아무것도 안 썼으니 8월은 +100,000 — 6월→7월 몫(없음)을 다시 얹지 않는다(한 달만)
    assert _food_row(db, food, "2026-08")["budget"] == Decimal("200000")


def test_rollover_crosses_the_year_and_is_off_by_default(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    _set_budget(db, food, "2026-12", "100000", user.id)
    _set_budget(db, food, "2027-01", "100000", user.id)
    make_transaction(db, user, food, "40000", date(2026, 12, 10))
    row = _food_row(db, food, "2027-01")
    assert (row["carried"], row["budget"], row["planned_budget"]) == (None, Decimal("100000"), Decimal("100000"))

    _rollover(db, food)
    assert _food_row(db, food, "2027-01")["budget"] == Decimal("160000")
