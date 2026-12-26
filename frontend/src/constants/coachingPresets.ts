import type { CoachingThresholdsOut } from "@/types";

/** 프리셋이 건드리지 않는 칸 — 목표 페이스·저축 실행률·지출 증가·비상금 개월·큰 지출 알림은 가구 구성과 무관해 지금 값을 둔다. */
export type PresetExcludedKey =
  | "variable_trend_flag_pct"
  | "goal_pace_info_pct"
  | "goal_pace_critical_pct"
  | "savings_execution_warn_pct"
  | "savings_execution_critical_pct"
  | "emergency_fund_min_months"
  | "emergency_fund_target_months"
  | "big_expense_multiplier"
  | "big_expense_min_amount"
  | "big_expense_no_history_amount";

interface CoachingThresholdPreset {
  key: string;
  label: string;
  values: Omit<CoachingThresholdsOut, PresetExcludedKey>;
}

/** "고급: 코칭 기준값"의 비율·가이드라인 16칸을 한 번에 채우는 프리셋 — 개별 입력 진입장벽을 낮추기 위한
 * 대표 시나리오 3가지. 나머지 칸은 그대로 둔다. 저장은 여전히 사용자가 "저장" 버튼을 눌러야 확정된다. */
export const COACHING_THRESHOLD_PRESETS: CoachingThresholdPreset[] = [
  {
    key: "newlywed",
    label: "신혼부부",
    values: {
      savings_rate_warn: 30,
      savings_rate_critical: 20,
      fixed_cost_ratio_warn: 35,
      fixed_cost_ratio_critical: 45,
      budget_warn_pct: 90,
      budget_critical_pct: 100,
      discretionary_ratio_warn: 12,
      debt_ratio_warn: 30,
      benchmark_food_warn_pct: 13,
      benchmark_housing_warn_pct: 30,
      benchmark_communication_warn_pct: 5,
      benchmark_transport_warn_pct: 10,
      benchmark_leisure_warn_pct: 12,
      benchmark_healthcare_warn_pct: 5,
      benchmark_education_warn_pct: 3,
      benchmark_insurance_warn_pct: 7,
    },
  },
  {
    key: "with_kids",
    label: "자녀 있음",
    values: {
      savings_rate_warn: 15,
      savings_rate_critical: 8,
      fixed_cost_ratio_warn: 45,
      fixed_cost_ratio_critical: 55,
      budget_warn_pct: 85,
      budget_critical_pct: 95,
      discretionary_ratio_warn: 10,
      debt_ratio_warn: 35,
      benchmark_food_warn_pct: 16,
      benchmark_housing_warn_pct: 26,
      benchmark_communication_warn_pct: 6,
      benchmark_transport_warn_pct: 9,
      benchmark_leisure_warn_pct: 7,
      benchmark_healthcare_warn_pct: 8,
      benchmark_education_warn_pct: 18,
      benchmark_insurance_warn_pct: 9,
    },
  },
  {
    key: "retirement_prep",
    label: "은퇴 준비",
    values: {
      savings_rate_warn: 35,
      savings_rate_critical: 25,
      fixed_cost_ratio_warn: 35,
      fixed_cost_ratio_critical: 45,
      budget_warn_pct: 90,
      budget_critical_pct: 100,
      discretionary_ratio_warn: 10,
      debt_ratio_warn: 20,
      benchmark_food_warn_pct: 14,
      benchmark_housing_warn_pct: 24,
      benchmark_communication_warn_pct: 5,
      benchmark_transport_warn_pct: 8,
      benchmark_leisure_warn_pct: 10,
      benchmark_healthcare_warn_pct: 10,
      benchmark_education_warn_pct: 3,
      benchmark_insurance_warn_pct: 10,
    },
  },
];
