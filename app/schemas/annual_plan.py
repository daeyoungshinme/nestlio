import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.cashflow_plan import CashflowSection
from app.schemas.common import (
    CategoryType,
    DbInt,
    KrwAmount,
    PlanYear,
    YearMonth,
    bounded_str,
    check_plan_year,
    monthly_targets_list,
)
from app.utils.plan_status import PlanStatus


class AnnualPlanItemMonthlyTargetOut(BaseModel):
    year_month: str
    target_amount: Decimal


class AnnualPlanItemMonthlyTargetIn(BaseModel):
    year_month: YearMonth
    target_amount: KrwAmount


class AnnualPlanItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    year: int
    section: CashflowSection
    owner_user_id: uuid.UUID | None
    name: str
    category_id: int | None = None
    category_name: str | None = None
    category_color: str | None = None
    sort_order: int
    updated_at: datetime
    start_month: str
    end_month: str
    installment_total: int | None = None
    installment_total_amount: Decimal | None = None
    recurring_expense_id: int | None = None
    recurring_active: bool | None = None
    annual_target: Decimal
    monthly_targets: list[AnnualPlanItemMonthlyTargetOut]


class AnnualPlanItemUpsertIn(BaseModel):
    id: DbInt | None = None
    year: PlanYear
    section: CashflowSection
    owner_user_id: uuid.UUID | None = None
    name: bounded_str(100)
    category_id: DbInt | None = None
    sort_order: DbInt = 0
    start_month: YearMonth
    end_month: YearMonth
    monthly_targets: monthly_targets_list(AnnualPlanItemMonthlyTargetIn, 12) = []

    @model_validator(mode="after")
    def _within_year(self):
        check_plan_year(self.year, self.start_month, self.end_month, self.monthly_targets)
        return self


class AnnualPlanIrregularMonthIn(BaseModel):
    """다가오는 큰 지출(작년 기준)을 그 달 비정기 계획에 바로 넣기."""

    year_month: YearMonth
    category_id: DbInt
    amount: KrwAmount = Field(gt=0)


class AnnualPlanSectionMonthOut(BaseModel):
    year_month: str
    target_amount: Decimal
    actual: Decimal | None
    pct: float | None
    status: PlanStatus | None


class AnnualPlanSectionSummaryOut(BaseModel):
    section: CashflowSection
    elapsed_months: int
    annual_target: Decimal
    target_to_date: Decimal
    actual: Decimal
    pct: float | None
    annual_pct: float | None
    status: PlanStatus | None
    monthly: list[AnnualPlanSectionMonthOut]


class AnnualPlanSummaryOut(BaseModel):
    income: AnnualPlanSectionSummaryOut
    fixed: AnnualPlanSectionSummaryOut
    variable: AnnualPlanSectionSummaryOut
    irregular: AnnualPlanSectionSummaryOut
    expense_total: Decimal
    available: Decimal


class AnnualCategoryBudgetRowOut(BaseModel):
    category_id: int
    name: str
    type: CategoryType
    color: str
    budget: Decimal
    actual: Decimal
    pct: float
    status: PlanStatus


class AnnualPlanListOut(BaseModel):
    year: int
    items: list[AnnualPlanItemOut]
    summary: AnnualPlanSummaryOut
    category_budgets: list[AnnualCategoryBudgetRowOut]


AnnualPlanSeedSource = Literal["previous_year", "recurring", "recent_average", "recent_year_average"]


class AnnualPlanSeedIn(BaseModel):
    year: PlanYear
    source: AnnualPlanSeedSource
    # 미리보기(GET /annual-plan/seed-preview)에서 고른 항목의 key — 없으면 전부
    keys: list[bounded_str(40)] | None = Field(default=None, max_length=500)


class AnnualPlanSeedCandidateOut(BaseModel):
    key: str
    section: CashflowSection
    name: str
    category_id: int | None = None
    owner_user_id: uuid.UUID | None = None
    # 반복거래와 연동돼 금액이 반복거래를 따라간다
    recurring_linked: bool
    # 금액을 채운 달 수(1~12)와 그 달들, 그 달들의 평균·합계
    months: int
    year_months: list[str]
    monthly_average: Decimal
    year_total: Decimal


class AnnualPlanSeedPreviewOut(BaseModel):
    """새해 계획 마법사 미리보기 — 저장하지 않는다. `has_items`면 그해에 이미 항목이 있어 저장은 409."""

    year: int
    source: AnnualPlanSeedSource
    has_items: bool
    items: list[AnnualPlanSeedCandidateOut]
