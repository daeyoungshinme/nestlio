"""이번 달 앞으로 쓸 수 있는 돈(month_outlook_service) — 순수 계산, 남은 반복 회차, DB 집계."""

from datetime import date
from decimal import Decimal

import pytest

from app.models.category import Category
from app.services import (
    annual_plan_service,
    cashflow_plan_service,
    month_outlook_service,
    recurring_service,
    savings_product_service,
    transaction_refund_service,
    transaction_service,
)
from app.services.month_outlook_service import Upcoming
from tests.factories import make_transaction

TODAY = date(2026, 8, 22)  # 오늘 포함 10일 남음


def _compute(upcoming=None, **overrides):
    values = {
        "income_plan": 5000, "income_actual": 0, "spent": 0, "fixed_plan": 0, "fixed_actual": 0,
        "savings_plan": 0, "savings_plan_actual": 0, "saved": 0, "irregular": 0, "days_left": 10, **overrides,
    }
    days_left = values.pop("days_left")
    amounts = {k: Decimal(v) for k, v in values.items()}
    return month_outlook_service.compute(**amounts, days_left=days_left, upcoming=upcoming or Upcoming())


def test_compute_subtracts_everything_once():
    result = _compute(
        Upcoming(fixed=Decimal(300), flexible=Decimal(50), savings_planned=Decimal(200), savings_other=Decimal(30)),
        spent=1500, fixed_plan=1000, fixed_actual=600, savings_plan=800, savings_plan_actual=500, saved=520, irregular=70,
    )
    assert result.remaining_fixed == 400  # 계획 잔여 400 > 반복거래 300
    assert result.remaining_savings == 330  # max(300, 200) + 계획 밖 30
    assert result.available == 5000 - 1500 - 520 - 400 - 50 - 70 - 330
    assert result.daily == 213


@pytest.mark.parametrize(
    ("plan", "actual", "upcoming", "expected"),
    [(5000, 1000, 3000, 5000), (5000, 3000, 3000, 6000), (0, 0, 0, 0)],
)
def test_expected_income_is_larger_of_plan_and_actual_plus_upcoming(plan, actual, upcoming, expected):
    result = _compute(Upcoming(income=Decimal(upcoming)), income_plan=plan, income_actual=actual)
    assert result.expected_income == expected


def test_overspent_fixed_or_savings_does_not_add_money_back():
    result = _compute(fixed_plan=100, fixed_actual=300, savings_plan=100, savings_plan_actual=300)
    assert (result.remaining_fixed, result.remaining_savings) == (0, 0)


def test_daily_amount_rounds_down_so_it_never_exceeds_what_is_left():
    result = _compute(income_plan=1000, days_left=3)  # 333.33…
    assert result.daily == 333
    assert result.daily * 3 <= result.available
    assert _compute(income_plan=2000, days_left=3).daily == 666  # 666.67 — 반올림이면 667 × 3 = 2001원으로 넘친다


def test_shortfall_has_no_daily_amount():
    result = _compute(spent=6000)
    assert result.available == -1000
    assert result.daily is None


def _recurring(db, user, category, amount, start, **kw):
    kw.setdefault("frequency", "monthly")
    return recurring_service.create_recurring(
        db, name="반복", category_id=category.id, amount=Decimal(amount), start_date=start, created_by=user.id, **kw
    )


def test_occurrences_until_counts_every_date_and_stops_at_end_date(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    weekly = _recurring(db, user, food, "10", date(2026, 8, 3), frequency="weekly")
    assert recurring_service.occurrences_until(weekly, date(2026, 8, 31)) == [
        date(2026, 8, d) for d in (3, 10, 17, 24, 31)
    ]
    weekly.end_date = date(2026, 8, 17)
    assert recurring_service.occurrences_until(weekly, date(2026, 8, 31))[-1] == date(2026, 8, 17)
    twice = _recurring(db, user, food, "10", date(2026, 8, 1), days_of_month=[5, 25])
    assert recurring_service.occurrences_until(twice, date(2026, 8, 31)) == [date(2026, 8, 5), date(2026, 8, 25)]


def test_pending_occurrences_skips_generated_inactive_and_previous_month(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    start, end = date(2026, 8, 1), date(2026, 8, 31)
    weekly = _recurring(db, user, food, "10", date(2026, 7, 27), frequency="weekly")  # 7/27은 지난달 몫
    make_transaction(db, user, food, "10", date(2026, 8, 10), recurring_expense_id=weekly.id)
    stopped = _recurring(db, user, food, "10", date(2026, 8, 25))
    recurring_service.deactivate_recurring(db, stopped.id)
    _recurring(db, user, food, "10", date(2026, 9, 1))

    [(recurring, dates)] = recurring_service.pending_occurrences(db, start, end)

    assert recurring.id == weekly.id
    assert dates == [date(2026, 8, d) for d in (3, 17, 24, 31)]


def test_build_combines_plan_actuals_and_recurring(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    food, rent, salary = seeded_db["food"], seeded_db["rent"], seeded_db["salary"]
    saving = Category(name="저축", type="fixed", is_savings=True)
    db.add(saving)
    db.commit()
    deposit = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("500"))
    emergency = savings_product_service.create_product(db, "비상금", Decimal("0"), Decimal("0"), "emergency_fund")
    for section, name, amount in (("income", "급여", "5000"), ("fixed", "월세", "1000")):
        cashflow_plan_service.upsert_item(db, None, section, None, name, Decimal(amount), 0, "2026-08", user.id)

    make_transaction(db, user, salary, "3000", date(2026, 8, 1), type_="income")
    make_transaction(db, user, food, "400", date(2026, 8, 5))
    make_transaction(db, user, food, "50", date(2026, 8, 30))  # 미리 적은 이번 달 거래도 정해진 돈
    make_transaction(db, user, food, "9999", date(2026, 7, 31))
    make_transaction(db, user, saving, "200", date(2026, 8, 5), savings_product_id=deposit.id)
    make_transaction(db, user, saving, "100", date(2026, 8, 5))  # 상품 없이 적은 저축 → 계획을 채운 것으로
    make_transaction(db, user, saving, "70", date(2026, 8, 5), savings_product_id=emergency.id)  # 계획 밖
    _recurring(db, user, rent, "1000", date(2026, 8, 25))
    _recurring(db, user, food, "10", date(2026, 8, 24), frequency="weekly")  # 24·31일
    _recurring(db, user, salary, "1000", date(2026, 8, 25), type_="income")
    _recurring(db, user, saving, "30", date(2026, 8, 28), savings_product_id=emergency.id)

    result = month_outlook_service.build(db, TODAY)

    assert result["year_month"] == "2026-08"
    assert result["expected_income"] == 5000
    assert result["spent"] == 450
    assert result["saved"] == 370
    assert result["remaining_fixed"] == 1000  # 계획 월세와 반복 월세를 두 번 빼지 않는다
    assert result["remaining_flexible"] == 20
    assert result["remaining_savings"] == 230  # 500 - 300 + 비상금 반복 30
    assert result["available"] == 5000 - 450 - 370 - 1000 - 20 - 230
    assert result["days_left"] == 10
    assert result["daily"] == 293


def test_build_fixed_refund_adds_back_to_available(seeded_db):
    """고정비 환불(보험료 환급 등)은 쓸 수 있는 돈을 늘린다 — 고정비 실적을 순액으로 보면 환불만큼 "아직 낼 고정비"가
    다시 생겨 효과가 0이 된다."""
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    for section, name, amount in (("income", "급여", "5000"), ("fixed", "보험", "1000")):
        cashflow_plan_service.upsert_item(db, None, section, None, name, Decimal(amount), 0, "2026-08", user.id)
    paid = make_transaction(db, user, rent, "1000", date(2026, 8, 3))
    transaction_refund_service.create_refund(
        db, paid.id, user_id=user.id, amount=Decimal("300"), transaction_date=date(2026, 8, 10)
    )

    result = month_outlook_service.build(db, TODAY)

    assert (result["spent"], result["remaining_fixed"]) == (700, 0)
    assert result["available"] == 5000 - 700


def test_build_on_last_day_of_month_divides_by_one(seeded_db):
    result = month_outlook_service.build(seeded_db["db"], date(2026, 8, 31))
    assert (result["days_left"], result["expected_income"], result["daily"]) == (1, 0, 0)


def test_build_counts_deactivated_plan_product_deposits_as_plan(seeded_db):
    """이번 달 납입한 적금을 비활성화해도 그 납입은 계획 밖(비상금·부동산)이 아니다 — 상품 없이 적은 저축처럼 남은
    계획(다른 적금)을 채운 것으로 본다. 계획 밖으로 빼면 이미 넣은 돈만큼 남은 저축이 부풀어 쓸 수 있는 돈이 준다."""
    db, user = seeded_db["db"], seeded_db["user"]
    saving = Category(name="저축", type="fixed", is_savings=True)
    db.add(saving)
    db.commit()
    savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("500"))
    closed = savings_product_service.create_product(db, "해지한 적금", Decimal("0"), Decimal("300"))
    make_transaction(db, user, saving, "200", date(2026, 8, 5), savings_product_id=closed.id)
    savings_product_service.deactivate_product(db, closed.id)

    result = month_outlook_service.build(db, TODAY)

    assert result["saved"] == 200
    assert result["remaining_savings"] == 300  # 계획 500(남은 적금) - 채운 200


def test_pending_occurrences_not_double_counted_after_moving_generated_transaction(seeded_db):
    """자동 기록된 회차의 날짜를 고쳐도 그 회차를 남은 돈에서 또 빼지 않는다(남은 회차는 다음 기한부터 센다)."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    weekly = _recurring(db, user, food, "10", date(2026, 8, 3), frequency="weekly")
    [tx] = recurring_service.generate_due_transactions(db, today=date(2026, 8, 3))
    transaction_service.update_transaction(db, tx.id, transaction_date=date(2026, 8, 12))

    [(recurring, dates)] = recurring_service.pending_occurrences(db, date(2026, 8, 1), date(2026, 8, 31))

    assert recurring.id == weekly.id
    assert dates == [date(2026, 8, d) for d in (10, 17, 24, 31)]


@pytest.mark.parametrize(
    ("planned", "paid", "pending", "expected"),
    [
        ({}, {}, {}, 0),
        ({1: 500}, {}, {}, 500),
        ({1: 500}, {1: 200}, {}, 300),
        ({1: 500}, {1: 700}, {}, 0),
        ({1: 500}, {2: 400}, {}, 500),  # 다른 카테고리에 쓴 돈은 이 계획을 채우지 않는다
        ({1: 500}, {}, {1: 500}, 500),  # 계획과 반복거래는 같은 돈
        ({1: 500}, {}, {2: 300}, 800),
        ({None: 500}, {2: 400}, {}, 100),  # 카테고리 없는 계획은 나머지 전체와 견준다
        ({None: 500, 1: 100}, {1: 900}, {3: 600}, 600),
        ({}, {1: 100}, {1: 40}, 40),
    ],
)
def test_remaining_irregular(planned, paid, pending, expected):
    amounts = [{k: Decimal(v) for k, v in values.items()} for values in (planned, paid, pending)]
    assert month_outlook_service.remaining_irregular(*amounts) == expected


def _plan_irregular(db, user, name, months, amount, category=None):
    annual_plan_service.upsert_item(
        db, None, 2026, "irregular", None, name, category.id if category else None, 0, user.id, "2026-01", "2026-12",
        [{"year_month": f"2026-{m:02d}", "target_amount": Decimal(amount)} for m in months],
    )


def test_build_reserves_planned_lump_sum_until_paid(seeded_db):
    db, user, events = seeded_db["db"], seeded_db["user"], seeded_db["events"]
    cashflow_plan_service.upsert_item(db, None, "income", None, "급여", Decimal("5000"), 0, "2026-08", user.id)
    _plan_irregular(db, user, "명절비", [2, 8], "700", events)
    _plan_irregular(db, user, "매달 경조사 예산", range(1, 13), "60")  # 나눠 잡은 예산은 변동비 예산처럼 빼지 않는다

    before = month_outlook_service.build(db, TODAY)
    assert (before["remaining_irregular"], before["available"]) == (700, 4300)

    paid = make_transaction(db, user, events, "650", date(2026, 8, 20))
    after = month_outlook_service.build(db, TODAY)
    assert (after["spent"], after["remaining_irregular"], after["available"]) == (650, 50, 4300)

    transaction_refund_service.create_refund(
        db, paid.id, user_id=user.id, amount=Decimal("100"), transaction_date=date(2026, 8, 21)
    )
    assert month_outlook_service.build(db, TODAY)["available"] == 4400  # 돌려받은 돈은 쓸 수 있는 돈


def test_build_counts_yearly_payment_once_with_its_plan(seeded_db):
    """1년에 한 번 내는 보험료 — 고정비 카테고리의 반복거래이면서 비정기 계획에도 있으면 한 번만 뺀다. 카테고리를 안 고른
    계획은 같은 이름의 반복거래와 같은 돈으로 본다."""
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    _plan_irregular(db, user, "자동차보험", [8], "700")
    recurring = recurring_service.create_recurring(
        db, "자동차보험", rent.id, Decimal("720"), "yearly", date(2026, 8, 25), user.id
    )
    result = month_outlook_service.build(db, TODAY)
    assert (result["remaining_fixed"], result["remaining_irregular"]) == (0, 720)

    recurring_service.generate_due_transactions(db, today=date(2026, 8, 25))
    assert recurring.next_due_date.year == 2027
    result = month_outlook_service.build(db, date(2026, 8, 26))
    assert (result["spent"], result["remaining_fixed"], result["remaining_irregular"]) == (720, 0, 0)
