from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models.card import Card
from app.services import account_service, balance_forecast_service, recurring_service
from app.services.balance_forecast_service import Flow, compute
from tests.factories import make_transaction

D = Decimal
TODAY = date(2026, 7, 15)


def test_compute_takes_same_day_income_first_and_reports_the_deepest_shortage():
    flows = [
        Flow(date(2026, 7, 20), "월세", D("-700000")),
        Flow(date(2026, 7, 20), "월급", D("300000")),
        Flow(date(2026, 7, 18), "보험", D("-100000")),
    ]
    assert compute(D("500000"), flows) is None  # 딱 0원이면 모자란 게 아니다

    short = compute(D("450000"), [*flows, Flow(date(2026, 7, 21), "통신비", D("-50000"))])
    assert (short["short_on"], short["short_by"]) == (date(2026, 7, 20), D("100000"))
    assert (short["outgoing_total"], short["outgoing_count"]) == (D("850000"), 3)
    assert short["largest_outgoing_name"] == "월세"


def test_compute_skips_accounts_already_at_or_below_zero():
    flows = [Flow(date(2026, 7, 16), "월세", D("-1"))]
    assert compute(D("0"), flows) is None
    assert compute(D("-500000"), flows) is None


@pytest.fixture
def household(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    account = account_service.create_account(db, name="생활비 통장", account_type="bank", initial_balance=D("500000"))

    def recurring(due: date, amount="700000", **kw):
        return recurring_service.create_recurring(
            db,
            name="월세",
            category_id=rent.id,
            amount=D(amount),
            frequency="monthly",
            start_date=due,
            created_by=user.id,
            **kw,
        )

    return db, user, rent, account, recurring


def test_build_flags_the_account_within_a_week_only(household):
    db, _, _, account, recurring = household
    recurring(TODAY + timedelta(days=7), account_id=account.id)
    assert balance_forecast_service.build(db, TODAY - timedelta(days=1)) == []

    [row] = balance_forecast_service.build(db, TODAY)
    assert (row["account_id"], row["balance"], row["short_by"]) == (account.id, D("500000"), D("200000"))
    assert row["short_on"] == date(2026, 7, 22)


def test_build_does_not_count_a_future_transaction_twice(household):
    db, user, rent, account, _ = household
    make_transaction(db, user, rent, "400000", TODAY + timedelta(days=2), account_id=account.id)
    assert balance_forecast_service.build(db, TODAY) == []

    # 잔액(50만)은 오늘 기준 — 미리 적은 40만을 뺀 10만이 아니다
    make_transaction(db, user, rent, "150000", TODAY + timedelta(days=3), account_id=account.id, description="수리비")
    [row] = balance_forecast_service.build(db, TODAY)
    assert (row["balance"], row["short_by"], row["short_on"]) == (D("500000"), D("50000"), date(2026, 7, 18))


def test_build_ignores_credit_cards_but_follows_debit_cards(household):
    db, _, _, account, recurring = household
    card = Card(name="카드", card_type="credit", payment_account_id=account.id)
    db.add(card)
    db.commit()
    recurring(TODAY + timedelta(days=1), card_id=card.id)
    assert balance_forecast_service.build(db, TODAY) == []

    card.card_type = "debit"
    db.commit()
    assert [r["account_id"] for r in balance_forecast_service.build(db, TODAY)] == [account.id]
