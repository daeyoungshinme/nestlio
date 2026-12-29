import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.cashflow_plan import CashflowPlanSummaryOut, CategoryBudgetRowOut
from app.schemas.coaching import InsightOut, SurplusAllocationOut
from app.schemas.common import CategoryAmountOut, OwnerTotalsOut, TotalsOut, TrendRowOut
from app.schemas.financial_goal import FinancialGoalOut
from app.schemas.net_worth import NetWorthOut
from app.schemas.savings_product import SavingsProductOut
from app.schemas.settings import SettingsOut
from app.schemas.user import UserOut
from app.services.month_close_service import PlanAction as MonthClosePlanAction
from app.services.month_close_service import StepKey, StepStatus
from app.services.upcoming_expense_service import PlanAction, UpcomingSource


class OwnerOverspendHighlightOut(BaseModel):
    owner_user_id: uuid.UUID | None
    display_name: str
    category_name: str
    amount: Decimal
    avg_amount: Decimal
    delta: Decimal


class DashboardOut(BaseModel):
    start: date
    end: date
    totals: TotalsOut
    owner_totals: list[OwnerTotalsOut]
    expense_breakdown: list[CategoryAmountOut]
    owner_overspend_highlights: list[OwnerOverspendHighlightOut]
    trend: list[TrendRowOut]
    insights: list[InsightOut]
    current_ym: str
    savings_streak_months: int
    investable_surplus: Decimal
    surplus_allocation: SurplusAllocationOut
    # 12~1월에 새해(12월 → 이듬해, 1월 → 올해) 연간계획이 아직 비어 있으면 그 해 — 홈이 "계획 세우기" 줄을 띄운다
    plan_year_to_start: int | None = None
    # 손 입력·CSV 가져오기로 거래를 마지막으로 기록한 날(반복거래 자동 생성 제외) — 홈 "며칠째 적은 내역이 없어요"
    last_recorded_on: date | None = None


class MonthPaceCategoryOut(BaseModel):
    category_id: int
    name: str
    amount: Decimal  # 이번 달 오늘까지
    last_amount: Decimal  # 지난달 같은 날까지
    diff: Decimal


class MonthPaceOut(BaseModel):
    """지난달 같은 날까지와 견준 이번 달 생활비(변동 지출, 환불 차감·저축 제외). 많이 늘어난 카테고리 최대 2개."""

    year_month: str
    day: int  # 이번 달 오늘
    last_day: int  # 지난달 견준 날(지난달이 짧으면 말일)
    this_total: Decimal
    last_total: Decimal
    diff: Decimal
    increases: list[MonthPaceCategoryOut]


class WeekBudgetOut(BaseModel):
    """이번 주 생활비(변동 지출) — 달 변동비 예산을 남은 날에 나눈 이번 주 몫과 남은 돈. 주는 월~일을 이번 달 안으로
    자른다. `left`가 음수면 넘쳤다. 남은 돈이 0 이하면 `daily_left`는 null."""

    basis: Literal["plan", "average"]  # plan = 이번 달 변동비 계획, average = 직전 3개월 변동비 평균
    week_start: date
    week_end: date
    month_budget: Decimal
    budget: Decimal  # 이번 주 몫(주 시작 시점에 고정)
    spent: Decimal  # 주 시작 ~ 오늘
    left: Decimal
    days_left: int  # 오늘 포함 이번 주 남은 날
    daily_left: Decimal | None


class NoSpendPreviousOut(BaseModel):
    count: int
    counted_days: int  # 지난달 센 날 수(첫 거래 전 날은 빠져 이번 달과 다를 수 있다)


class NoSpendOut(BaseModel):
    """그 달 생활비(변동·비정기 지출)를 안 쓴 날 — 이번 달은 어제까지, 첫 거래 전 날 제외. no_spend_service 참고."""

    year_month: str
    days: list[date]
    count: int
    counted_days: int
    previous: NoSpendPreviousOut | None  # 지난달 같은 기간(셀 날이 없으면 null)


class LowBalanceOut(BaseModel):
    """일주일 안에 나갈 돈(반복거래·미리 적은 거래, 신용카드 제외) 때문에 모자라게 될 통장."""

    account_id: int
    account_name: str
    balance: Decimal  # 앱에 적힌 오늘 잔액
    short_on: date  # 처음 모자라는 날
    short_by: Decimal  # 일주일 안에 가장 많이 모자라는 금액
    outgoing_total: Decimal
    outgoing_count: int
    largest_outgoing_name: str


class MonthOutlookOut(BaseModel):
    """이번 달 앞으로 쓸 수 있는 돈과 계산 내역. `available`이 음수면 부족액이고 `daily`는 null이다.
    `expected_income`이 0이면(수입 계획·기록 없음) 화면은 보여주지 않는다."""

    year_month: str
    expected_income: Decimal
    spent: Decimal
    saved: Decimal
    remaining_fixed: Decimal
    remaining_flexible: Decimal
    remaining_irregular: Decimal
    remaining_savings: Decimal
    available: Decimal
    days_left: int
    daily: Decimal | None


class UpcomingExpenseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    # plan=연간계획 비정기 항목, recurring=매년 반복거래, insurance=연납 보험의 갱신, last_year=계획엔 없지만 작년 같은 달에 쓴 비정기 지출
    source: UpcomingSource
    name: str
    amount: Decimal
    category_id: int | None
    due_date: date | None
    memo: str | None
    # 보험·작년 기준 항목을 계획에 넣는 길. None이면 이미 그 달 계획에 금액이 있거나 넣을 카테고리가 없다
    plan_action: PlanAction | None


class UpcomingExpenseMonthOut(BaseModel):
    year_month: str
    total: Decimal
    items: list[UpcomingExpenseOut]


class UpcomingExpensesOut(BaseModel):
    """다음 달부터 석 달 안의 큰 비정기 지출(있는 달만)."""

    months: list[UpcomingExpenseMonthOut]
    total: Decimal
    # 이번 달부터 매달 떼어 두면 모자라지 않는 금액
    monthly_reserve: Decimal


class DashboardBootstrapOut(BaseModel):
    """대시보드 첫 화면에 필요한, 느리게 변하는 참조 데이터를 한 번에 묶어 조회한다 — 요청 수를
    줄이기 위한 것으로 dashboard/cashflow-plan(기간별 캐시 키가 다름)과 events/notifications
    (폴링 주기가 다름)는 여기 포함하지 않는다."""

    settings: SettingsOut
    net_worth: NetWorthOut
    goals: list[FinancialGoalOut]
    savings_products: list[SavingsProductOut]
    users: list[UserOut]
    # 예약 작업(일정 리마인더)이 하루 넘게 성공하지 않았다 — 홈이 "자동 작업이 멈췄어요" 배너를 띄운다
    jobs_stale: bool = False
    # 연달아 실패 중인 예약 작업 이름(JOB_REGISTRY 순) — 홈이 "자동 작업이 계속 실패해요" 배너를 띄운다
    failing_jobs: list[str] = []
    # 응답 뒤 밀린 예약 작업(반복거래 기록 등)을 돌린다 — 홈이 잠시 뒤 거래·대시보드를 한 번 다시 받는다
    catch_up_scheduled: bool = False


class MonthlyRetrospectiveOut(BaseModel):
    year_month: str
    start: date
    end: date
    totals: TotalsOut
    owner_totals: list[OwnerTotalsOut]
    top_categories: list[CategoryAmountOut]
    insights: list[InsightOut]
    # 지난달 계획 대비 실적 — 계획 항목이 없던 달이면 None
    plan_summary: CashflowPlanSummaryOut | None = None
    # 예산을 넘긴 카테고리(넘친 금액 큰 순, 최대 2개) — 회고 카드·메일의 "이 카테고리 보기" 링크
    overspent_categories: list[CategoryBudgetRowOut] = []


class MonthCloseStepOut(BaseModel):
    """월말 정리 한 단계 — `todo`(할 것 남음)·`done`·`skip`(이 가구엔 해당 없음: 두 사람이 아님, 통장 없음)."""

    key: StepKey
    status: StepStatus
    # 남은 건수(예상 금액 거래·두 번 적은 쌍·안 맞춘 통장), 정산은 남았으면 1
    count: int = 0
    # 정산에서 보낼 돈(남았을 때만)
    amount: Decimal | None = None
    # 다음 달 계획을 채우는 방법(next_plan이 todo일 때만)
    action: MonthClosePlanAction | None = None


class MonthCloseOut(BaseModel):
    year_month: str
    next_year_month: str
    steps: list[MonthCloseStepOut]
    remaining: int
