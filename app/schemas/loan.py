import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import DbInt, KrwAmount, KrwBalance, YearMonth, bounded_str
from app.schemas.transaction import BULK_DELETE_MAX

RepaymentMethod = Literal["equal_payment", "equal_principal", "bullet", "grace_period", "other"]

# 상환 전망이 보는 가장 긴 기간(loan_projection_service.MAX_MONTHS, 50년)과 같다. 0·음수 기간은 전망이
# "대출기간을 넣어 주세요"로 보여 입력한 사람을 헷갈리게 하므로 저장 때 막는다.
LOAN_TERM_MAX_MONTHS = 600
TermMonths = Annotated[int, Field(ge=1, le=LOAN_TERM_MAX_MONTHS)]
GraceMonths = Annotated[int, Field(ge=0, le=LOAN_TERM_MAX_MONTHS)]
# 연이율(%) — 예적금 이율(savings_product)과 같은 범위. 음수면 상환 전망이 "이자율을 넣어 주세요"로 보인다.
LoanRate = Annotated[Decimal, Field(ge=0, lt=100, decimal_places=2)]


class _LoanTermsIn(BaseModel):
    @model_validator(mode="after")
    def _grace_within_term(self):
        # 거치 기간은 대출기간에 포함된다 — 같거나 길면 원금을 갚을 회차가 없다(전망은 거치 기간을 모른다고 본다).
        if (
            self.repayment_method == "grace_period"
            and self.grace_months is not None
            and self.term_months is not None
            and self.grace_months >= self.term_months
        ):
            raise ValueError("거치 기간은 대출기간보다 짧아야 합니다.")
        return self

class LoanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    balance: Decimal
    monthly_payment: Decimal
    origination_year_month: str | None
    term_months: int | None
    grace_months: int | None = None
    interest_rate: Decimal | None
    repayment_method: RepaymentMethod | None
    is_jeonse: bool = False
    sort_order: int
    is_active: bool
    growlio_account_id: str | None = None
    auto_sync_enabled: bool = False
    last_synced_at: datetime | None = None
    owner_user_id: uuid.UUID | None = None


class LoanCreateIn(_LoanTermsIn):
    name: bounded_str(100)
    balance: KrwBalance = Decimal("0")
    monthly_payment: KrwAmount = Decimal("0")
    origination_year_month: YearMonth | None = None
    term_months: TermMonths | None = None
    grace_months: GraceMonths | None = None  # 거치식만 — 이자만 내는 개월 수(대출기간에 포함)
    interest_rate: LoanRate | None = None
    repayment_method: RepaymentMethod | None = None
    owner_user_id: uuid.UUID | None = None
    is_jeonse: bool = False


class LoanUpdateIn(_LoanTermsIn):
    name: bounded_str(100)
    # 생략·null이면 그대로 — 수정 폼을 연 사이 상환 거래가 줄인 잔액을 되돌리지 않게
    balance: KrwBalance | None = None
    monthly_payment: KrwAmount
    origination_year_month: YearMonth | None
    term_months: TermMonths | None
    grace_months: GraceMonths | None = None
    interest_rate: LoanRate | None
    repayment_method: RepaymentMethod | None
    owner_user_id: uuid.UUID | None = None
    is_jeonse: bool = False


class LoanLinkPastIn(BaseModel):
    transaction_ids: list[DbInt] = Field(min_length=1, max_length=BULK_DELETE_MAX)


class LoanLinkPastOut(BaseModel):
    # 새로 연결한 거래 수(이미 이 대출에 연결된 거래는 세지 않는다)
    updated: int


class LoanScheduleOut(BaseModel):
    payoff_month: str
    months: int
    total_interest: Decimal
    balloon: Decimal


class LoanExtraScheduleOut(LoanScheduleOut):
    months_saved: int
    interest_saved: Decimal


class LoanProjectionOut(BaseModel):
    """상환 전망(추정). 계산할 수 없으면 `unavailable_reason`만 있고 나머지는 null이다."""

    loan_id: int
    unavailable_reason: Literal["missing_fields", "matured", "payment_too_small", "paid_off"] | None
    missing_fields: list[Literal["interest_rate", "monthly_payment", "origination_year_month", "term_months", "grace_months"]]
    # 거치 중이면 거치가 끝난 뒤의 예상 월 납입액
    payment_after_grace: Decimal | None = None
    next_interest: Decimal | None = None
    next_principal: Decimal | None = None
    base: LoanScheduleOut | None = None
    with_extra: LoanExtraScheduleOut | None = None
