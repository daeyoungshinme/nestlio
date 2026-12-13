import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import DbInt, KrwAmount, KrwBalance, Pct, YearMonth, bounded_str
from app.schemas.transaction import BULK_DELETE_MAX

RepaymentMethod = Literal["equal_payment", "equal_principal", "bullet", "grace_period", "other"]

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


class LoanCreateIn(BaseModel):
    name: bounded_str(100)
    balance: KrwBalance = Decimal("0")
    monthly_payment: KrwAmount = Decimal("0")
    origination_year_month: YearMonth | None = None
    term_months: DbInt | None = None
    grace_months: DbInt | None = None  # 거치식만 — 이자만 내는 개월 수(대출기간에 포함)
    interest_rate: Pct | None = None
    repayment_method: RepaymentMethod | None = None
    owner_user_id: uuid.UUID | None = None
    is_jeonse: bool = False


class LoanUpdateIn(BaseModel):
    name: bounded_str(100)
    # 생략·null이면 그대로 — 수정 폼을 연 사이 상환 거래가 줄인 잔액을 되돌리지 않게
    balance: KrwBalance | None = None
    monthly_payment: KrwAmount
    origination_year_month: YearMonth | None
    term_months: DbInt | None
    grace_months: DbInt | None = None
    interest_rate: Pct | None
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
