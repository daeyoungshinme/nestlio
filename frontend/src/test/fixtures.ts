/** 페이지 테스트가 함께 쓰는 기본 데이터 — 필요한 칸만 테스트에서 덮어쓴다. */
import type {
  AccountOut,
  CoachingThresholdsOut,
  FinancialGoalOut,
  NetWorthOut,
  SavingsProductOut,
  SettingsOut,
  UserOut,
} from "@/types";

export const ME: UserOut = { id: "u-me", email: "me@example.com", display_name: "민수" };
export const PARTNER: UserOut = { id: "u-partner", email: "partner@example.com", display_name: "지영" };

export const THRESHOLDS: CoachingThresholdsOut = {
  savings_rate_warn: 20,
  savings_rate_critical: 10,
  fixed_cost_ratio_warn: 40,
  fixed_cost_ratio_critical: 50,
  budget_warn_pct: 80,
  budget_critical_pct: 100,
  discretionary_ratio_warn: 15,
  debt_ratio_warn: 30,
  benchmark_food_warn_pct: 15,
  benchmark_housing_warn_pct: 28,
  benchmark_communication_warn_pct: 5,
  benchmark_transport_warn_pct: 10,
  benchmark_leisure_warn_pct: 10,
  benchmark_healthcare_warn_pct: 6,
  benchmark_education_warn_pct: 10,
  benchmark_insurance_warn_pct: 8,
  variable_trend_flag_pct: 20,
  goal_pace_info_pct: 100,
  goal_pace_critical_pct: 70,
  savings_execution_warn_pct: 80,
  savings_execution_critical_pct: 50,
  emergency_fund_min_months: 3,
  emergency_fund_target_months: 6,
  big_expense_multiplier: 3,
  big_expense_min_amount: 100000,
  big_expense_no_history_amount: 500000,
};

export const SETTINGS: SettingsOut = {
  google_connected: true,
  notify_emails: ["me@example.com"],
  coaching_thresholds: THRESHOLDS,
  notification_prefs: {
    email_weekly: true,
    email_monthly: true,
    threshold_alert: true,
    goal_milestone: true,
    challenge_success: true,
    event_reminder: true,
    savings_pace_reminder: true,
    settlement_reminder: true,
    insurance_renewal: true,
    recurring_reminder: true,
    savings_maturity: true,
    loan_maturity: true,
    low_balance: true,
    deduction_deadline: true,
    partner_saving: true,
    partner_daily_spending: false,
    todo: true,
    transaction_question: true,
    big_expense: true,
    gift_event_upcoming: true,
    wish_item: true,
  },
  couple_photo_url: null,
  insurance_targets: { cancer: "0", stroke: "0", heart: "0", hospitalization: "0", death: "0", disability: "0" },
  insurance_over_coverage_tolerance_pct: 50,
  home_hidden_cards: [],
};

/** 대부분의 화면이 읽는 참조 데이터(사용자) — `mockApi({ ...REFERENCE_ROUTES, ... })`. */
export const REFERENCE_ROUTES = {
  "GET /users": [ME, PARTNER],
  "GET /users/me": ME,
};

/** 진행 중인 장기 목표 하나 — `goal({ name: "여행" })`처럼 칸만 바꾼다. */
export function goal(overrides: Partial<FinancialGoalOut> = {}): FinancialGoalOut {
  return {
    id: 7,
    kind: "goal",
    name: "내 집 마련",
    priority: 1,
    required_amount: "10000000",
    current_amount: "3000000",
    progress_pct: "30",
    planned_monthly_amount: "500000",
    funding_sources: [],
    monthly_targets: [
      { year_month: "2026-07", target_amount: "500000", achieved_amount: "200000", is_achieved: false, is_auto_computed: false },
    ],
    achieved_on: null,
    archived_at: null,
    effective_status: null,
    target_date: "2027-12-31",
    suggested_monthly_amount: null,
    combined_members: [],
    ...overrides,
  } as unknown as FinancialGoalOut;
}

export function account(overrides: Partial<AccountOut> = {}): AccountOut {
  return {
    id: 1,
    name: "생활비 통장",
    account_type: "bank",
    initial_balance: "0",
    is_active: true,
    sort_order: 0,
    growlio_account_id: null,
    last_synced_at: null,
    owner_user_id: null,
    role: null,
    ...overrides,
  };
}

export function savingsProduct(overrides: Partial<SavingsProductOut> = {}): SavingsProductOut {
  return {
    id: 1,
    name: "적금",
    current_balance: "1200000",
    monthly_saving_amount: "300000",
    product_type: "savings",
    principal_amount: null,
    return_amount: null,
    return_rate_pct: null,
    opened_on: null,
    maturity_date: null,
    interest_rate: null,
    deposit_kind: null,
    pension_type: null,
    is_housing_subscription: false,
    sort_order: 0,
    is_active: true,
    growlio_account_id: null,
    auto_sync_enabled: false,
    last_synced_at: null,
    owner_user_id: null,
    linked_goal_id: null,
    linked_goal_name: null,
    ...overrides,
  };
}

export const NET_WORTH: NetWorthOut = {
  current: { accounts_total: "2500000", savings_total: "1200000", loans_total: "0", net_worth: "3700000" },
  history: [
    { year_month: "2026-06", accounts_total: "2000000", savings_total: "900000", loans_total: "0", net_worth: "2900000" },
  ],
};
