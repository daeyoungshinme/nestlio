"""말이 안 되는 숫자(음수 이자율·음수 알림 일수·0세 목표)를 저장 전에 422로 막는다 — 저장되면 화면이 "이자율을 넣어
주세요"·"-3세까지"처럼 엉뚱하게 보인다. 대출기간·거치 기간은 tests/api/test_loans_api.py."""

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.financial_goal import FinancialGoalCreateIn
from app.schemas.loan import LoanCreateIn
from app.schemas.recurring import RecurringCreateIn, RecurringUpdateIn


@pytest.mark.parametrize("rate", ["-1", "100", "999"])
def test_loan_interest_rate_must_be_0_to_under_100(rate):
    with pytest.raises(ValidationError):
        LoanCreateIn(name="대출", interest_rate=Decimal(rate))


def test_loan_interest_rate_accepts_normal_values():
    assert LoanCreateIn(name="대출", interest_rate=Decimal("0")).interest_rate == 0
    assert LoanCreateIn(name="대출", interest_rate=Decimal("4.35")).interest_rate == Decimal("4.35")


def _recurring(**overrides):
    return {
        "name": "월세",
        "category_id": 1,
        "amount": "500000",
        "frequency": "monthly",
        "days_of_month": [25],
        "start_date": date(2026, 7, 1),
        **overrides,
    }


@pytest.mark.parametrize("days", [-1, 366])
def test_recurring_reminder_days_out_of_range(days):
    with pytest.raises(ValidationError):
        RecurringCreateIn(**_recurring(reminder_days_before=days))
    with pytest.raises(ValidationError):
        RecurringUpdateIn(reminder_days_before=days)


def test_recurring_reminder_days_keeps_old_large_values_editable():
    # 알림은 31일까지만 보지만, 예전에 더 크게 저장한 값도 다른 칸을 고칠 때 막히지 않게 받는다.
    assert RecurringCreateIn(**_recurring(reminder_days_before=0)).reminder_days_before == 0
    assert RecurringUpdateIn(reminder_days_before=60).reminder_days_before == 60


@pytest.mark.parametrize("age", [0, -3, 121])
def test_goal_target_age_out_of_range(age):
    with pytest.raises(ValidationError):
        FinancialGoalCreateIn(name="노후", target_age=age)


def test_goal_target_age_accepts_normal_values():
    assert FinancialGoalCreateIn(name="노후", target_age=60).target_age == 60
