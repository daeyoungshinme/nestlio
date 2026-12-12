"""대출 상환 전망 — 상환방식별 계산과 계산할 수 없는 이유."""

from datetime import date
from decimal import Decimal

import pytest

from app.models.loan import Loan
from app.services.loan_projection_service import annuity_payment, project

D = Decimal
TODAY = date(2026, 12, 12)


def _loan(**kw):
    defaults = {
        "id": 1,
        "name": "대출",
        "balance": D("12000000"),
        "monthly_payment": D("0"),
        "origination_year_month": "2026-12",
        "term_months": 12,
        "interest_rate": D("6"),
        "repayment_method": "equal_payment",
    }
    return Loan(**{**defaults, **kw})


def test_annuity_matches_published_formula():
    # 3억 원, 연 4%, 360개월 → 월 1,432,246원
    assert annuity_payment(D("300000000"), D("4") / 100 / 12, 360) == D("1432246")
    assert annuity_payment(D("12000000"), D("0"), 12) == D("1000000")


def test_equal_payment_without_amount_uses_remaining_term():
    result = project(_loan(), TODAY)
    # 월 0.5% 12회: 월 납입 1,032,797원, 총이자 = 1,032,797 × 12 − 12,000,000 ≈ 393,566원
    assert (result["next_interest"], result["next_principal"]) == (D("60000"), D("972797"))
    assert result["base"]["months"] == 12
    assert result["base"]["payoff_month"] == "2027-12"
    assert abs(result["base"]["total_interest"] - D("393566")) <= 12
    assert result["base"]["balloon"] == 0
    assert "with_extra" not in result


def test_equal_principal_interest_shrinks_each_month():
    # 원금 100만원씩, 이자 = 월 0.5% × (12+11+…+1)백만원 = 390,000원
    base = project(_loan(repayment_method="equal_principal"), TODAY)["base"]
    assert (base["months"], base["total_interest"], base["balloon"]) == (12, D("390000"), D("0"))


def test_bullet_pays_interest_then_whole_principal():
    result = project(_loan(repayment_method="bullet"), TODAY, D("1000000"))
    assert (result["next_interest"], result["next_principal"]) == (D("60000"), D("0"))
    assert (result["base"]["total_interest"], result["base"]["balloon"]) == (D("720000"), D("12000000"))
    # 매달 100만원씩 원금을 줄이면 원금균등과 같아진다
    assert result["with_extra"]["interest_saved"] == D("330000")
    assert (result["with_extra"]["months_saved"], result["with_extra"]["balloon"]) == (0, D("0"))


def test_extra_payment_shortens_loan():
    loan = _loan(balance=D("100000000"), monthly_payment=D("1000000"), origination_year_month=None, term_months=None)
    result = project(loan, TODAY, D("500000"))
    base, extra = result["base"], result["with_extra"]
    assert base["months"] == 139  # -ln(1 - 1억×0.5%/100만) / ln(1.005) = 138.98
    assert extra["months"] == 82  # 같은 식, 월 150만원 = 81.3
    assert extra["months_saved"] == 57
    assert extra["interest_saved"] == base["total_interest"] - extra["total_interest"] > 0


def test_payment_that_cannot_clear_by_maturity_leaves_balloon():
    base = project(_loan(monthly_payment=D("500000")), TODAY)["base"]
    assert base["months"] == 12
    assert D("6500000") < base["balloon"] < D("7000000")


def test_zero_interest_rate():
    base = project(_loan(interest_rate=D("0"), monthly_payment=D("1000000")), TODAY)["base"]
    assert (base["months"], base["total_interest"]) == (12, D("0"))


@pytest.mark.parametrize("method", ["other", None])
def test_other_methods_use_entered_payment(method):
    loan = _loan(repayment_method=method, monthly_payment=D("1000000"), origination_year_month=None, term_months=None)
    assert project(loan, TODAY)["base"]["months"] == 13
    assert project(_loan(repayment_method=method), TODAY)["missing_fields"] == ["monthly_payment"]


@pytest.mark.parametrize(
    "changes,reason,missing",
    [
        ({"balance": D("0")}, "paid_off", []),
        ({"repayment_method": "grace_period"}, "missing_fields", ["grace_months"]),
        ({"repayment_method": "grace_period", "grace_months": 12}, "missing_fields", ["grace_months"]),
        ({"interest_rate": None}, "missing_fields", ["interest_rate"]),
        ({"interest_rate": D("-1")}, "missing_fields", ["interest_rate"]),
        ({"term_months": None}, "missing_fields", ["monthly_payment"]),
        (
            {"repayment_method": "bullet", "origination_year_month": None, "term_months": None, "interest_rate": None},
            "missing_fields",
            ["interest_rate", "origination_year_month", "term_months"],
        ),
        ({"repayment_method": "equal_principal", "origination_year_month": None}, "missing_fields", ["origination_year_month"]),
        ({"repayment_method": "bullet", "term_months": 0}, "missing_fields", ["term_months"]),
        ({"repayment_method": "bullet", "term_months": 2**31 - 1}, "missing_fields", ["term_months"]),
        ({"origination_year_month": "2025-12"}, "matured", []),
        ({"monthly_payment": D("60000")}, "payment_too_small", []),  # 이자와 같은 납입액
        (
            {"monthly_payment": D("60001"), "origination_year_month": None, "term_months": None},
            "payment_too_small",
            [],
        ),
    ],
)
def test_unavailable_reasons(changes, reason, missing):
    result = project(_loan(**changes), TODAY, D("100000"))
    assert (result["unavailable_reason"], result["missing_fields"]) == (reason, missing)
    assert "base" not in result


def test_grace_period_pays_interest_only_then_amortizes():
    result = project(_loan(repayment_method="grace_period", term_months=24, grace_months=12), TODAY)
    assert (result["next_interest"], result["next_principal"]) == (D("60000"), D("0"))
    assert result["payment_after_grace"] == D("1032797")
    assert result["base"]["months"] == 24
    assert result["base"]["balloon"] == 0
    # 거치 12회 이자 720,000 + 원리금균등 12회 이자(거치 없는 12개월 대출과 같다)
    amortized = project(_loan(), TODAY)["base"]["total_interest"]
    assert result["base"]["total_interest"] == D("720000") + amortized


def test_grace_already_over_is_plain_equal_payment():
    loan = _loan(repayment_method="grace_period", origination_year_month="2025-12", term_months=24, grace_months=12)
    result = project(loan, TODAY)
    assert result["payment_after_grace"] is None
    assert result["base"] == project(_loan(), TODAY)["base"]


def test_extra_payment_during_grace_shortens_the_loan():
    loan = _loan(repayment_method="grace_period", term_months=24, grace_months=12)
    faster = project(loan, TODAY, D("100000"))["with_extra"]
    assert faster["months_saved"] > 0
    assert faster["interest_saved"] > 0
