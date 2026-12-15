"""지난달 같은 날까지와 견준 이번 달 생활비."""

from datetime import date
from decimal import Decimal

from app.models.category import Category
from app.services import month_pace_service, transaction_refund_service
from tests.factories import make_transaction


def test_same_day_last_month_clamps_to_the_shorter_month():
    assert month_pace_service.same_day_last_month(date(2026, 3, 31)) == date(2026, 2, 28)
    assert month_pace_service.same_day_last_month(date(2026, 1, 15)) == date(2025, 12, 15)


def test_compares_variable_spending_up_to_the_same_day(seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    cafe = Category(name="카페", type="variable", color="#000000", sort_order=5)
    db.add(cafe)
    db.commit()
    make_transaction(db, user, food, "100000", date(2026, 7, 10))
    make_transaction(db, user, food, "999999", date(2026, 7, 16))  # 지난달 같은 날 뒤 — 빠진다
    make_transaction(db, user, cafe, "20000", date(2026, 7, 3))
    make_transaction(db, user, rent, "500000", date(2026, 7, 1))  # 고정비는 보지 않는다
    make_transaction(db, user, food, "160000", date(2026, 8, 12))
    make_transaction(db, user, cafe, "25000", date(2026, 8, 2))
    refund_src = make_transaction(db, user, food, "30000", date(2026, 8, 5))
    transaction_refund_service.create_refund(
        db, refund_src.id, user_id=user.id, amount=Decimal("10000"), transaction_date=date(2026, 8, 6)
    )
    make_transaction(db, user, food, "70000", date(2026, 8, 20))  # 미리 적은 미래 거래 — 빠진다

    result = month_pace_service.build(db, date(2026, 8, 15))

    assert (result["day"], result["last_day"], result["year_month"]) == (15, 15, "2026-08")
    assert (result["this_total"], result["last_total"], result["diff"]) == (
        Decimal("205000"),
        Decimal("120000"),
        Decimal("85000"),
    )
    assert [(r["name"], r["diff"]) for r in result["increases"]] == [("식비", Decimal("80000"))]  # 카페 +5천은 작아서 뺀다


def test_none_early_in_the_month_or_without_last_month(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, user, food, "10000", date(2026, 8, 1))
    assert month_pace_service.build(db, date(2026, 8, 15)) is None  # 지난달 기록 없음
    make_transaction(db, user, food, "10000", date(2026, 7, 1))
    assert month_pace_service.build(db, date(2026, 8, 2)) is None  # 월초 이틀
    assert month_pace_service.build(db, date(2026, 8, 3))["diff"] == Decimal("0")


def test_month_pace_api(client, seeded_db, frozen_today):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, user, food, "10000", frozen_today.replace(month=frozen_today.month - 1, day=1))
    make_transaction(db, user, food, "40000", frozen_today.replace(day=1))

    resp = client.get("/api/v1/dashboard/month-pace")

    assert resp.status_code == 200
    body = resp.json()
    assert (body["this_total"], body["last_total"], body["increases"][0]["name"]) == ("40000.00", "10000.00", "식비")
