/** 절감 점검·보험 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */

// --- 절감 점검 (GET /reports/savings-review, /insurance-policies) ---

export type InsightSeverityLevel = "info" | "warning" | "critical";

export type SavingOpportunityRule =
  | "trend_up"
  | "benchmark_excess"
  | "chronic_overrun"
  | "small_frequent"
  | "subscription"
  | "unregistered_recurring"
  | "price_increase";

/** 거래 메모로 묶은 가게별 지출. `name`은 가계부 검색어로도 쓴다. */
export interface MerchantSpendingItemOut {
  name: string;
  category_name: string;
  amount: string;
  count: number;
  /** 이 기간에 환불만 있으면 null */
  average_amount: string | null;
}

export interface MerchantSpendingOut {
  date_from: string;
  date_to: string;
  total_expense: string;
  unlabeled_amount: string;
  unlabeled_count: number;
  /** 가게 전체 수 — items는 많이 쓴 순 일부 */
  merchant_count: number;
  items: MerchantSpendingItemOut[];
}

export interface SavingOpportunityOut {
  rule_code: SavingOpportunityRule;
  severity: InsightSeverityLevel;
  category_id: number | null;
  title: string;
  detail: string;
  current_monthly_amount: string;
  estimated_monthly_saving: string;
  related: string[];
}

export interface SpendingReviewOut {
  year_month: string;
  months_analyzed: number;
  items: SavingOpportunityOut[];
  total_estimated_monthly_saving: string;
}

export type InsuranceFindingRule =
  | "insurance_ratio"
  | "indemnity_duplicate"
  | "coverage_overlap"
  | "renewal_soon"
  | "auto_renewal_soon"
  | "renewal_date_passed"
  | "savings_type"
  | "payment_ending"
  | "unregistered_premium"
  | "over_coverage"
  | "coverage_gap"
  | "renewable_rider_share"
  | "rider_premium_mismatch";

export interface InsuranceFindingOut {
  rule_code: InsuranceFindingRule;
  severity: InsightSeverityLevel;
  title: string;
  detail: string;
  estimated_monthly_saving: string;
  policy_ids: number[];
}

export interface InsuredPremiumOut {
  label: string;
  monthly_premium: string;
  count: number;
}

export type CoverageStatus = "over" | "ok" | "gap" | "no_target";

/** 피보험자 × 정액 보장별 합계 가입금액 vs 적정 기준(입력한 특약 기준). coverage는 Coverage 키(백엔드 str). */
export interface CoverageStatusOut {
  insured_label: string;
  coverage: string;
  total_amount: string;
  target_amount: string;
  status: CoverageStatus;
  rider_count: number;
}

export interface TopRiderOut {
  policy_name: string;
  rider_name: string;
  coverage: string;
  monthly_premium: string;
  is_renewable: boolean;
}

export interface InsuranceSummaryOut {
  policies_count: number;
  total_monthly_premium: string;
  protection_monthly_premium: string;
  savings_monthly_premium: string;
  avg_monthly_income: string;
  protection_income_pct: number | null;
  guideline_pct: number;
  by_insured: InsuredPremiumOut[];
  coverage_table: CoverageStatusOut[];
  top_riders: TopRiderOut[];
}

export interface InsuranceReviewOut {
  summary: InsuranceSummaryOut;
  findings: InsuranceFindingOut[];
  total_estimated_monthly_saving: string;
}

export interface SavingsReviewOut {
  year_month: string;
  spending: SpendingReviewOut;
  insurance: InsuranceReviewOut;
  total_estimated_monthly_saving: string;
}

export type PolicyType = "indemnity" | "diagnosis" | "life" | "accident" | "auto" | "home" | "savings" | "other";

export type PaymentFrequency = "monthly" | "yearly";

export type Coverage =
  | "medical_indemnity"
  | "cancer"
  | "stroke"
  | "heart"
  | "surgery"
  | "hospitalization"
  | "death"
  | "disability"
  | "driver"
  | "driver_legal"
  | "liability"
  | "dental";

export type RiderCoverage = Coverage | "other";

export interface InsuranceRiderOut {
  id: number;
  name: string;
  coverage: RiderCoverage;
  coverage_amount: string | null;
  premium: string;
  monthly_premium: string;
  is_renewable: boolean;
  end_date: string | null;
}

export interface InsuranceRiderIn {
  id?: number | null;
  name: string;
  coverage: RiderCoverage;
  coverage_amount?: string | null;
  premium?: string;
  is_renewable?: boolean;
  end_date?: string | null;
}

export interface InsurancePolicyOut {
  id: number;
  name: string;
  insurer: string | null;
  policy_type: PolicyType;
  insured_user_id: string | null;
  insured_name: string | null;
  premium_amount: string;
  payment_frequency: PaymentFrequency;
  monthly_premium: string;
  is_renewable: boolean;
  next_renewal_date: string | null;
  payment_end_date: string | null;
  coverage_end_date: string | null;
  coverages: Coverage[];
  riders: InsuranceRiderOut[];
  riders_monthly_premium: string;
  main_monthly_premium: string;
  recurring_expense_id: number | null;
  memo: string | null;
  is_active: boolean;
  sort_order: number;
  updated_at?: string | null;
}

export interface InsurancePolicyIn {
  name: string;
  insurer?: string | null;
  policy_type: PolicyType;
  insured_user_id?: string | null;
  insured_name?: string | null;
  premium_amount: string;
  payment_frequency?: PaymentFrequency;
  is_renewable?: boolean;
  next_renewal_date?: string | null;
  payment_end_date?: string | null;
  coverage_end_date?: string | null;
  coverages?: Coverage[];
  /** 생략(undefined)하면 기존 특약 유지, []이면 전부 삭제. */
  riders?: InsuranceRiderIn[] | null;
  recurring_expense_id?: number | null;
  memo?: string | null;
}
