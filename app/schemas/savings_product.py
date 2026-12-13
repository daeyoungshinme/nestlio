import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import (
    KrwAmount,
    KrwBalance,
    PlanYear,
    YearMonth,
    bounded_str,
    check_plan_year,
    monthly_targets_list,
)
from app.schemas.growlio import GrowlioImportIn, GrowlioSyncAllOut
from app.utils.plan_status import PlanStatus

DepositKind = Literal["lump", "installment"]  # 예금 | 적금
PensionType = Literal["pension", "irp"]  # 연금저축 | IRP·퇴직연금 본인 납입


class SavingsProductMaturityIn(BaseModel):
    """예적금 만기 칸 — 저축 유형이 아니면 서비스가 비운다."""

    opened_on: date | None = None
    maturity_date: date | None = None
    interest_rate: Annotated[Decimal, Field(ge=0, lt=100, decimal_places=2)] | None = None
    deposit_kind: DepositKind | None = None

    @model_validator(mode="after")
    def _check_maturity_order(self):
        if self.opened_on and self.maturity_date and self.opened_on >= self.maturity_date:
            raise ValueError("만기일은 가입일보다 뒤여야 합니다.")
        return self

    def maturity_values(self) -> dict:
        return {name: getattr(self, name) for name in SavingsProductMaturityIn.model_fields}


class SavingsProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    current_balance: Decimal
    monthly_saving_amount: Decimal
    product_type: Literal["savings", "investment", "real_estate", "emergency_fund"] = "savings"
    principal_amount: Decimal | None = None
    return_amount: Decimal | None = None
    return_rate_pct: Decimal | None = None
    opened_on: date | None = None
    maturity_date: date | None = None
    interest_rate: Decimal | None = None
    deposit_kind: DepositKind | None = None
    pension_type: PensionType | None = None
    is_housing_subscription: bool = False
    sort_order: int
    is_active: bool
    growlio_account_id: str | None = None
    auto_sync_enabled: bool = False
    last_synced_at: datetime | None = None
    owner_user_id: uuid.UUID | None = None
    linked_goal_id: int | None = None
    linked_goal_name: str | None = None


class SavingsProductCreateIn(SavingsProductMaturityIn):
    name: bounded_str(100)
    current_balance: KrwBalance = Decimal("0")
    monthly_saving_amount: KrwAmount = Decimal("0")
    product_type: Literal["savings", "investment", "real_estate", "emergency_fund"] = "savings"
    principal_amount: KrwBalance | None = None
    owner_user_id: uuid.UUID | None = None
    pension_type: PensionType | None = None  # 저축·투자가 아니면 서비스가 비운다
    is_housing_subscription: bool = False  # 저축이 아니거나 연금이면 서비스가 끈다


class SavingsProductUpdateIn(SavingsProductMaturityIn):
    name: bounded_str(100)
    # 생략(None)하면 잔액은 그대로 — 폼을 연 사이 배우자가 기록한 납입을 옛 잔액으로 덮지 않게 프론트는 바꿨을 때만 보낸다.
    current_balance: KrwBalance | None = None
    monthly_saving_amount: KrwAmount
    product_type: Literal["savings", "investment", "real_estate", "emergency_fund"]
    principal_amount: KrwBalance | None = None
    owner_user_id: uuid.UUID | None = None
    pension_type: PensionType | None = None  # 저축·투자가 아니면 서비스가 비운다
    is_housing_subscription: bool = False  # 저축이 아니거나 연금이면 서비스가 끈다


class MaturityEstimateOut(BaseModel):
    """단리·일반과세 기준 추정. principal은 만기까지 넣을 돈을 포함한 원금."""

    model_config = ConfigDict(from_attributes=True)

    principal: Decimal
    interest: Decimal
    interest_after_tax: Decimal
    total_after_tax: Decimal


class SavingsProductMaturityOut(BaseModel):
    product_id: int
    name: str
    maturity_date: date
    days_left: int
    estimate: MaturityEstimateOut | None


class SavingsProductPlanItemOut(BaseModel):
    id: int
    name: str
    product_type: Literal["savings", "investment"]
    planned: Decimal
    actual: Decimal
    pct: float
    status: PlanStatus
    suggested_monthly_saving_amount: Decimal | None = None


class SavingsProductPlanGroupOut(BaseModel):
    planned: Decimal
    actual: Decimal | None
    pct: float | None
    status: PlanStatus | None


class SavingsProductPlanListOut(BaseModel):
    year_month: str
    items: list[SavingsProductPlanItemOut]
    savings: SavingsProductPlanGroupOut
    investment: SavingsProductPlanGroupOut


class SavingsProductAnnualPlanItemOut(BaseModel):
    id: int
    name: str
    product_type: Literal["savings", "investment"]
    annual_target: Decimal
    target_to_date: Decimal
    actual: Decimal
    pct: float
    status: PlanStatus


class SavingsProductAnnualPlanGroupOut(BaseModel):
    annual_target: Decimal
    target_to_date: Decimal
    actual: Decimal | None
    pct: float | None
    annual_pct: float | None
    status: PlanStatus | None


class SavingsProductAnnualPlanListOut(BaseModel):
    year: int
    elapsed_months: int
    items: list[SavingsProductAnnualPlanItemOut]
    savings: SavingsProductAnnualPlanGroupOut
    investment: SavingsProductAnnualPlanGroupOut


class SavingsProductAnnualPlanMonthlyTargetOut(BaseModel):
    year_month: str
    target_amount: Decimal


class SavingsProductAnnualPlanMonthlyTargetIn(BaseModel):
    year_month: YearMonth
    target_amount: KrwAmount


class SavingsProductAnnualPlanDetailOut(BaseModel):
    product_id: int
    year: int
    start_month: str
    end_month: str
    monthly_targets: list[SavingsProductAnnualPlanMonthlyTargetOut]


class SavingsProductAnnualPlanUpsertIn(BaseModel):
    year: PlanYear
    start_month: YearMonth
    end_month: YearMonth
    monthly_targets: monthly_targets_list(SavingsProductAnnualPlanMonthlyTargetIn, 12)

    @model_validator(mode="after")
    def _within_year(self):
        check_plan_year(self.year, self.start_month, self.end_month, self.monthly_targets)
        return self


class SavingsProductGrowlioLinkIn(BaseModel):
    growlio_account_id: bounded_str(36) | None
    auto_sync_enabled: bool = False


SavingsProductGrowlioImportIn = GrowlioImportIn
SavingsProductSyncAllOut = GrowlioSyncAllOut


class GrowlioAccountOut(BaseModel):
    """growlio `/api/v1/external/accounts` 응답을 그대로 전달하는 프록시용 스키마.

    growlio 자체가 도메인 전체에서 float를 쓰므로(정밀도 손실은 이미 growlio 쪽에서 발생) 여기서
    Decimal로 감싸도 복구되지 않는다 — float 유지가 의도된 설계다. 이 값을 nestlio 자체 Decimal
    컬럼(SavingsProduct.current_balance 등)에 저장할 때는 반드시 `Decimal(str(x))`로 재변환한다."""

    id: str
    name: str
    asset_type: str
    current_value_krw: float
    as_of: str | None = None
