from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.schemas.cashflow_plan import CashflowSection
from app.schemas.common import CategoryAmountOut, CategoryBenchmarkRowOut, OwnerTotalsOut, TotalsOut
from app.schemas.gift import GiftEventKind
from app.schemas.tag import TagSummaryOut


class YearlyMonthRowOut(BaseModel):
    year_month: str
    income: Decimal
    expense: Decimal
    fixed: Decimal
    variable: Decimal
    irregular: Decimal
    savings: Decimal


class YearlyReportOut(BaseModel):
    year: int
    prev_year: int
    next_year: int
    monthly: list[YearlyMonthRowOut]
    totals: TotalsOut
    breakdown: list[CategoryAmountOut]
    benchmark: list[CategoryBenchmarkRowOut]


class CategoryTrendSeriesOut(BaseModel):
    category_id: int | None
    name: str
    color: str
    amounts: list[Decimal]


class CategoryTrendOut(BaseModel):
    months: list[str]
    series: list[CategoryTrendSeriesOut]


SavingOpportunityRule = Literal[
    "trend_up",
    "benchmark_excess",
    "chronic_overrun",
    "small_frequent",
    "subscription",
    "unregistered_recurring",
    "price_increase",
]


class SavingOpportunityOut(BaseModel):
    rule_code: SavingOpportunityRule
    severity: Literal["info", "warning", "critical"]
    category_id: int | None
    title: str
    detail: str
    current_monthly_amount: Decimal
    estimated_monthly_saving: Decimal
    related: list[str]


class SpendingReviewOut(BaseModel):
    year_month: str
    months_analyzed: int
    items: list[SavingOpportunityOut]
    total_estimated_monthly_saving: Decimal


class MerchantSpendingItemOut(BaseModel):
    # 묶인 메모를 대표하는 이름 — 가계부 검색어로도 쓴다
    name: str
    category_name: str
    amount: Decimal
    count: int
    # 이 기간에 환불만 있으면 null
    average_amount: Decimal | None


class MerchantSpendingOut(BaseModel):
    """거래 메모로 묶은 가게별 지출(저축 제외, 환불 차감, 많이 쓴 순 일부)."""

    date_from: date
    date_to: date
    total_expense: Decimal
    unlabeled_amount: Decimal
    unlabeled_count: int
    merchant_count: int
    items: list[MerchantSpendingItemOut]


InsuranceFindingRule = Literal[
    "insurance_ratio",
    "indemnity_duplicate",
    "coverage_overlap",
    "renewal_soon",
    "auto_renewal_soon",
    "renewal_date_passed",
    "savings_type",
    "payment_ending",
    "unregistered_premium",
    "over_coverage",
    "coverage_gap",
    "renewable_rider_share",
    "rider_premium_mismatch",
]


class InsuranceFindingOut(BaseModel):
    rule_code: InsuranceFindingRule
    severity: Literal["info", "warning", "critical"]
    title: str
    detail: str
    estimated_monthly_saving: Decimal
    policy_ids: list[int]


class InsuredPremiumOut(BaseModel):
    label: str
    monthly_premium: Decimal
    count: int


class CoverageStatusOut(BaseModel):
    insured_label: str
    coverage: str
    total_amount: Decimal
    target_amount: Decimal
    status: Literal["over", "ok", "gap", "no_target"]
    rider_count: int


class TopRiderOut(BaseModel):
    policy_name: str
    rider_name: str
    coverage: str
    monthly_premium: Decimal
    is_renewable: bool


class InsuranceSummaryOut(BaseModel):
    policies_count: int
    total_monthly_premium: Decimal
    protection_monthly_premium: Decimal
    savings_monthly_premium: Decimal
    avg_monthly_income: Decimal
    protection_income_pct: float | None
    guideline_pct: float
    by_insured: list[InsuredPremiumOut]
    coverage_table: list[CoverageStatusOut]
    top_riders: list[TopRiderOut]


class InsuranceReviewOut(BaseModel):
    summary: InsuranceSummaryOut
    findings: list[InsuranceFindingOut]
    total_estimated_monthly_saving: Decimal


class SavingsReviewOut(BaseModel):
    year_month: str
    spending: SpendingReviewOut
    insurance: InsuranceReviewOut
    total_estimated_monthly_saving: Decimal


class YearReviewMonthOut(BaseModel):
    year_month: str
    expense: Decimal


class YearReviewGoalOut(BaseModel):
    goal_id: int
    name: str
    kind: str
    required_amount: Decimal
    achieved_on: date
    # 무지출 챌린지만 — 금액 대신 목표 날 수
    target_days: int | None = None
    # 지출 상한 챌린지면 "category_cap" — required_amount는 지킨 상한이다
    challenge_metric: Literal["amount", "no_spend_days", "category_cap"] = "amount"


class YearReviewNetWorthOut(BaseModel):
    # 기록한 날 — 연초(그해 1월 1일) 스냅샷부터 연말(이듬해 1월 1일) 스냅샷까지, 없으면 그 사이 가장 가까운 기록
    start_date: date
    start: Decimal
    end_date: date
    end: Decimal
    change: Decimal


class YearReviewPlanSectionOut(BaseModel):
    section: CashflowSection
    # 지나간 달까지의 계획(끝난 해면 한 해 전체)과 실적
    planned: Decimal
    actual: Decimal


class YearReviewPlanCategoryOut(BaseModel):
    category_id: int
    name: str
    # 한 해 예산(연간계획 카테고리 합)과 그해 실적
    budget: Decimal
    actual: Decimal


class YearReviewPlanOut(BaseModel):
    """그해 연간계획 대비 실적 — 계획 › 연간과 같은 계산. 많이 쓴 곳·계획 없이 쓴 곳·덜 쓴 곳(끝난 해만)은 각 3개까지."""

    sections: list[YearReviewPlanSectionOut]
    over_categories: list[YearReviewPlanCategoryOut]
    unplanned_categories: list[YearReviewPlanCategoryOut]
    under_categories: list[YearReviewPlanCategoryOut]


class YearReviewPreviousOut(BaseModel):
    # 비교한 지난해 기간 — 진행 중인 올해면 1월 1일 ~ 1년 전 오늘(같은 기간), 아니면 지난해 한 해
    start: date
    end: date
    income: Decimal
    expense: Decimal
    savings: Decimal
    savings_investment: Decimal
    savings_rate_pct: Decimal | None = None


class YearReviewGiftKindOut(BaseModel):
    event_kind: GiftEventKind
    count: int
    given_total: Decimal
    received_total: Decimal


class YearReviewGiftsOut(BaseModel):
    """그해 경조사 장부(장부 날짜 기준) — 낸 돈·받은 돈 합과 건수, 주고받은 사람 수, 행사 종류별(건수 많은 순)."""

    given_total: Decimal
    given_count: int
    received_total: Decimal
    received_count: int
    people_count: int
    by_kind: list[YearReviewGiftKindOut]


class YearReviewOut(BaseModel):
    """연말 부부 결산 — 한 해 요약(`year_review_service.build`). 올해면 오늘까지(`in_progress`)."""

    year: int
    in_progress: bool
    # 집계한 마지막 날 — 끝난 해는 12월 31일, 올해는 오늘(미래 날짜로 미리 적은 거래는 빠진다)
    end: date
    months_with_records: int
    totals: TotalsOut
    # 저축·투자로 넣은 돈(저축 카테고리·상품 연결 거래 — 지출이 아니다)
    savings_investment: Decimal
    # (수입 − 지출) / 수입 % — 수입이 없으면 null
    savings_rate_pct: Decimal | None = None
    owner_totals: list[OwnerTotalsOut]
    biggest_expense_month: YearReviewMonthOut | None = None
    # 기록이 있는 달 기준 한 달 평균 지출(원 단위)
    monthly_average_expense: Decimal | None = None
    top_categories: list[CategoryAmountOut]
    top_tags: list[TagSummaryOut]
    goals_achieved: list[YearReviewGoalOut]
    net_worth: YearReviewNetWorthOut | None = None
    settled_months: int
    settled_total: Decimal
    # 그해 경조사 장부 — 기록이 없으면 null
    gifts: YearReviewGiftsOut | None = None
    # 그해 연간계획 대비 실적 — 계획이 없으면 null
    plan: YearReviewPlanOut | None = None
    # 지난해 같은 기간 — 그 기간 기록이 없으면 null
    previous_year: YearReviewPreviousOut | None = None


