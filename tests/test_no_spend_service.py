"""무지출 데이(no_spend_service) — 생활비(변동·비정기)를 안 쓴 날, 이번 달은 어제까지, 첫 거래 전 날 제외."""

from datetime import date

from app.models.category import Category
from app.services import no_spend_service, transaction_refund_service
from tests.factories import make_transaction


def _savings_category(db):
    category = Category(name="저축/투자", type="fixed", color="#10b981", sort_order=9, is_savings=True)
    db.add(category)
    db.commit()
    return category


def test_compute_lists_days_without_spending():
    spent = {date(2026, 8, 2), date(2026, 8, 4)}
    assert no_spend_service.compute(spent, date(2026, 8, 1), date(2026, 8, 5)) == [
        date(2026, 8, 1),
        date(2026, 8, 3),
        date(2026, 8, 5),
    ]
    assert no_spend_service.compute(set(), date(2026, 8, 5), date(2026, 8, 4)) == []


def test_fixed_costs_savings_and_refunds_do_not_break_a_no_spend_day(seeded_db):
    db, user, food, rent, events = (seeded_db[k] for k in ("db", "user", "food", "rent", "events"))
    savings = _savings_category(db)
    make_transaction(db, user, food, "8000", date(2026, 7, 31))  # 지난달 — 첫 거래
    make_transaction(db, user, rent, "700000", date(2026, 8, 1))  # 고정비 — 무지출 그대로
    make_transaction(db, user, savings, "300000", date(2026, 8, 2))  # 저축 — 무지출 그대로
    lunch = make_transaction(db, user, food, "12000", date(2026, 8, 3))  # 생활비 — 쓴 날
    make_transaction(db, user, events, "50000", date(2026, 8, 4))  # 비정기 — 쓴 날
    transaction_refund_service.create_refund(db, lunch.id, user_id=user.id, amount=lunch.amount, transaction_date=date(2026, 8, 5))

    result = no_spend_service.build(db, "2026-08", today=date(2026, 8, 7))
    # 1~6일(어제까지) 중 3·4일만 쓴 날 — 환불만 있는 5일은 무지출
    assert result["days"] == [date(2026, 8, 1), date(2026, 8, 2), date(2026, 8, 5), date(2026, 8, 6)]
    assert (result["count"], result["counted_days"]) == (4, 6)


def test_days_before_the_first_transaction_are_not_counted(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, user, food, "5000", date(2026, 8, 10))  # 이 날 가계부를 쓰기 시작

    result = no_spend_service.build(db, "2026-08", today=date(2026, 8, 14))
    assert result["days"] == [date(2026, 8, 11), date(2026, 8, 12), date(2026, 8, 13)]
    assert result["counted_days"] == 4
    assert result["previous"] is None  # 지난달은 쓰기 전이다


def test_previous_month_compares_the_same_span(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, user, food, "5000", date(2026, 6, 20))
    make_transaction(db, user, food, "5000", date(2026, 7, 1))
    make_transaction(db, user, food, "5000", date(2026, 7, 2))
    make_transaction(db, user, food, "5000", date(2026, 7, 9))  # 이번 달 어제까지(1~4일)와 견주므로 빠진다
    make_transaction(db, user, food, "5000", date(2026, 8, 2))

    result = no_spend_service.build(db, "2026-08", today=date(2026, 8, 5))
    assert (result["count"], result["counted_days"]) == (3, 4)
    assert result["previous"] == {"count": 2, "counted_days": 4}  # 7월 1~4일 중 3·4일


def test_short_previous_month_stops_at_its_last_day(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, user, food, "5000", date(2026, 1, 15))
    result = no_spend_service.build(db, "2026-03", today=date(2026, 3, 31))
    assert result["counted_days"] == 30
    assert result["previous"] == {"count": 28, "counted_days": 28}  # 2월은 말일까지


def test_past_month_counts_to_its_end_and_crosses_year(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, user, food, "5000", date(2025, 12, 31))
    make_transaction(db, user, food, "5000", date(2026, 1, 1))

    result = no_spend_service.build(db, "2026-01", today=date(2026, 3, 1))
    assert (result["count"], result["counted_days"]) == (30, 31)
    assert result["previous"] == {"count": 0, "counted_days": 1}  # 2025-12는 첫 거래 날(31일)부터


def test_first_of_month_and_future_month_are_empty(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, user, food, "5000", date(2026, 6, 1))
    empty = {"year_month": "2026-08", "days": [], "count": 0, "counted_days": 0, "previous": None}
    assert no_spend_service.build(db, "2026-08", today=date(2026, 8, 1)) == empty
    assert no_spend_service.build(db, "2026-08", today=date(2026, 7, 20)) == empty


def test_empty_household_has_nothing_to_count(seeded_db):
    result = no_spend_service.build(seeded_db["db"], "2026-08", today=date(2026, 8, 10))
    assert (result["days"], result["counted_days"], result["previous"]) == ([], 0, None)
