/** 저축·투자 상품과 그 계획·만기 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */

export type SavingsProductType = "savings" | "investment" | "real_estate" | "emergency_fund";

/** 예금(한 번에 맡김) | 적금(매달 넣음) */
export type DepositKind = "lump" | "installment";

export interface SavingsProductOut {
  id: number;
  name: string;
  current_balance: string;
  monthly_saving_amount: string;
  product_type: SavingsProductType;
  principal_amount: string | null;
  return_amount: string | null;
  return_rate_pct: string | null;
  opened_on: string | null;
  maturity_date: string | null;
  interest_rate: string | null;
  deposit_kind: DepositKind | null;
  pension_type: PensionType | null;
  is_housing_subscription: boolean;
  sort_order: number;
  is_active: boolean;
  growlio_account_id: string | null;
  auto_sync_enabled: boolean;
  last_synced_at: string | null;
  owner_user_id: string | null;
  linked_goal_id: number | null;
  linked_goal_name: string | null;
}

/** 연금저축 | IRP·퇴직연금 본인 납입 — 세액공제 점검 대상 */
export type PensionType = "pension" | "irp";

export interface SavingsProductCreateIn {
  name: string;
  current_balance: string;
  monthly_saving_amount: string;
  product_type: SavingsProductType;
  principal_amount?: string | null;
  owner_user_id?: string | null;
  opened_on?: string | null;
  maturity_date?: string | null;
  interest_rate?: string | null;
  deposit_kind?: DepositKind | null;
  pension_type?: PensionType | null;
  is_housing_subscription?: boolean;
}

/** 단리·일반과세 추정 — principal은 만기까지 넣을 돈을 포함한다. */
export interface MaturityEstimateOut {
  principal: string;
  interest: string;
  interest_after_tax: string;
  total_after_tax: string;
}

export interface SavingsProductMaturityOut {
  product_id: number;
  name: string;
  maturity_date: string;
  days_left: number;
  estimate: MaturityEstimateOut | null;
}

/** `current_balance`를 생략하면 잔액은 그대로 — 폼을 연 사이 기록된 납입을 옛 잔액으로 덮지 않게 바꿨을 때만 보낸다. */
export type SavingsProductUpdateIn = Omit<SavingsProductCreateIn, "current_balance"> & { current_balance?: string };

export interface SavingsProductGrowlioLinkIn {
  growlio_account_id: string | null;
  auto_sync_enabled: boolean;
}

export interface SavingsProductPlanItemOut {
  id: number;
  name: string;
  product_type: "savings" | "investment";
  planned: string;
  actual: string;
  pct: number;
  status: "ok" | "warn" | "critical";
  suggested_monthly_saving_amount: string | null;
}

export interface SavingsProductPlanGroupOut {
  planned: string;
  actual: string | null;
  pct: number | null;
  status: "ok" | "warn" | "critical" | null;
}

export interface SavingsProductPlanListOut {
  year_month: string;
  items: SavingsProductPlanItemOut[];
  savings: SavingsProductPlanGroupOut;
  investment: SavingsProductPlanGroupOut;
}

export interface SavingsProductAnnualPlanItemOut {
  id: number;
  name: string;
  product_type: "savings" | "investment";
  annual_target: string;
  target_to_date: string;
  actual: string;
  pct: number;
  status: "ok" | "warn" | "critical";
}

export interface SavingsProductAnnualPlanGroupOut {
  annual_target: string;
  target_to_date: string;
  actual: string | null;
  pct: number | null;
  annual_pct: number | null;
  status: "ok" | "warn" | "critical" | null;
}

export interface SavingsProductAnnualPlanListOut {
  year: number;
  elapsed_months: number;
  items: SavingsProductAnnualPlanItemOut[];
  savings: SavingsProductAnnualPlanGroupOut;
  investment: SavingsProductAnnualPlanGroupOut;
}

export interface SavingsProductAnnualPlanMonthlyTargetOut {
  year_month: string;
  target_amount: string;
}

export interface SavingsProductAnnualPlanMonthlyTargetIn {
  year_month: string;
  target_amount: string;
}

export interface SavingsProductAnnualPlanDetailOut {
  product_id: number;
  year: number;
  start_month: string;
  end_month: string;
  monthly_targets: SavingsProductAnnualPlanMonthlyTargetOut[];
}

export interface SavingsProductAnnualPlanUpsertIn {
  year: number;
  start_month: string;
  end_month: string;
  monthly_targets: SavingsProductAnnualPlanMonthlyTargetIn[];
}
