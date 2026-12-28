/** 설정 — 코칭 기준·용돈·알림 설정·홈 카드·보험 기준·예약 작업·오류 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */

export interface CoachingThresholdsOut {
  savings_rate_warn: number;
  savings_rate_critical: number;
  fixed_cost_ratio_warn: number;
  fixed_cost_ratio_critical: number;
  budget_warn_pct: number;
  budget_critical_pct: number;
  discretionary_ratio_warn: number;
  debt_ratio_warn: number;
  benchmark_food_warn_pct: number;
  benchmark_housing_warn_pct: number;
  benchmark_communication_warn_pct: number;
  benchmark_transport_warn_pct: number;
  benchmark_leisure_warn_pct: number;
  benchmark_healthcare_warn_pct: number;
  benchmark_education_warn_pct: number;
  benchmark_insurance_warn_pct: number;
  variable_trend_flag_pct: number;
  goal_pace_info_pct: number;
  goal_pace_critical_pct: number;
  savings_execution_warn_pct: number;
  savings_execution_critical_pct: number;
  emergency_fund_min_months: number;
  emergency_fund_target_months: number;
  /** 큰 지출 알림 — 그 카테고리 최근 6개월 한 번 금액 중앙값의 몇 배 이상이면 배우자에게 알린다. */
  big_expense_multiplier: number;
  /** 큰 지출 알림의 최소 금액(원) — 배수를 넘어도 이보다 작으면 알리지 않는다. */
  big_expense_min_amount: number;
  /** 견줄 거래가 5건 미만인 카테고리에서 큰 지출로 볼 금액(원, 0이면 알리지 않음). */
  big_expense_no_history_amount: number;
}

export type CoachingThresholdsIn = CoachingThresholdsOut;

/** 사람별 월 용돈액(0 = 용돈 예산 안 씀). */
export interface AllowanceOut {
  user_id: string;
  display_name: string;
  amount: string;
  /** 남은 용돈(넘쳤으면 모자란 만큼)을 다음 달 용돈에 더한다. */
  rollover: boolean;
}

export interface AllowanceItemIn {
  user_id: string;
  amount: string;
  /** 생략하면 그대로 */
  rollover?: boolean | null;
}

export interface AllowancesIn {
  items: AllowanceItemIn[];
}

/** 그 달 용돈 대비 실적 — 쓴 돈은 그 사람이 쓴 변동·비정기 지출(공통·고정비·저축 제외). */
export interface AllowanceStatusOut {
  user_id: string;
  display_name: string;
  /** 이번 달 용돈 — 이월을 켰으면 정한 용돈 + 이월액(0원 아래로 안 내려감) */
  allowance: string;
  /** 설정에서 정한 월 용돈. 배포 직후의 옛 캐시에는 없을 수 있다 */
  base_allowance?: string;
  /** 지난달에서 넘어온 금액(남았으면 +, 넘쳤으면 −) — 이월을 끈 사람은 null. 옛 캐시에는 없을 수 있다 */
  carried?: string | null;
  spent: string;
  remaining: string;
  pct: number;
  status: "ok" | "warn" | "critical";
}

export interface NotificationPrefsOut {
  email_weekly: boolean;
  email_monthly: boolean;
  threshold_alert: boolean;
  goal_milestone: boolean;
  challenge_success: boolean;
  event_reminder: boolean;
  savings_pace_reminder: boolean;
  settlement_reminder: boolean;
  insurance_renewal: boolean;
  recurring_reminder: boolean;
  savings_maturity: boolean;
  loan_maturity: boolean;
  low_balance: boolean;
  deduction_deadline: boolean;
  partner_saving: boolean;
  partner_daily_spending: boolean;
  todo: boolean;
  transaction_question: boolean;
  big_expense: boolean;
  gift_event_upcoming: boolean;
  /** 함께 사기 목록 — 배우자가 올리거나 내 물건에 의견을 남기면. */
  wish_item: boolean;
}

export type NotificationPrefsIn = NotificationPrefsOut;

export interface SettingsOut {
  google_connected: boolean;
  notify_emails: string[];
  coaching_thresholds: CoachingThresholdsOut;
  notification_prefs: NotificationPrefsOut;
  couple_photo_url: string | null;
  insurance_targets: InsuranceTargetsOut;
  insurance_over_coverage_tolerance_pct: number;
  /** 요청한 사람이 홈에서 숨긴 카드(사람마다 다르다). 라벨은 `constants/homeCards.ts`. */
  home_hidden_cards: HomeCardId[];
}

/** 홈에서 각자 숨길 수 있는 카드 — 백엔드 `app/schemas/settings.HomeCardId`. */
export type HomeCardId =
  | "retrospective"
  | "settlement"
  | "questions"
  | "gift_followup"
  | "low_balance"
  | "maturity"
  | "card_target"
  | "upcoming_expense"
  | "month_close"
  | "today_schedule"
  | "todos"
  | "allowance"
  | "coaching"
  | "review_links";

export interface HomeCardsIn {
  hidden: HomeCardId[];
}

/** 정액 보장별 적정 가입금액(원, 입원일당은 1일 금액). "0"이면 기준 없음. */
export interface InsuranceTargetsOut {
  cancer: string;
  stroke: string;
  heart: string;
  hospitalization: string;
  death: string;
  disability: string;
}

export type InsuranceTargetsIn = InsuranceTargetsOut;

export interface NotifyEmailsIn {
  emails: string[];
}

export interface TestEmailResultOut {
  sent: boolean;
  message: string;
}

/** 예약 작업 하나의 마지막 실행 기록(`GET /settings/jobs`) — 한 번도 돌지 않았으면 시각이 전부 null. */
export interface JobStatusOut {
  job_name: string;
  last_started_at: string | null;
  last_succeeded_at: string | null;
  last_failed_at: string | null;
  last_error: string | null;
  /** 마지막 성공 뒤 연달아 실패한 횟수(성공하면 0) */
  consecutive_failures: number;
}

/** 처리 안 된 서버 오류·실패한 예약 작업 한 종류(`GET /settings/errors`) — `source`는 "GET /api/v1/…" 경로 템플릿 또는 "job:<잡 이름>". */
export interface ErrorEventOut {
  id: number;
  source: string;
  error_type: string;
  last_message: string;
  last_request_id: string | null;
  count: number;
  first_seen_at: string;
  last_seen_at: string;
}
