/** 이번 달 계획·연간 계획·예산 행 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */

export type CashflowSection = "income" | "fixed" | "variable" | "irregular";

export interface CashflowPlanItemOut {
  /** AnnualPlanItem.id — 이번 달 계획은 연간계획 항목의 한 달 단면이다(계획 원본은 연간계획 하나). */
  id: number;
  section: CashflowSection;
  year_month: string;
  owner_user_id: string | null;
  name: string;
  amount: string;
  category_id: number | null;
  category_name: string | null;
  category_color: string | null;
  sort_order: number;
  installment_no: number | null;
  installment_total: number | null;
  installment_total_amount: string | null;
  recurring_expense_id: number | null;
  recurring_active: boolean | null;
  /** 이번 달 말고도 다른 달에 금액이 있는 연간계획 항목이면 true — 여기서 바꾸는 금액은 이번 달에만 적용된다. */
  spans_multiple_months: boolean;
}

export interface CashflowPlanItemUpsertIn {
  id?: number | null;
  section: CashflowSection;
  year_month: string;
  owner_user_id?: string | null;
  name: string;
  amount: string;
  category_id?: number | null;
  sort_order?: number;
}

export interface CashflowPlanItemSplitIn {
  section: CashflowSection;
  owner_user_id?: string | null;
  name: string;
  total_amount: string;
  start_year_month: string;
  category_id?: number | null;
  sort_order?: number;
}

export interface CashflowPlanSplitResultOut {
  created: number;
}

export interface CashflowPlanSectionSummaryOut {
  planned: string;
  actual: string | null;
  pct: number | null;
  status: "ok" | "warn" | "critical" | null;
  suggested_amount: string | null;
}

export interface CashflowPlanSummaryOut {
  income: CashflowPlanSectionSummaryOut;
  fixed: CashflowPlanSectionSummaryOut;
  variable: CashflowPlanSectionSummaryOut;
  irregular: CashflowPlanSectionSummaryOut;
  expense_total: string;
  available: string;
}

/** 카테고리별 이번 달/올해 예산(카테고리 태깅 계획 항목 합계) 대비 실적. 구 `/budgets` 응답이
 * `/cashflow-plan`·`/annual-plan` 응답의 `category_budgets`로 흡수됐다. */
export interface BudgetRowOut {
  category_id: number;
  name: string;
  type: "fixed" | "variable" | "irregular";
  color: string;
  budget: string;
  actual: string;
  pct: number;
  status: "ok" | "warn" | "critical";
  suggested_amount: string | null;
  /** 계획에 적은 금액 — `budget`은 여기에 지난달 이월(`carried`)을 더한 이번 달 상한이다. */
  planned_budget: string;
  /** 지난달에서 넘어온 금액(남으면 +, 넘쳤으면 −). 이월을 켜지 않았거나 두 달 중 예산이 없으면 null. */
  carried: string | null;
}

export interface CashflowPlanListOut {
  year_month: string;
  prev_month: string;
  next_month: string;
  items: CashflowPlanItemOut[];
  summary: CashflowPlanSummaryOut;
  category_budgets: BudgetRowOut[];
}

export interface CashflowPlanCopyResultOut {
  copied: number;
}

export interface CashflowPlanLinkRecurringIn {
  recurring_expense_id: number;
  /** 응답으로 돌려받을 이번 달 계획의 월 */
  year_month: string;
}

export interface AnnualPlanItemMonthlyTargetOut {
  year_month: string;
  target_amount: string;
}

export interface AnnualPlanItemMonthlyTargetIn {
  year_month: string;
  target_amount: string;
}

export interface AnnualPlanItemOut {
  id: number;
  year: number;
  section: CashflowSection;
  owner_user_id: string | null;
  name: string;
  category_id: number | null;
  category_name: string | null;
  category_color: string | null;
  sort_order: number;
  updated_at: string;
  start_month: string;
  end_month: string;
  installment_total: number | null;
  installment_total_amount: string | null;
  recurring_expense_id: number | null;
  recurring_active: boolean | null;
  annual_target: string;
  monthly_targets: AnnualPlanItemMonthlyTargetOut[];
}

export type AnnualPlanSeedSource = "previous_year" | "recurring" | "recent_average" | "recent_year_average";

export interface AnnualPlanSeedIn {
  year: number;
  source: AnnualPlanSeedSource;
  /** 미리보기에서 고른 항목의 key — 없으면 전부 */
  keys?: string[] | null;
}

/** 새해 계획 마법사가 만들 항목 하나(저장 전). key는 출처 안에서 고유(`plan:`·`recurring:`·`category:`). */
export interface AnnualPlanSeedCandidateOut {
  key: string;
  section: CashflowSection;
  name: string;
  category_id: number | null;
  owner_user_id: string | null;
  recurring_linked: boolean;
  months: number;
  /** 금액을 채운 달(YYYY-MM) */
  year_months: string[];
  monthly_average: string;
  year_total: string;
}

/** 새해 계획 마법사 미리보기 — `has_items`면 그해에 이미 항목이 있어 저장은 409. */
export interface AnnualPlanSeedPreviewOut {
  year: number;
  source: AnnualPlanSeedSource;
  has_items: boolean;
  items: AnnualPlanSeedCandidateOut[];
}

export interface AnnualPlanItemUpsertIn {
  id: number | null;
  year: number;
  section: CashflowSection;
  owner_user_id: string | null;
  name: string;
  category_id: number | null;
  sort_order: number;
  start_month: string;
  end_month: string;
  monthly_targets: AnnualPlanItemMonthlyTargetIn[];
}

/** 다가오는 큰 지출을 그 달 비정기 계획에 바로 넣기 */
export interface AnnualPlanIrregularMonthIn {
  year_month: string;
  category_id: number;
  amount: string;
}

export interface AnnualPlanSectionMonthOut {
  year_month: string;
  target_amount: string;
  actual: string | null;
  pct: number | null;
  status: "ok" | "warn" | "critical" | null;
}

export interface AnnualPlanSectionSummaryOut {
  section: CashflowSection;
  elapsed_months: number;
  annual_target: string;
  target_to_date: string;
  actual: string;
  pct: number | null;
  annual_pct: number | null;
  status: "ok" | "warn" | "critical" | null;
  monthly: AnnualPlanSectionMonthOut[];
}

export interface AnnualPlanSummaryOut {
  income: AnnualPlanSectionSummaryOut;
  fixed: AnnualPlanSectionSummaryOut;
  variable: AnnualPlanSectionSummaryOut;
  irregular: AnnualPlanSectionSummaryOut;
  expense_total: string;
  available: string;
}

export interface AnnualPlanListOut {
  year: number;
  items: AnnualPlanItemOut[];
  summary: AnnualPlanSummaryOut;
  category_budgets: AnnualCategoryBudgetRowOut[];
}

export interface AnnualCategoryBudgetRowOut {
  category_id: number;
  name: string;
  type: "fixed" | "variable" | "irregular";
  color: string;
  budget: string;
  actual: string;
  pct: number;
  status: "ok" | "warn" | "critical";
}
