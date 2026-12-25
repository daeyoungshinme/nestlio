/** 대출·상환 전망 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */

export type RepaymentMethod = "equal_payment" | "equal_principal" | "bullet" | "grace_period" | "other";

export interface LoanOut {
  id: number;
  name: string;
  balance: string;
  monthly_payment: string;
  origination_year_month: string | null;
  term_months: number | null;
  /** 거치식에서 이자만 내는 개월 수(대출기간에 포함) */
  grace_months: number | null;
  interest_rate: string | null;
  repayment_method: RepaymentMethod | null;
  /** 전세·월세 보증금 대출 — 갚은 원리금이 소득공제 대상 */
  is_jeonse: boolean;
  sort_order: number;
  is_active: boolean;
  growlio_account_id: string | null;
  auto_sync_enabled: boolean;
  last_synced_at: string | null;
  owner_user_id: string | null;
}

export interface LoanLinkPastIn {
  transaction_ids: number[];
}

export interface LoanLinkPastOut {
  updated: number;
}

export interface LoanScheduleOut {
  payoff_month: string;
  months: number;
  total_interest: string;
  /** 만기에 한꺼번에 갚을 원금 — 없으면 0 */
  balloon: string;
}

export interface LoanExtraScheduleOut extends LoanScheduleOut {
  months_saved: number;
  interest_saved: string;
}

export type LoanProjectionUnavailableReason =
  | "missing_fields"
  | "matured"
  | "payment_too_small"
  | "paid_off";

export type LoanProjectionField =
  | "interest_rate"
  | "monthly_payment"
  | "origination_year_month"
  | "term_months"
  | "grace_months";

/** 상환 전망(추정) — 계산할 수 없으면 `unavailable_reason`만 있고 나머지는 null. */
export interface LoanProjectionOut {
  loan_id: number;
  unavailable_reason: LoanProjectionUnavailableReason | null;
  missing_fields: LoanProjectionField[];
  /** 거치 중이면 거치가 끝난 뒤의 예상 월 납입액 */
  payment_after_grace: string | null;
  next_interest: string | null;
  next_principal: string | null;
  base: LoanScheduleOut | null;
  with_extra: LoanExtraScheduleOut | null;
}

export interface LoanCreateIn {
  name: string;
  balance: string;
  monthly_payment: string;
  origination_year_month?: string | null;
  term_months?: number | null;
  grace_months?: number | null;
  interest_rate?: string | null;
  repayment_method?: RepaymentMethod | null;
  is_jeonse?: boolean;
  owner_user_id?: string | null;
}

/** balance는 직접 고쳤을 때만 보낸다(생략·null이면 그대로) — 폼을 연 사이 상환 거래가 줄인 잔액을 되돌리지 않게. */
export type LoanUpdateIn = Omit<LoanCreateIn, "balance"> & { balance?: string | null };
