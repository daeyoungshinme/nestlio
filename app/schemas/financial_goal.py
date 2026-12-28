import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import DbInt, KrwAmount, KrwBalance, Pct, YearMonth, bounded_str, monthly_targets_list

FundingSourceType = Literal["savings_product", "account", "loan"]
GoalKind = Literal["goal", "challenge", "net_worth", "combined"]
CombinedMemberType = Literal["goal", "growlio"]
# kind="challenge"만 — 금액 챌린지 | 무지출 챌린지(기간 중 생활비를 안 쓴 날 수) | 지출 상한 챌린지(묶은 카테고리 지출 합이
# 상한을 넘지 않은 채 기간을 마치면 성공)
ChallengeMetric = Literal["amount", "no_spend_days", "category_cap"]
# 상한 챌린지가 묶을 카테고리 — 개수 상한은 goal_service.MAX_CAP_CATEGORIES와 같다
CapCategoryIds = Annotated[list[DbInt], Field(max_length=20)]
# 무지출 챌린지의 목표 날 수 — 기간보다 길 수 없는 건 서비스가 본다(goal_service._check_no_spend_period)
NoSpendTargetDays = Annotated[int, Field(ge=1, le=366)]


class FundingSourceIn(BaseModel):
    type: FundingSourceType
    id: DbInt


class FundingSourceOut(BaseModel):
    type: FundingSourceType
    id: int
    name: str
    amount: Decimal


class GoalMonthlyTargetIn(BaseModel):
    year_month: YearMonth
    target_amount: KrwAmount


class GoalMonthlyTargetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    year_month: str
    target_amount: Decimal
    achieved_amount: Decimal
    is_achieved: bool
    # True면 achieved_amount가 연동된 저축상품/계좌의 거래내역에서 매번 다시 계산된 값이라
    # 수정할 수 없다(goal_progress_service._bucket_linked_rows 참고) — kind="goal"이면서
    # funding_sources가 있는 목표만 해당. False면 사용자가 PATCH .../monthly-targets/{year_month}로
    # 직접 입력한 값 그대로다.
    is_auto_computed: bool = False


class GoalCheerIn(BaseModel):
    emoji: bounded_str(8)
    message: bounded_str(200) | None = None


class GoalCheerOut(BaseModel):
    notification_id: int


class GoalMonthlyTargetAchievedIn(BaseModel):
    achieved_amount: KrwAmount


class GrowlioGoalSnapshotOut(BaseModel):
    """한 사람의 growlio 투자목표 마지막 저장값(GrowlioGoalSnapshot). 금액은 growlio 기준(투자자산은 부동산 제외)."""

    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    is_configured: bool
    goal_amount: Decimal | None
    investable_assets: Decimal | None
    monthly_deposit_amount: Decimal | None
    annual_deposit_goal: Decimal | None
    annual_deposit_current: Decimal | None
    annual_dividend_goal: Decimal | None
    estimated_annual_dividend: Decimal | None
    goal_annual_return_pct: Decimal | None
    actual_return_pct: Decimal | None
    retirement_target_year: int | None
    synced_at: datetime


class CombinedMemberOut(BaseModel):
    """부부 통합 목표의 구성 하나 — nestlio 장기 목표(goal) 또는 한 사람의 growlio 투자목표(growlio). growlio 값이 아직
    저장 전이거나 growlio에 목표가 없으면 금액은 None이고 합계에서 빠진다."""

    type: CombinedMemberType
    goal_id: int | None = None
    user_id: uuid.UUID | None = None
    name: str
    current_amount: Decimal | None = None
    required_amount: Decimal | None = None
    progress_pct: Decimal | None = None
    # growlio 구성의 마지막 저장 시각(배우자 값은 배우자가 nestlio를 열 때만 갱신된다).
    synced_at: datetime | None = None
    growlio: GrowlioGoalSnapshotOut | None = None


class FinancialGoalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: GoalKind = "goal"
    priority: int
    name: str
    description: str | None = None
    target_age: int | None
    target_date: date | None
    required_amount: Decimal
    monthly_saving_amount: Decimal
    # 실제 월 계획액 — 저축·투자 상품이 연동되면 그 상품들의 이번 달 계획 합, 아니면 monthly_saving_amount.
    # ETA·페이스 판정은 이 값을 쓴다(goal_progress_service.planned_monthly_for_goal).
    planned_monthly_amount: Decimal
    expected_annual_return_pct: Decimal | None = None
    # 기대 연수익률을 월 복리로 반영한 예상 도달 달 — 수익률 미설정이면 None(eta_year_month는 수익 0% 선형).
    eta_with_return_year_month: str | None = None
    current_amount: Decimal
    progress_pct: Decimal
    sort_order: int
    funding_sources: list[FundingSourceOut] = []
    months_remaining: int | None = None
    suggested_monthly_amount: Decimal | None = None
    # 현재 월 저축금액 속도로 목표금액 도달 예상 달("YYYY-MM"). 월 저축금액이 0이고 미달성이면 None.
    eta_year_month: str | None = None
    # 예상 도달 달이 목표일보다 얼마나 이른지(+)/늦은지(-). 목표일이나 ETA가 없으면 None.
    ahead_behind_months: int | None = None
    # 아래 5개는 kind="challenge"(단기 부부 챌린지)일 때만 채워진다.
    start_date: date | None = None
    status: Literal["active", "succeeded"] = "active"
    # exceeded: 지출 상한 챌린지가 상한을 넘었다(저장하지 않고 매번 계산)
    effective_status: Literal["active", "succeeded", "expired", "exceeded"] | None = None
    created_by_id: uuid.UUID | None = None
    completed_at: datetime | None = None
    # 진행금액이 목표금액에 처음 닿은 날(모든 kind) — 한 번 채우면 유지된다.
    achieved_on: date | None = None
    # 보관 시각(goal/challenge만) — 보관된 목표는 홈·저축 페이스·목록 기본 보기에서 빠진다.
    archived_at: datetime | None = None
    # kind="goal"이면서 미연동(funding_sources 없음)일 때 월별 계획을 쓰면 채워진다.
    monthly_targets: list[GoalMonthlyTargetOut] = []
    # kind="combined"(부부 통합 목표)만: 구성과, 현재금액에서 뺀 겹침(growlio 투자자산에 이미 잡힌 구성 목표 자금원).
    combined_members: list[CombinedMemberOut] = []
    overlap_amount: Decimal | None = None
    # kind="net_worth"만: True면 진행금액에서 부동산과 그 짝 담보대출을 뺀다(growlio 투자자산 기준).
    exclude_real_estate: bool = False
    # kind="challenge"만: 무지출 챌린지면 금액 대신 날 수 — current_amount·progress_pct·예상 도달은 날 수 기준이 아니고
    # current_amount는 0, progress_pct는 current_days / target_days다.
    challenge_metric: ChallengeMetric = "amount"
    target_days: int | None = None
    current_days: int | None = None
    # 지출 상한 챌린지만: 묶은 카테고리, 상한(required_amount)까지 남은 돈(0 바닥). current_amount = 기간 중 쓴 돈,
    # progress_pct = 쓴 비율(100 상한) — 다른 목표와 반대로 높을수록 나쁘다.
    category_ids: list[int] = []
    remaining_amount: Decimal | None = None


# 목표 나이(세) — 0·음수·수백 살은 목표 카드에 "-3세까지"처럼 그대로 보인다.
TargetAge = Annotated[int, Field(ge=1, le=120)]


class _GoalPeriodIn(BaseModel):
    """챌린지의 기간(시작일 ~ 목표일)이 뒤집히면 카드에 "7.10 ~ 7.1"처럼 그대로 보인다 — 둘 다 있을 때만 본다."""

    @model_validator(mode="after")
    def _check_period(self):
        start, end = getattr(self, "start_date", None), getattr(self, "target_date", None)
        if start is not None and end is not None and end < start:
            raise ValueError("종료일은 시작일보다 앞설 수 없어요.")
        return self


class FinancialGoalCreateIn(_GoalPeriodIn):
    kind: GoalKind = "goal"
    priority: DbInt = 1
    name: bounded_str(100)
    description: bounded_str(500) | None = None
    target_age: TargetAge | None = None
    target_date: date | None = None
    required_amount: KrwBalance = Decimal("0")
    monthly_saving_amount: KrwAmount = Decimal("0")
    current_amount: KrwBalance = Decimal("0")
    funding_sources: list[FundingSourceIn] = Field(default=[], max_length=50)
    start_date: date | None = None
    monthly_targets: monthly_targets_list(GoalMonthlyTargetIn, 600) | None = None
    expected_annual_return_pct: Pct | None = Field(default=None, ge=-50, le=100)
    # kind="combined"만: 묶을 장기 목표 id와 growlio 목표를 합산할 가구 구성원 id.
    member_goal_ids: list[DbInt] | None = Field(default=None, max_length=50)
    growlio_user_ids: list[uuid.UUID] | None = Field(default=None, max_length=2)
    # kind="net_worth"만 의미가 있다(다른 kind는 False로 저장).
    exclude_real_estate: bool = False
    # kind="challenge"만: "no_spend_days"면 무지출 챌린지(시작일·종료일·target_days 필수, 금액 칸은 무시). 만든 뒤 바꿀 수 없다.
    challenge_metric: ChallengeMetric = "amount"
    target_days: NoSpendTargetDays | None = None
    # "category_cap"만: 묶을 지출 카테고리(하나 이상), 상한은 required_amount.
    category_ids: CapCategoryIds | None = None


class FinancialGoalUpdateIn(_GoalPeriodIn):
    priority: DbInt
    name: bounded_str(100)
    description: bounded_str(500) | None = None
    target_age: TargetAge | None
    target_date: date | None = None
    required_amount: KrwBalance
    monthly_saving_amount: KrwAmount
    current_amount: KrwBalance = Decimal("0")
    funding_sources: list[FundingSourceIn] = Field(default=[], max_length=50)
    start_date: date | None = None
    monthly_targets: monthly_targets_list(GoalMonthlyTargetIn, 600) | None = None
    expected_annual_return_pct: Pct | None = Field(default=None, ge=-50, le=100)
    # 통합 목표의 구성 — 둘 다 None이면 구성을 바꾸지 않는다.
    member_goal_ids: list[DbInt] | None = Field(default=None, max_length=50)
    growlio_user_ids: list[uuid.UUID] | None = Field(default=None, max_length=2)
    # None이면 그대로 둔다. kind="net_worth"가 아니면 무시(항상 False).
    exclude_real_estate: bool | None = None
    # 무지출 챌린지만: None이면 그대로 둔다. 다른 목표는 무시.
    target_days: NoSpendTargetDays | None = None
    # 지출 상한 챌린지만: None이면 묶은 카테고리를 그대로 둔다.
    category_ids: CapCategoryIds | None = None


class CapSuggestionOptionOut(BaseModel):
    # 평균보다 이만큼(%) 덜 쓰는 상한 — 0이면 평균만큼
    off_pct: Literal[0, 10, 20]
    amount: Decimal


class CapSuggestionOut(BaseModel):
    """지출 상한 챌린지의 상한 제안 — 고른 카테고리의 지난 3개월 하루 평균을 기간 일수로 환산한 값과 칩(천 원 내림).
    지출 기록이 있는 달이 없으면 `average_amount`는 null, `options`는 빈 목록."""

    months_counted: int
    period_days: int
    average_amount: Decimal | None
    options: list[CapSuggestionOptionOut]


class GrowlioGoalSettingsOut(BaseModel):
    """growlio `/api/v1/external/goal` 응답을 그대로 전달하는 프록시용 스키마 — 재무목표
    신규 작성 폼을 미리 채우는 용도. is_configured가 False면 나머지 필드는 모두 None이다.

    growlio 자체가 도메인 전체에서 float를 쓰므로(정밀도 손실은 이미 growlio 쪽에서 발생) 여기서
    Decimal로 감싸도 복구되지 않는다 — float 유지가 의도된 설계다. 이 값으로 FinancialGoal(Decimal
    컬럼)을 생성할 때는 반드시 `Decimal(str(x))`로 재변환한다."""

    is_configured: bool
    goal_amount: float | None = None
    goal_annual_return_pct: float | None = None
    goal_start_date: date | None = None
    goal_initial_amount: float | None = None
    annual_deposit_goal: float | None = None
    annual_dividend_goal: float | None = None


class GrowlioPerformanceOut(BaseModel):
    """growlio `/external/performance` 프록시 — growlio 도메인이 float라 float 그대로 둔다(GrowlioGoalSettingsOut 참고)."""

    xirr_pct: float | None = None
    annual_return_pct: float | None = None
    cumulative_return_pct: float | None = None
    goal_annual_return_pct: float | None = None
    return_goal_gap_pct: float | None = None
    annual_deposit_goal: float | None = None
    annual_deposit_current: float | None = None
    deposit_achievement_pct: float | None = None


class GrowlioDepositGuideOut(BaseModel):
    annual_return_pct: float
    required_monthly_deposit: float | None = None
    required_annual_deposit: float | None = None


class GrowlioFeasibilityOut(BaseModel):
    required_return_pct: float | None = None
    pv: float
    n_months: int
    note: str | None = None
    deposit_guide: list[GrowlioDepositGuideOut] = []


class GrowlioAccountPerformanceOut(BaseModel):
    """growlio `/external/account-performance` — 목표에 연동된 계좌만의 실적(float, GrowlioGoalSettingsOut 참고)."""

    xirr_pct: float | None = None
    current_value_krw: float
    net_invested_krw: float
    account_count: int


class GrowlioDirectDepositOut(BaseModel):
    """growlio에만 있는(증권사에서 직접 들어온, nestlio가 push하지 않은) 월 순입금 — 연동 계좌 합."""

    month: str
    amount: Decimal


class GrowlioGoalInsightOut(BaseModel):
    performance: GrowlioPerformanceOut
    feasibility: GrowlioFeasibilityOut | None = None
    # 아래는 목표에 growlio 계좌가 연동된 경우만 — growlio가 구버전이거나 호출이 실패하면 비어 있다(카드는 나머지로 그린다).
    linked_performance: GrowlioAccountPerformanceOut | None = None
    # 연동 계좌의 실제 XIRR로 월 복리를 적용한 예상 도달 달 — 목표에 직접 넣은 기대수익률(eta_with_return_year_month) 대신.
    eta_with_actual_return_year_month: str | None = None
    direct_deposits: list[GrowlioDirectDepositOut] = []


class GoalArchiveIn(BaseModel):
    # True면 연동한 저축상품·계좌·대출 연결을 푼다 — 그 상품을 다음 목표에 연결할 수 있게(상품 하나는 목표 하나에만).
    # 진행금액은 보관 시점 값으로 얼린다.
    release_funding: bool = True
