"""금액이 매번 다른 반복거래의 예상 금액을 최근 실제 금액 평균으로 바꾸자는 제안."""

from datetime import date
from decimal import Decimal

from app.services import recurring_service, transaction_split_service
from app.services.transaction_split_service import SplitPart
from tests.factories import make_transaction


def _bill(db, user, rent, amount="200000", varies=True):
    return recurring_service.create_recurring(
        db, "관리비", rent.id, Decimal(amount), "monthly", date(2026, 5, 5), user.id, amount_varies=varies
    )


def _paid(db, user, rent, recurring, amount, day, estimated=False):
    return make_transaction(
        db, user, rent, amount, day, recurring_expense_id=recurring.id, source="recurring", amount_estimated=estimated
    )


def test_suggests_the_average_of_the_last_three_confirmed_amounts(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    bill = _bill(db, user, rent)
    _paid(db, user, rent, bill, "100000", date(2026, 4, 5))  # 오래된 것은 빠진다
    _paid(db, user, rent, bill, "180000", date(2026, 5, 5))
    _paid(db, user, rent, bill, "185000", date(2026, 6, 5))
    _paid(db, user, rent, bill, "190001", date(2026, 7, 5))
    _paid(db, user, rent, bill, "200000", date(2026, 8, 5), estimated=True)  # 아직 확인 안 함

    [s] = recurring_service.amount_suggestions(db)

    assert (s["recurring_id"], s["amount"], s["suggested_amount"], s["sample_count"]) == (
        bill.id,
        Decimal("200000"),
        Decimal("185000"),
        3,
    )


def test_needs_two_confirmed_amounts_and_a_real_gap(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    bill = _bill(db, user, rent)
    _paid(db, user, rent, bill, "150000", date(2026, 6, 5))
    assert recurring_service.amount_suggestions(db) == []

    _paid(db, user, rent, bill, "201800", date(2026, 7, 5))  # 평균 175,900 — 2만원 넘게 차이
    assert recurring_service.amount_suggestions(db)[0]["suggested_amount"] == Decimal("175900")

    recurring_service.update_recurring(db, bill.id, amount=Decimal("175500"))  # 1,000원 안쪽이면 제안 없음
    assert recurring_service.amount_suggestions(db) == []


def test_skips_fixed_or_inactive_recurring_and_split_or_refunded_rows(seeded_db):
    db, user, rent, food = seeded_db["db"], seeded_db["user"], seeded_db["rent"], seeded_db["food"]
    fixed = _bill(db, user, rent, varies=False)
    _paid(db, user, rent, fixed, "150000", date(2026, 6, 5))
    _paid(db, user, rent, fixed, "150000", date(2026, 7, 5))

    bill = _bill(db, user, rent)
    split = _paid(db, user, rent, bill, "150000", date(2026, 6, 5))
    transaction_split_service.split(
        db, split.id, expected_amount=Decimal("150000"), parts=[SplitPart(category_id=food.id, amount=Decimal("20000"))]
    )
    _paid(db, user, rent, bill, "150000", date(2026, 7, 5))
    assert recurring_service.amount_suggestions(db) == []  # 나눈 거래는 빠져 한 건뿐

    _paid(db, user, rent, bill, "150000", date(2026, 8, 5))
    assert len(recurring_service.amount_suggestions(db)) == 1
    recurring_service.deactivate_recurring(db, bill.id)
    assert recurring_service.amount_suggestions(db) == []


def test_amount_suggestions_api(client, seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    bill = _bill(db, user, rent)
    _paid(db, user, rent, bill, "180000", date(2026, 6, 5))
    _paid(db, user, rent, bill, "190000", date(2026, 7, 5))

    resp = client.get("/api/v1/recurring/amount-suggestions")

    assert resp.status_code == 200
    assert resp.json() == [
        {"recurring_id": bill.id, "name": "관리비", "amount": "200000.00", "suggested_amount": "185000", "sample_count": 2}
    ]
