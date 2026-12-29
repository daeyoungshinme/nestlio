from datetime import date
from decimal import Decimal

from app.services import cashflow_plan_service, goal_service, transaction_service
from app.utils.dates import month_bounds, shift_month, year_month_str


def test_dashboard_month_returns_totals_and_insights(client, seeded_db, frozen_today):
    db, user = seeded_db["db"], seeded_db["user"]
    today = frozen_today
    transaction_service.create_transaction(db, user_id=user.id, category_id=seeded_db["salary"].id, type_="income", amount=Decimal("100000"), transaction_date=today)

    resp = client.get("/api/v1/dashboard", params={"year_month": year_month_str(today)})

    assert resp.status_code == 200
    body = resp.json()
    assert Decimal(body["totals"]["income"]) == Decimal("100000")
    assert isinstance(body["insights"], list)
    # create_transaction() was called without owner_user_id, so it lands in the "공통"
    # (shared) bucket rather than under Spouse 1 - owner_totals always includes both.
    assert body["owner_totals"] == [
        {
            "owner_user_id": str(user.id),
            "display_name": "Spouse 1",
            "income": "0",
            "expense": "0",
            "savings": "0",
            "savings_investment": "0",
        },
        {
            "owner_user_id": None,
            "display_name": "공통",
            "income": "100000.00",
            "expense": "0",
            "savings": "100000.00",
            "savings_investment": "0",
        },
    ]
    assert set(body["surplus_allocation"].keys()) == {"emergency_fund_portion", "investable_portion"}
    assert "category_benchmarks" not in body
    assert "owner_category_breakdown" not in body


def test_dashboard_flags_categories_over_guideline_as_coaching_insight(client, seeded_db, frozen_today):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    food.benchmark_group = "food"
    db.commit()
    today = frozen_today
    transaction_service.create_transaction(db, user_id=user.id, category_id=seeded_db["salary"].id, type_="income", amount=Decimal("1000000"), transaction_date=today)
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("200000"), transaction_date=today)

    resp = client.get("/api/v1/dashboard")

    assert resp.status_code == 200
    rule_codes = [i["rule_code"] for i in resp.json()["insights"]]
    assert "category_benchmark" in rule_codes


def test_dashboard_defaults_to_current_month(client, frozen_today):
    resp = client.get("/api/v1/dashboard")
    assert resp.status_code == 200
    start, end = month_bounds(frozen_today)
    assert (resp.json()["start"], resp.json()["end"]) == (start.isoformat(), end.isoformat())


def test_dashboard_includes_savings_streak_by_default(client):
    resp = client.get("/api/v1/dashboard")
    assert resp.status_code == 200
    body = resp.json()
    assert body["savings_streak_months"] == 0


def test_dashboard_savings_streak_reflects_consecutive_goal_pace_months(client, seeded_db, frozen_today):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    goal_service.create_goal(db, priority=1, name="여행자금", target_age=None, required_amount=Decimal("10000000"), monthly_saving_amount=Decimal("500000"))
    today = frozen_today
    transaction_service.create_transaction(db, user_id=user.id, category_id=seeded_db["salary"].id, type_="income", amount=Decimal("2000000"), transaction_date=today)
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000000"), transaction_date=today)

    resp = client.get("/api/v1/dashboard")

    assert resp.status_code == 200
    assert resp.json()["savings_streak_months"] == 1


def test_dashboard_bootstrap_combines_reference_data(client, seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    goal_service.create_goal(db, priority=1, name="여행자금", target_age=None, required_amount=Decimal("10000000"), monthly_saving_amount=Decimal("500000"))
    client.post(
        "/api/v1/savings-products",
        json={"name": "적금", "current_balance": "1000000", "monthly_saving_amount": "300000"},
    )

    resp = client.get("/api/v1/dashboard/bootstrap")

    assert resp.status_code == 200
    body = resp.json()
    assert body["settings"]["google_connected"] is False
    assert Decimal(body["net_worth"]["current"]["net_worth"]) == Decimal("1000000")
    assert body["goals"][0]["name"] == "여행자금"
    assert body["savings_products"][0]["name"] == "적금"
    assert body["users"][0]["display_name"] == user.display_name
    assert body["failing_jobs"] == []


def test_dashboard_bootstrap_lists_repeatedly_failing_jobs(client):
    from datetime import datetime

    from app.services import job_run_service

    for _ in range(job_run_service.FAILING_AFTER):
        job_run_service.record_failure("weekly-backup", now=datetime(2026, 8, 10, 7, 0), error=RuntimeError())

    assert client.get("/api/v1/dashboard/bootstrap").json()["failing_jobs"] == ["weekly-backup"]


def test_monthly_retrospective_summarizes_previous_completed_month(client, seeded_db, frozen_today):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    prev_start, _ = month_bounds(shift_month(frozen_today, -1))
    transaction_service.create_transaction(db, user_id=user.id, category_id=seeded_db["salary"].id, type_="income", amount=Decimal("50000"), transaction_date=prev_start)
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("20000"), transaction_date=prev_start)

    resp = client.get("/api/v1/dashboard/monthly-retrospective")

    assert resp.status_code == 200
    body = resp.json()
    assert body["year_month"] == year_month_str(prev_start)
    assert Decimal(body["totals"]["income"]) == Decimal("50000")
    assert Decimal(body["totals"]["expense"]) == Decimal("20000")
    assert body["owner_totals"][0]["display_name"] == "Spouse 1"
    assert body["top_categories"][0]["name"] == "식비"


def test_allowance_status_defaults_to_this_month(client, seeded_db, frozen_today):
    from app.services import allowance_service

    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    assert client.get("/api/v1/dashboard/allowance-status").json() == []  # 아무도 용돈을 안 정함

    allowance_service.set_allowances(db, {user.id: Decimal("100000")}, user.id, today=date(2026, 1, 1))
    transaction_service.create_transaction(
        db, user_id=user.id, owner_user_id=user.id, category_id=food.id, type_="expense",
        amount=Decimal("25000"), transaction_date=frozen_today,
    )

    [row] = client.get("/api/v1/dashboard/allowance-status").json()
    assert row["user_id"] == str(user.id)
    assert Decimal(row["spent"]) == Decimal("25000")
    assert row["status"] == "ok"
    assert client.get("/api/v1/dashboard/allowance-status", params={"year_month": "2026-13"}).status_code == 422


def test_dashboard_bootstrap_flags_stalled_jobs(client, seeded_db, frozen_today):
    from datetime import datetime, timedelta

    from app.services import job_run_service

    assert client.get("/api/v1/dashboard/bootstrap").json()["jobs_stale"] is False

    noon = datetime.combine(frozen_today, datetime.min.time()).replace(hour=12)
    job_run_service.record_success(job_run_service.WATCHED_JOB, now=noon - timedelta(days=2))
    seeded_db["db"].expire_all()
    assert client.get("/api/v1/dashboard/bootstrap").json()["jobs_stale"] is True


def test_card_deduction(client, seeded_db, frozen_today):
    url = "/api/v1/dashboard/card-deduction"
    user = seeded_db["user"]
    client.put(
        "/api/v1/settings/card-deduction", json={"items": [{"user_id": str(user.id), "salary": "50000000", "children": 0}]}
    )
    body = client.get(url, params={"year": 2026}).json()
    assert body["rule_registered"] is True
    assert body["as_of"] == frozen_today.isoformat()
    assert Decimal(body["people"][0]["estimate"]["threshold"]) == Decimal("12500000")
    assert client.get(url, params={"year": 99999}).status_code == 422


def test_pension_credit(client, seeded_db, frozen_today):
    user_id = str(seeded_db["user"].id)
    product = client.post(
        "/api/v1/savings-products",
        json={"name": "연금저축", "product_type": "investment", "owner_user_id": user_id, "pension_type": "pension"},
    ).json()
    assert product["pension_type"] == "pension"
    body = client.get("/api/v1/dashboard/pension-credit", params={"year": 2026}).json()
    assert (body["has_products"], body["can_still_pay"]) == (True, True)
    assert Decimal(body["people"][0]["estimate"]["room"]) == Decimal("9000000")
    assert body["people"][0]["estimate"]["refund"] is None
    assert client.get("/api/v1/dashboard/pension-credit", params={"year": 99999}).status_code == 422


def test_housing_deduction(client, seeded_db, frozen_today):
    user_id = str(seeded_db["user"].id)
    product = client.post(
        "/api/v1/savings-products",
        json={"name": "청약", "owner_user_id": user_id, "is_housing_subscription": True},
    ).json()
    assert product["is_housing_subscription"] is True
    loan = client.post("/api/v1/loans", json={"name": "전세대출", "owner_user_id": user_id, "is_jeonse": True}).json()
    assert loan["is_jeonse"] is True
    body = client.get("/api/v1/dashboard/housing-deduction", params={"year": 2026}).json()
    assert (body["has_subscription"], body["has_jeonse"], body["can_still_pay"]) == (True, True, True)
    assert Decimal(body["people"][0]["estimate"]["subscription_room"]) == Decimal("3000000")
    update = {key: loan[key] for key in (
        "name", "monthly_payment", "origination_year_month", "term_months", "interest_rate", "repayment_method")}
    updated = client.put(f"/api/v1/loans/{loan['id']}", json={**update, "is_jeonse": False}).json()
    assert updated["is_jeonse"] is False
    assert client.get("/api/v1/dashboard/housing-deduction", params={"year": 99999}).status_code == 422


def test_medical_credit(client, seeded_db, frozen_today):
    user_id = str(seeded_db["user"].id)
    category = client.post(
        "/api/v1/categories", json={"name": "의료", "type": "variable", "color": "#ef4444", "benchmark_group": "healthcare"}
    ).json()
    client.post(
        "/api/v1/transactions",
        json={"type": "expense", "category_id": category["id"], "amount": "30000", "transaction_date": "2026-07-01",
              "owner_user_id": user_id},
    )
    body = client.get("/api/v1/dashboard/medical-credit", params={"year": 2026}).json()
    assert Decimal(body["people"][0]["own_paid"]) == Decimal("30000")
    assert body["people"][0]["estimate"] is None
    assert body["categories"][0]["category_name"] == "의료"
    assert client.get("/api/v1/dashboard/medical-credit", params={"year": 99999}).status_code == 422


def test_month_outlook(client, seeded_db, frozen_today):
    db, user, salary = seeded_db["db"], seeded_db["user"], seeded_db["salary"]
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=salary.id, type_="income", amount=Decimal("17000"), transaction_date=frozen_today
    )
    body = client.get("/api/v1/dashboard/month-outlook").json()
    assert body["year_month"] == "2026-07"
    assert body["days_left"] == 17
    assert Decimal(body["daily"]) == Decimal("1000")


def test_dashboard_points_to_the_empty_new_year_plan_in_december(client):
    from datetime import date
    from unittest.mock import patch

    with patch("app.routers.dashboard.today_kst", return_value=date(2026, 12, 9)):
        assert client.get("/api/v1/dashboard").json()["plan_year_to_start"] == 2027
    with patch("app.routers.dashboard.today_kst", return_value=date(2026, 6, 9)):
        assert client.get("/api/v1/dashboard").json()["plan_year_to_start"] is None


def test_upcoming_expenses(client, seeded_db, frozen_today):
    db, user, events = seeded_db["db"], seeded_db["user"], seeded_db["events"]
    url = "/api/v1/dashboard/upcoming-expenses"
    assert client.get(url).json()["months"] == []

    transaction_service.create_transaction(
        db, user_id=user.id, category_id=events.id, type_="expense", amount=Decimal("300000"),
        transaction_date=date(2025, 9, 25), description="추석",
    )
    body = client.get(url).json()  # 오늘은 2026-07-15
    [month] = body["months"]
    assert (month["year_month"], month["items"][0]["source"], month["items"][0]["memo"]) == ("2026-09", "last_year", "추석")
    assert Decimal(body["monthly_reserve"]) == 150000



def test_dashboard_last_recorded_on_counts_manual_and_import_but_not_recurring(client, seeded_db):
    from datetime import date, datetime

    from tests.factories import make_transaction

    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    assert client.get("/api/v1/dashboard").json()["last_recorded_on"] is None

    manual = make_transaction(db, user, food, "10000", date(2026, 7, 1))
    imported = make_transaction(db, user, food, "20000", date(2026, 6, 1))
    generated = make_transaction(db, user, food, "30000", date(2026, 7, 14))
    manual.created_at = datetime(2026, 7, 10, 9, 0)
    imported.created_at, imported.source = datetime(2026, 7, 12, 23, 30), "import"
    generated.created_at, generated.source = datetime(2026, 7, 14, 6, 0), "recurring"
    db.commit()

    # 거래 날짜(6월 1일)가 아니라 기록한 날, 반복거래 자동 생성(7월 14일)은 빼고
    assert client.get("/api/v1/dashboard").json()["last_recorded_on"] == "2026-07-12"


def test_low_balance(client, seeded_db, frozen_today):
    from datetime import timedelta

    from app.services import account_service
    from tests.factories import make_transaction

    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    assert client.get("/api/v1/dashboard/low-balance").json() == []
    account = account_service.create_account(db, name="통장", account_type="bank", initial_balance=Decimal("10000"))
    make_transaction(db, user, rent, "30000", frozen_today + timedelta(days=1), account_id=account.id)
    [row] = client.get("/api/v1/dashboard/low-balance").json()
    assert (row["account_name"], Decimal(row["short_by"]), row["short_on"]) == ("통장", Decimal("20000"), "2026-07-16")


def test_month_close_defaults_by_day_and_takes_a_month(client, frozen_today):
    body = client.get("/api/v1/dashboard/month-close").json()
    assert body["year_month"] == frozen_today.strftime("%Y-%m")  # 15일이라 이번 달
    assert [s["key"] for s in body["steps"]] == ["estimated", "duplicates", "balances", "settlement", "next_plan"]
    assert body["remaining"] == 1  # 빈 가구는 다음 달 계획만 남는다

    december = client.get("/api/v1/dashboard/month-close", params={"year_month": "2026-12"}).json()
    assert (december["next_year_month"], december["steps"][-1]["action"]) == ("2027-01", "new_year_wizard")
    assert client.get("/api/v1/dashboard/month-close", params={"year_month": "2026-13"}).status_code == 422


def test_no_spend_defaults_to_this_month_until_yesterday(client, seeded_db, frozen_today):
    """frozen_today = 2026-07-15 — 이번 달은 1~14일, 지난달 같은 기간과 견준다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    for day in (date(2026, 6, 3), date(2026, 7, 2), date(2026, 7, 3)):
        transaction_service.create_transaction(
            db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("9000"), transaction_date=day
        )

    body = client.get("/api/v1/dashboard/no-spend").json()
    assert (body["year_month"], body["count"], body["counted_days"]) == ("2026-07", 12, 14)
    assert "2026-07-02" not in body["days"] and body["days"][0] == "2026-07-01"
    # 6월은 첫 거래 날(3일)부터 14일까지 — 3일은 쓴 날
    assert body["previous"] == {"count": 11, "counted_days": 12}

    past = client.get("/api/v1/dashboard/no-spend", params={"year_month": "2026-06"}).json()
    assert (past["count"], past["counted_days"]) == (27, 28)
    assert client.get("/api/v1/dashboard/no-spend", params={"year_month": "2026-13"}).status_code == 422


def test_week_budget_api(client, seeded_db, frozen_today):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    assert client.get("/api/v1/dashboard/week-budget").json() is None

    ym = frozen_today.strftime("%Y-%m")
    cashflow_plan_service.upsert_item(db, None, "variable", None, "식비", Decimal("310000"), 0, ym, user.id, category_id=food.id)
    body = client.get("/api/v1/dashboard/week-budget").json()

    # 2026-07-15(수) — 7-13 ~ 7-19, 7-13 ~ 7-31은 19일: 310,000 × 7 / 19
    assert body["basis"] == "plan"
    assert (body["week_start"], body["week_end"], body["budget"], body["days_left"]) == (
        "2026-07-13",
        "2026-07-19",
        "114211",
        5,
    )
