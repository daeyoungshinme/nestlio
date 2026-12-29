/** 재무 목표·자금원·growlio 목표 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */

export type FundingSourceType = "savings_product" | "account" | "loan";

export interface FundingSourceOut {
  type: FundingSourceType;
  id: number;
  name: string;
  amount: string;
}

export interface FundingSourceIn {
  type: FundingSourceType;
  id: number;
}

/** net_worth = 부부 자산증식 목표(가구 순자산 전체가 진행금액, 가구당 하나).
 * combined = 부부 통합 목표(장기 목표 + 부부 각자의 growlio 투자목표의 합, 가구당 하나). */
export type GoalKind = "goal" | "challenge" | "net_worth" | "combined";

/** kind==="challenge"만 — 금액 챌린지 | 무지출 챌린지(기간 중 생활비를 안 쓴 날 수가 target_days에 닿으면 성공) |
 * 지출 상한 챌린지(묶은 카테고리의 기간 중 지출 합이 상한 required_amount를 넘지 않은 채 기간을 마치면 성공). */
export type ChallengeMetric = "amount" | "no_spend_days" | "category_cap";

/** 부부 통합 목표의 구성 하나. growlio 값이 저장 전이거나 growlio에 목표가 없으면 금액이 null(합계에서 빠짐). */
export interface CombinedMemberOut {
  type: "goal" | "growlio";
  goal_id: number | null;
  user_id: string | null;
  name: string;
  current_amount: string | null;
  required_amount: string | null;
  progress_pct: string | null;
  synced_at: string | null;
  growlio: GrowlioGoalSnapshotOut | null;
}

export interface GoalMonthlyTargetOut {
  year_month: string;
  target_amount: string;
  achieved_amount: string;
  is_achieved: boolean;
  is_auto_computed: boolean;
}

export interface GoalMonthlyTargetIn {
  year_month: string;
  target_amount: string;
}

export interface FinancialGoalOut {
  id: number;
  kind: GoalKind;
  priority: number;
  name: string;
  description: string | null;
  target_age: number | null;
  target_date: string | null;
  required_amount: string;
  monthly_saving_amount: string;
  /** 실제 월 계획액 — 저축·투자 상품이 연동되면 그 상품들의 이번 달 계획 합, 아니면 monthly_saving_amount. */
  planned_monthly_amount: string;
  /** 부부가 기대하는 연 투자수익률(%) — 있으면 eta_with_return_year_month(월 복리 ETA)가 채워진다. */
  expected_annual_return_pct: string | null;
  eta_with_return_year_month: string | null;
  current_amount: string;
  progress_pct: string;
  sort_order: number;
  funding_sources: FundingSourceOut[];
  months_remaining: number | null;
  suggested_monthly_amount: string | null;
  eta_year_month: string | null;
  ahead_behind_months: number | null;
  // 아래 4개는 kind==="challenge"(단기 부부 챌린지)일 때만 의미가 있다.
  start_date: string | null;
  status: "active" | "succeeded";
  /** exceeded: 지출 상한 챌린지가 상한을 넘었다(서버가 매번 계산). */
  effective_status: "active" | "succeeded" | "expired" | "exceeded" | null;
  created_by_id: string | null;
  completed_at: string | null;
  /** 진행금액이 목표금액에 처음 닿은 날(YYYY-MM-DD) — 한 번 채우면 유지된다. */
  achieved_on: string | null;
  /** 보관 시각(goal/challenge만) — 보관된 목표는 목록 기본 보기에서 빠지고, 홈(bootstrap)·코칭·알림엔 백엔드가 아예 싣지 않는다(goal_service.list_goals). */
  archived_at: string | null;
  // kind==="goal"이면서 미연동(funding_sources 없음)일 때 월별 계획을 쓰면 채워진다.
  monthly_targets: GoalMonthlyTargetOut[];
  // kind==="combined"만: 구성과, 현재금액에서 뺀 겹침(growlio 투자자산에 이미 잡힌 구성 목표 자금원).
  combined_members: CombinedMemberOut[];
  overlap_amount: string | null;
  /** kind==="net_worth"만: true면 진행금액에서 부동산과 그 짝 담보대출을 뺀다(growlio 투자자산 기준). */
  exclude_real_estate: boolean;
  /** 무지출 챌린지면 current_amount는 0, progress_pct는 current_days / target_days. 다른 목표는 "amount"·null. */
  challenge_metric: ChallengeMetric;
  target_days: number | null;
  current_days: number | null;
  /** 지출 상한 챌린지만: 묶은 카테고리, 상한까지 남은 돈(0 바닥) — current_amount는 쓴 돈, progress_pct는 쓴 비율. */
  category_ids: number[];
  remaining_amount: string | null;
}

export interface FinancialGoalCreateIn {
  kind?: GoalKind;
  priority: number;
  name: string;
  description?: string | null;
  target_age?: number | null;
  target_date?: string | null;
  required_amount: string;
  monthly_saving_amount: string;
  expected_annual_return_pct?: string | null;
  current_amount?: string;
  funding_sources?: FundingSourceIn[];
  start_date?: string | null;
  monthly_targets?: GoalMonthlyTargetIn[] | null;
  /** kind==="combined"만 — 수정 시 둘 다 생략하면 구성을 그대로 둔다. */
  member_goal_ids?: number[] | null;
  growlio_user_ids?: string[] | null;
  /** kind==="net_worth"만 — 다른 kind는 백엔드가 false로 저장한다. */
  exclude_real_estate?: boolean | null;
  /** kind==="challenge"만 — 무지출 챌린지는 시작일·종료일·target_days 필수(금액 칸은 무시), 만든 뒤 바꿀 수 없다. */
  challenge_metric?: ChallengeMetric;
  target_days?: number | null;
  /** challenge_metric==="category_cap"만 — 묶을 지출 카테고리(하나 이상, 수정 때 생략하면 그대로). */
  category_ids?: number[] | null;
}

/** 종류(kind·challenge_metric)는 만든 뒤 바꾸지 않는다 — target_days는 무지출 챌린지만, 생략하면 그대로. */
export type FinancialGoalUpdateIn = Omit<FinancialGoalCreateIn, "kind" | "challenge_metric">;

export interface GoalArchiveIn {
  release_funding?: boolean;
}

export interface GoalCheerIn {
  emoji: string;
  message?: string | null;
}

export interface GoalCheerOut {
  notification_id: number;
}

export interface GrowlioPerformanceOut {
  xirr_pct: number | null;
  annual_return_pct: number | null;
  cumulative_return_pct: number | null;
  goal_annual_return_pct: number | null;
  return_goal_gap_pct: number | null;
  annual_deposit_goal: number | null;
  annual_deposit_current: number | null;
  deposit_achievement_pct: number | null;
}

export interface GrowlioDepositGuideOut {
  annual_return_pct: number;
  required_monthly_deposit: number | null;
  required_annual_deposit: number | null;
}

export interface GrowlioFeasibilityOut {
  required_return_pct: number | null;
  pv: number;
  n_months: number;
  note: string | null;
  deposit_guide: GrowlioDepositGuideOut[];
}

export interface GrowlioAccountPerformanceOut {
  xirr_pct: number | null;
  current_value_krw: number;
  net_invested_krw: number;
  account_count: number;
}

export interface GrowlioDirectDepositOut {
  month: string;
  amount: string;
}

export interface GrowlioGoalInsightOut {
  performance: GrowlioPerformanceOut;
  feasibility: GrowlioFeasibilityOut | null;
  /** 목표에 연동된 growlio 계좌만의 실적 — 연동이 없거나 growlio가 구버전이면 null. */
  linked_performance: GrowlioAccountPerformanceOut | null;
  /** 연동 계좌의 실제 XIRR로 계산한 예상 도달 달("YYYY-MM"). */
  eta_with_actual_return_year_month: string | null;
  /** 증권사에서 growlio로 직접 들어온 월 순입금(nestlio 가계부에 없는 돈) — 최근 6개월. */
  direct_deposits: GrowlioDirectDepositOut[];
}

/** 지출 상한 챌린지 상한 제안 칩 — 평균보다 off_pct(%)만큼 덜 쓰는 상한(천 원 내림). */
export interface CapSuggestionOptionOut {
  off_pct: 0 | 10 | 20;
  amount: string;
}

/** 고른 카테고리의 지난 3개월 하루 평균 × 챌린지 기간 일수. 기록 있는 달이 없으면 average_amount null·options 빈 목록. */
export interface CapSuggestionOut {
  months_counted: number;
  period_days: number;
  average_amount: string | null;
  options: CapSuggestionOptionOut[];
}

export interface GrowlioGoalSettingsOut {
  is_configured: boolean;
  goal_amount: number | null;
  goal_annual_return_pct: number | null;
  goal_start_date: string | null;
  goal_initial_amount: number | null;
  annual_deposit_goal: number | null;
  annual_dividend_goal: number | null;
}

/** 한 사람의 growlio 투자목표 마지막 저장값 — 금액은 growlio 기준(투자자산은 부동산 제외). */
export interface GrowlioGoalSnapshotOut {
  user_id: string;
  is_configured: boolean;
  goal_amount: string | null;
  investable_assets: string | null;
  monthly_deposit_amount: string | null;
  annual_deposit_goal: string | null;
  annual_deposit_current: string | null;
  annual_dividend_goal: string | null;
  estimated_annual_dividend: string | null;
  goal_annual_return_pct: string | null;
  actual_return_pct: string | null;
  retirement_target_year: number | null;
  synced_at: string;
}
