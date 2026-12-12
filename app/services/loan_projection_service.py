"""대출 상환 전망 — 입력한 잔액·이율·상환방식으로 다 갚는 달과 남은 이자를 추정하고, 매달 더 갚으면 얼마나 줄어드는지 본다.

저장하지 않는다. 이번 달 상환을 이미 했는지는 알 수 없어 **지금 잔액에서 다음 달 상환부터** 센다(갓 시작한 대출의 남은
회차가 대출기간과 같아지는 기준이기도 하다). 중도상환수수료와 금리 변동은 다루지 않는다. 계산은 모두 순수 함수다."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from sqlalchemy.orm import Session

from app.models.loan import Loan
from app.utils.dates import months_between, parse_year_month, shift_month, year_month_str
from app.utils.money import whole_won

MAX_MONTHS = 600  # 50년 — 이보다 길면 입력이 잘못됐거나 사실상 갚지 못하는 대출이다

_ZERO = Decimal("0")

UnavailableReason = Literal["missing_fields", "matured", "payment_too_small", "paid_off"]
MissingField = Literal["interest_rate", "monthly_payment", "origination_year_month", "term_months", "grace_months"]


@dataclass(frozen=True)
class Terms:
    """매달 어떻게 갚는지. `payment`(원리금 고정액)나 `principal`(원금 고정액) 중 하나만 있고, 둘 다 없으면 이자만 낸다.
    `remaining`은 만기까지 남은 회차 — None이면 만기를 모른다. `grace`는 그중 이자만 내는 앞쪽 회차."""

    monthly_rate: Decimal
    remaining: int | None
    payment: Decimal | None = None
    principal: Decimal | None = None
    grace: int = 0


@dataclass(frozen=True)
class Schedule:
    months: int
    total_interest: Decimal
    balloon: Decimal  # 만기에 한꺼번에 갚을 원금(만기일시, 또는 월 납입만으로 다 못 갚는 몫)
    first_interest: Decimal
    first_principal: Decimal


def annuity_payment(balance: Decimal, monthly_rate: Decimal, months: int) -> Decimal:
    """원리금균등 월 납입액."""
    if monthly_rate == 0:
        return whole_won(balance / months)
    growth = (1 + monthly_rate) ** months
    return whole_won(balance * monthly_rate * growth / (growth - 1))


def simulate(balance: Decimal, terms: Terms, extra: Decimal = _ZERO) -> Schedule | None:
    """다 갚을 때까지(또는 만기까지) 한 달씩 굴린다. 만기를 모르는데 MAX_MONTHS 안에 못 갚으면 None."""
    left = balance
    total_interest = first_interest = first_principal = _ZERO
    last = min(terms.remaining or MAX_MONTHS, MAX_MONTHS)
    for month in range(1, last + 1):
        interest = whole_won(left * terms.monthly_rate)
        if month <= terms.grace:
            scheduled = _ZERO
        elif terms.payment is not None:
            scheduled = terms.payment - interest
        else:
            scheduled = terms.principal or _ZERO
        repaid = min(scheduled + extra, left)
        total_interest += interest
        if month == 1:
            first_interest, first_principal = interest, repaid
        left -= repaid
        if left <= 0:
            return Schedule(month, total_interest, _ZERO, first_interest, first_principal)
    if terms.remaining is None:
        return None
    # 반올림으로 남은 끝자리는 마지막 회차에 얹어 내므로 "만기에 한꺼번에"로 보이지 않게 한다.
    regular = terms.payment or terms.principal or _ZERO
    return Schedule(last, total_interest, left if left > regular else _ZERO, first_interest, first_principal)


def remaining_months(loan: Loan, today: date) -> int | None:
    """만기까지 남은 회차(0 이하면 만기가 지남). 대출연월·기간이 없거나 기간이 말이 안 되면 None."""
    if loan.origination_year_month is None or loan.term_months is None or loan.term_months <= 0:
        return None
    remaining = months_between(today, parse_year_month(loan.origination_year_month)) + loan.term_months
    return remaining if remaining <= MAX_MONTHS else None


def has_lump_at_maturity(loan: Loan) -> bool:
    """만기에 남은 원금을 한꺼번에 갚거나 연장해야 하는 대출인지 — 만기일시와 갚는 방식을 모르는 대출. 나눠 갚는 방식은
    만기에 저절로 끝난다."""
    return loan.balance > 0 and loan.repayment_method in ("bullet", "other", None)


def grace_left(loan: Loan, on: date) -> int | None:
    """`on`이 든 달 뒤로 남은 거치 회차. 거치식이 아니면 0, 거치 기간을 모르면(빈 칸·대출기간 이상) None."""
    if loan.repayment_method != "grace_period":
        return 0
    if loan.origination_year_month is None or loan.grace_months is None or loan.grace_months < 0:
        return None
    if loan.term_months is not None and loan.grace_months >= loan.term_months:
        return None
    return max(loan.grace_months - months_between(parse_year_month(loan.origination_year_month), on), 0)


def _missing_fields(loan: Loan, remaining: int | None, grace: int | None) -> list[MissingField]:
    missing: list[MissingField] = []
    if loan.interest_rate is None or loan.interest_rate < 0:
        missing.append("interest_rate")
    if loan.repayment_method in ("equal_principal", "bullet", "grace_period"):
        if remaining is None:
            if loan.origination_year_month is None:
                missing.append("origination_year_month")
            if loan.term_months is None or loan.origination_year_month is not None:
                missing.append("term_months")
        elif loan.repayment_method == "grace_period" and grace is None:
            missing.append("grace_months")
    elif loan.monthly_payment <= 0 and not (loan.repayment_method == "equal_payment" and remaining is not None):
        missing.append("monthly_payment")
    return missing


def _terms(loan: Loan, remaining: int | None, grace: int) -> Terms:
    rate = loan.interest_rate / 100 / 12
    if loan.repayment_method == "bullet":
        return Terms(rate, remaining)
    if loan.repayment_method == "equal_principal":
        return Terms(rate, remaining, principal=whole_won(loan.balance / remaining))
    if loan.repayment_method == "grace_period":
        # 거치가 끝나면 남은 기간 원리금균등으로 본다. 월납입금액은 거치 중의 이자일 수 있어 쓰지 않는다.
        return Terms(rate, remaining, payment=annuity_payment(loan.balance, rate, remaining - grace), grace=grace)
    # 원리금균등·기타·미선택은 실제로 내는 금액이 가장 정확하다. 원리금균등만 비어 있으면 남은 기간으로 계산한다.
    payment = loan.monthly_payment if loan.monthly_payment > 0 else annuity_payment(loan.balance, rate, remaining)
    return Terms(rate, remaining, payment=payment)


def _unavailable(loan: Loan, reason: UnavailableReason, missing: list[MissingField] | None = None) -> dict:
    return {"loan_id": loan.id, "unavailable_reason": reason, "missing_fields": missing or []}


def project(loan: Loan, today: date, extra_monthly: Decimal = _ZERO) -> dict:
    """LoanProjectionOut — 계산할 수 없으면 오류가 아니라 이유(`unavailable_reason`)를 담는다."""
    if loan.balance <= 0:
        return _unavailable(loan, "paid_off")
    remaining = remaining_months(loan, today)
    grace = grace_left(loan, today)
    missing = _missing_fields(loan, remaining, grace)
    if missing:
        return _unavailable(loan, "missing_fields", missing)
    if remaining is not None and remaining <= 0:
        return _unavailable(loan, "matured")
    terms = _terms(loan, remaining, grace)
    if terms.payment is not None and terms.payment <= whole_won(loan.balance * terms.monthly_rate):
        return _unavailable(loan, "payment_too_small")
    base = simulate(loan.balance, terms)
    if base is None:
        return _unavailable(loan, "payment_too_small")

    def out(schedule: Schedule) -> dict:
        return {
            "payoff_month": year_month_str(shift_month(today, schedule.months)),
            "months": schedule.months,
            "total_interest": schedule.total_interest,
            "balloon": schedule.balloon,
        }

    result = {
        "loan_id": loan.id,
        "unavailable_reason": None,
        "missing_fields": [],
        "payment_after_grace": terms.payment if terms.grace else None,
        "next_interest": base.first_interest,
        "next_principal": base.first_principal,
        "base": out(base),
    }
    if extra_monthly > 0:
        faster = simulate(loan.balance, terms, extra_monthly)
        result["with_extra"] = {
            **out(faster),
            "months_saved": base.months - faster.months,
            "interest_saved": base.total_interest - faster.total_interest,
        }
    return result


def get_projection(db: Session, loan_id: int, today: date, extra_monthly: Decimal = _ZERO) -> dict | None:
    """없는 대출이면 None(라우터가 404)."""
    loan = db.get(Loan, loan_id)
    return None if loan is None else project(loan, today, extra_monthly)
