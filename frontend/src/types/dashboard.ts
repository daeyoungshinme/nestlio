/** 홈 — 대시보드·bootstrap·회고·이번 달 흐름·잔액 부족·다가오는 큰 지출 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */
import type { CategoryType } from "@/types/categories";
import type { FinancialGoalOut } from "@/types/goals";
import type { NetWorthOut } from "@/types/netWorth";
import type { BudgetRowOut, CashflowPlanSummaryOut } from "@/types/plan";
import type { InsightSeverityLevel } from "@/types/review";
import type { SavingsProductOut } from "@/types/savings";
import type { SettingsOut } from "@/types/settings";
import type { UserOut } from "@/types/users";

export interface TotalsOut {
  income: string;
  expense: string;
  fixed: string;
  variable: string;
  irregular: string;
  savings: string;
}

/** owner_user_id(거래가 실제로 속한 사람, null이면 "공통") 기준 집계 - user_id(기록자) 기준과는
 * 다른 축이다. */
export interface OwnerTotalsOut {
  owner_user_id: string | null;
  display_name: string;
  income: string;
  expense: string;
  savings: string;
  savings_investment: string;
}

export interface CategoryAmountOut {
  category_id: number;
  name: string;
  color: string;
  type: CategoryType;
  amount: string;
}

export interface TrendRowOut {
  year_month: string;
  income: string;
  expense: string;
  fixed: string;
  variable: string;
  irregular: string;
}

export interface InsightOut {
  rule_code: string;
  severity: InsightSeverityLevel;
  message: string;
  /** 카테고리 단위 조언(예산 초과·지출 증가)만 — 링크가 그 카테고리 지출로 간다. */
  category_id: number | null;
  /** 어느 달을 본 조언인지(YYYY-MM). */
  year_month: string | null;
}

export interface OwnerOverspendHighlightOut {
  owner_user_id: string | null;
  display_name: string;
  category_name: string;
  amount: string;
  avg_amount: string;
  delta: string;
}

export interface DashboardOut {
  start: string;
  end: string;
  totals: TotalsOut;
  owner_totals: OwnerTotalsOut[];
  expense_breakdown: CategoryAmountOut[];
  owner_overspend_highlights: OwnerOverspendHighlightOut[];
  trend: TrendRowOut[];
  insights: InsightOut[];
  current_ym: string;
  savings_streak_months: number;
  investable_surplus: string;
  surplus_allocation: SurplusAllocationOut;
  /** 12~1월에 새해(12월 → 이듬해, 1월 → 올해) 연간계획이 비어 있으면 그 해 — 홈 "계획 세우기" 줄. 옛 영속 캐시엔 없다(undefined). */
  plan_year_to_start?: number | null;
  /** 손 입력·CSV 가져오기로 거래를 마지막으로 기록한 날(반복거래 자동 생성 제외) — 홈 `EntryGapLine`. 옛 영속 캐시엔 없다. */
  last_recorded_on?: string | null;
}

export interface SurplusAllocationOut {
  emergency_fund_portion: string;
  investable_portion: string;
}

/** 대시보드 첫 화면에 필요한 참조 데이터(설정/순자산/목표/저축상품/유저)를 한 번에 묶어
 * 조회하는 GET /dashboard/bootstrap의 응답. dashboard/cashflow-plan/events/notifications는
 * 갱신 주기가 달라 포함하지 않는다. */
export interface DashboardBootstrapOut {
  settings: SettingsOut;
  net_worth: NetWorthOut;
  goals: FinancialGoalOut[];
  savings_products: SavingsProductOut[];
  users: UserOut[];
  /** 일정 리마인더 예약 작업이 하루 넘게 성공하지 않음 — 홈 "자동 작업이 멈췄어요" 배너. 옛 영속 캐시엔 없다(undefined). */
  jobs_stale?: boolean;
  /** 연달아 실패 중인 예약 작업 이름 — 홈 "자동 작업이 계속 실패해요" 배너. 옛 영속 캐시엔 없다. */
  failing_jobs?: string[];
  /** 응답 뒤 서버가 밀린 예약 작업(반복거래 기록 등)을 돌린다 — 홈이 잠시 뒤 거래 관련 캐시를 다시 받는다(`useCatchUpRefresh`). 옛 영속 캐시엔 없다. */
  catch_up_scheduled?: boolean;
}

export interface MonthlyRetrospectiveOut {
  year_month: string;
  start: string;
  end: string;
  totals: TotalsOut;
  owner_totals: OwnerTotalsOut[];
  top_categories: CategoryAmountOut[];
  insights: InsightOut[];
  /** 지난달 계획 대비 실적 — 계획 항목이 없던 달이면 null. */
  plan_summary: CashflowPlanSummaryOut | null;
  /** 예산을 넘긴 카테고리(넘친 금액 큰 순, 최대 2개). */
  overspent_categories: BudgetRowOut[];
}

/** 이번 달 앞으로 쓸 수 있는 돈 — available이 음수면 부족액이고 daily는 null. */
export interface MonthPaceCategoryOut {
  category_id: number;
  name: string;
  /** 이번 달 오늘까지 */
  amount: string;
  /** 지난달 같은 날까지 */
  last_amount: string;
  diff: string;
}

/** 일주일 안에 나갈 돈 때문에 모자라게 될 통장 — `GET /dashboard/low-balance`. */
export interface LowBalanceOut {
  account_id: number;
  account_name: string;
  /** 앱에 적힌 오늘 잔액 */
  balance: string;
  /** 처음 모자라는 날 */
  short_on: string;
  short_by: string;
  outgoing_total: string;
  outgoing_count: number;
  largest_outgoing_name: string;
}

/** 지난달 같은 날까지와 견준 이번 달 생활비(변동 지출) — `GET /dashboard/month-pace`, 월초 이틀·지난달 기록이 없으면 null. */
export interface MonthPaceOut {
  year_month: string;
  day: number;
  /** 지난달 견준 날(지난달이 짧으면 말일) */
  last_day: number;
  this_total: string;
  last_total: string;
  diff: string;
  increases: MonthPaceCategoryOut[];
}

/** 이번 주 생활비 — 이번 달 변동비 예산(계획, 없으면 직전 3개월 평균)을 남은 날에 나눈 이번 주(월~일, 이번 달 안으로
 * 자름) 몫. 몫은 주 시작 시점에 고정이라 이번 주에 더 써도 그대로고 `left`가 준다(음수 = 넘침). */
export interface WeekBudgetOut {
  basis: "plan" | "average";
  week_start: string;
  week_end: string;
  month_budget: string;
  budget: string;
  spent: string;
  left: string;
  /** 오늘 포함 이번 주 남은 날 */
  days_left: number;
  /** 남은 돈이 0 이하면 null */
  daily_left: string | null;
}

/** 그 달 생활비(변동·비정기 지출)를 안 쓴 날 — 이번 달은 어제까지, 가구 첫 거래 전 날 제외. */
export interface NoSpendPreviousOut {
  count: number;
  /** 지난달 센 날 수 — 첫 거래 전 날이 빠져 이번 달과 다를 수 있다. */
  counted_days: number;
}

export interface NoSpendOut {
  year_month: string;
  days: string[];
  count: number;
  counted_days: number;
  /** 지난달 같은 기간 — 셀 날이 없으면 null. */
  previous: NoSpendPreviousOut | null;
}

export interface MonthOutlookOut {
  year_month: string;
  expected_income: string;
  spent: string;
  saved: string;
  remaining_fixed: string;
  remaining_flexible: string;
  remaining_irregular: string;
  remaining_savings: string;
  available: string;
  days_left: number;
  daily: string | null;
}

/** 다가오는 큰 지출 — plan=연간계획, recurring=매년 반복거래(날짜 있음), insurance=연납 보험의 갱신(날짜 있음), last_year=작년 같은 달에 쓴 비정기 지출 */
export type UpcomingExpenseSource = "plan" | "recurring" | "insurance" | "last_year";

export interface UpcomingExpenseOut {
  source: UpcomingExpenseSource;
  name: string;
  amount: string;
  category_id: number | null;
  due_date: string | null;
  /** last_year만 — 작년에 가장 크게 쓴 것의 메모 */
  memo: string | null;
  /** insurance·last_year만 — add=계획에 바로 넣기, start_plan=그해 계획이 비어 새해 계획부터, null=그 달 계획에 이미 금액이 있음 */
  plan_action: "add" | "start_plan" | null;
}

export interface UpcomingExpenseMonthOut {
  year_month: string;
  total: string;
  items: UpcomingExpenseOut[];
}

export interface UpcomingExpensesOut {
  /** 다음 달부터 석 달 중 큰 지출이 있는 달만 */
  months: UpcomingExpenseMonthOut[];
  total: string;
  monthly_reserve: string;
}

/** 월말 정리 한 단계의 이름 — 화면에 보이는 순서와 같다. */
export type MonthCloseStepKey = "estimated" | "duplicates" | "balances" | "settlement" | "next_plan";
/** `skip`은 이 가구엔 해당 없음(두 사람이 아님·통장 없음). */
export type MonthCloseStepStatus = "todo" | "done" | "skip";
/** 다음 달 계획을 채우는 방법 — 이번 달 계획 옮기기 / 새해 계획 마법사 / 계획 화면에서 직접. */
export type MonthClosePlanAction = "copy_previous_month" | "new_year_wizard" | "open_plan";

export interface MonthCloseStepOut {
  key: MonthCloseStepKey;
  status: MonthCloseStepStatus;
  /** 남은 건수(예상 금액 거래·두 번 적은 쌍·안 맞춘 통장), 정산은 남았으면 1 */
  count: number;
  /** 정산에서 보낼 돈(남았을 때만) */
  amount: string | null;
  /** next_plan이 todo일 때만 */
  action: MonthClosePlanAction | null;
}

/** 월말 정리 — `GET /dashboard/month-close`. 달을 안 주면 1~7일엔 지난달, 그 뒤엔 이번 달. */
export interface MonthCloseOut {
  year_month: string;
  next_year_month: string;
  steps: MonthCloseStepOut[];
  /** todo인 단계 수 */
  remaining: number;
}
