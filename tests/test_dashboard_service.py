from datetime import date
from decimal import Decimal

from app.models.category import Category
from app.services import dashboard_service, savings_product_service, transaction_service


def test_build_month_combines_totals_and_streak(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    today = date(2026, 8, 15)
    transaction_service.create_transaction(db, user_id=user.id, category_id=seeded_db["salary"].id, type_="income", amount=Decimal("2000000"), transaction_date=today)
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("500000"), transaction_date=today)

    result = dashboard_service.build(db, year_month="2026-08", today=today)

    assert result["start"] == date(2026, 8, 1)
    assert result["end"] == date(2026, 8, 31)
    assert result["current_ym"] == "2026-08"
    assert Decimal(str(result["totals"]["income"])) == Decimal("2000000")
    assert isinstance(result["insights"], list)
    assert isinstance(result["savings_streak_months"], int)


def test_build_investable_surplus_subtracts_this_months_deposits_without_snapshots(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    today = date(2026, 8, 15)
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("300000"))
    transaction_service.create_transaction(db, user_id=user.id, category_id=seeded_db["salary"].id, type_="income", amount=Decimal("2000000"), transaction_date=today)
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("500000"), transaction_date=today)
    savings_cat = Category(name="저축", type="fixed", color="#000", sort_order=0, is_savings=True)
    db.add(savings_cat)
    db.commit()
    transaction_service.create_transaction(db, user_id=user.id, category_id=savings_cat.id, type_="expense", amount=Decimal("300000"), transaction_date=today, savings_product_id=product.id)

    result = dashboard_service.build(db, year_month="2026-08", today=today)

    assert result["investable_surplus"] == Decimal("1200000")
    assert not any(i.rule_code == "savings_execution" for i in result["insights"])


def test_build_defaults_to_current_month(seeded_db):
    result = dashboard_service.build(seeded_db["db"], today=date(2026, 3, 9))
    assert (result["start"], result["end"]) == (date(2026, 3, 1), date(2026, 3, 31))


def test_retrospective_covers_previous_month_across_year_boundary(seeded_db):
    """1월에 열면 작년 12월 회고 — 이번 달·전전달 거래는 섞이지 않는다."""
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("30000"), transaction_date=date(2025, 12, 10))
    transaction_service.create_transaction(db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("800000"), transaction_date=date(2025, 12, 1))
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("99999"), transaction_date=date(2026, 1, 3))
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("77777"), transaction_date=date(2025, 11, 30))

    r = dashboard_service.build_retrospective(db, date(2026, 1, 5))

    assert (r["year_month"], r["start"], r["end"]) == ("2025-12", date(2025, 12, 1), date(2025, 12, 31))
    assert r["totals"]["expense"] == Decimal("830000")
    assert [row["amount"] for row in r["top_categories"]] == [Decimal("800000"), Decimal("30000")]


def test_retrospective_insights_talk_about_last_month(seeded_db):
    """회고는 지난달을 본다 — 문구가 "이번달"이면 메일·회고 카드가 엉뚱한 달을 말한다."""
    db, user = seeded_db["db"], seeded_db["user"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=seeded_db["salary"].id, type_="income", amount=Decimal("1000000"), transaction_date=date(2026, 6, 10))
    transaction_service.create_transaction(db, user_id=user.id, category_id=seeded_db["food"].id, type_="expense", amount=Decimal("950000"), transaction_date=date(2026, 6, 12))

    r = dashboard_service.build_retrospective(db, date(2026, 7, 2))

    rate = next(i for i in r["insights"] if i.rule_code == "savings_rate")
    assert rate.message.startswith("지난달 저축률")
    assert rate.year_month == "2026-06"


def test_retrospective_limits_top_categories_to_three(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    for key, amount in (("food", "1000"), ("rent", "2000"), ("events", "3000")):
        transaction_service.create_transaction(db, user_id=user.id, category_id=seeded_db[key].id, type_="expense", amount=Decimal(amount), transaction_date=date(2026, 9, 5))
    extra = Category(name="기타", type="variable", color="#999999", sort_order=99)
    db.add(extra)
    db.commit()
    transaction_service.create_transaction(db, user_id=user.id, category_id=extra.id, type_="expense", amount=Decimal("500"), transaction_date=date(2026, 9, 6))

    r = dashboard_service.build_retrospective(db, date(2026, 10, 6))

    assert len(r["breakdown"]) == 4
    assert [row["amount"] for row in r["top_categories"]] == [Decimal("3000"), Decimal("2000"), Decimal("1000")]


def test_retrospective_plan_vs_actual_and_overspent_categories(seeded_db):
    """회고는 지난달 계획 대비 실적과 예산을 가장 많이 넘긴 카테고리(최대 2개, 넘친 금액 순)를 함께 준다."""
    from app.services import cashflow_plan_service

    db, user, food, rent, events = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"], seeded_db["events"]
    ym = "2026-09"
    for cat, budget in ((food, "100000"), (rent, "500000"), (events, "50000")):
        cashflow_plan_service.upsert_item(db, None, cat.type, None, cat.name, Decimal(budget), 0, ym, user.id, category_id=cat.id)
    for cat, spent in ((food, "130000"), (rent, "800000"), (events, "40000")):
        transaction_service.create_transaction(db, user_id=user.id, category_id=cat.id, type_="expense", amount=Decimal(spent), transaction_date=date(2026, 9, 5))

    r = dashboard_service.build_retrospective(db, date(2026, 10, 6))

    assert r["plan_summary"]["variable"]["planned"] == Decimal("100000")
    assert r["plan_summary"]["variable"]["actual"] == Decimal("130000")
    assert [row["category_id"] for row in r["overspent_categories"]] == [rent.id, food.id]  # 30만 > 3만, 경조사비는 안 넘음


def test_retrospective_without_plan_has_no_plan_summary(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"), transaction_date=date(2026, 9, 5))

    r = dashboard_service.build_retrospective(db, date(2026, 10, 6))

    assert r["plan_summary"] is None
    assert r["overspent_categories"] == []


def test_retrospective_top_categories_skip_refund_only_category(seeded_db):
    """양수 카테고리가 3개보다 적어도 환불만 있던 카테고리(순액 음수)를 "많이 쓴 카테고리"에 넣지 않는다."""
    db, user = seeded_db["db"], seeded_db["user"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=seeded_db["food"].id, type_="expense", amount=Decimal("5000"), transaction_date=date(2026, 9, 5))
    transaction_service.create_transaction(db, user_id=user.id, category_id=seeded_db["events"].id, type_="expense", amount=Decimal("-3000"), transaction_date=date(2026, 9, 6))

    r = dashboard_service.build_retrospective(db, date(2026, 10, 6))

    assert [row["amount"] for row in r["top_categories"]] == [Decimal("5000")]
