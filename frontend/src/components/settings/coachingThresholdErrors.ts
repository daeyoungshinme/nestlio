import type { CoachingThresholdsOut } from "@/types";

type ThresholdKey = keyof CoachingThresholdsOut;
/** 입력 중인 값 — 비운 칸은 ""로 둔다(Number("")가 0이라 그대로 저장하면 기준이 0%가 된다). */
export type ThresholdDraft = Record<ThresholdKey, number | "">;

/** 낮을수록 나쁜 지표(경고 > 위험)와 높을수록 나쁜 지표(경고 < 위험) — 백엔드 `config.threshold_order_errors`와 같은 쌍. */
const LOWER_IS_WORSE: [ThresholdKey, ThresholdKey, string][] = [
  ["savings_rate_warn", "savings_rate_critical", "저축률"],
  ["goal_pace_info_pct", "goal_pace_critical_pct", "목표 페이스"],
  ["savings_execution_warn_pct", "savings_execution_critical_pct", "저축 실행률"],
];
const HIGHER_IS_WORSE: [ThresholdKey, ThresholdKey, string][] = [
  ["fixed_cost_ratio_warn", "fixed_cost_ratio_critical", "고정비율"],
  ["budget_warn_pct", "budget_critical_pct", "예산"],
];

/** 개월 수 칸 — %가 아니라 1~24(개월). 백엔드 `CoachingThresholdsIn`과 같은 범위. */
export const MONTH_THRESHOLD_KEYS: ThresholdKey[] = ["emergency_fund_min_months", "emergency_fund_target_months"];
export const MONTH_RANGE = { min: 1, max: 24 } as const;

/** 저장 전 검사 — 빈 칸, 범위(% 0~100, 개월 1~24), 경고/위험 순서. 문구 목록이 비면 저장해도 된다. */
export function coachingThresholdErrors(draft: ThresholdDraft): string[] {
  const errors: string[] = [];
  const entries = Object.entries(draft) as [ThresholdKey, number | ""][];
  const isMonth = (key: ThresholdKey) => MONTH_THRESHOLD_KEYS.includes(key);
  if (entries.some(([, v]) => v === "")) errors.push("비어 있는 칸을 채워 주세요.");
  if (entries.some(([k, v]) => v !== "" && !isMonth(k) && (v < 0 || v > 100))) errors.push("0~100 사이로 입력해 주세요.");
  if (entries.some(([k, v]) => v !== "" && isMonth(k) && (v < MONTH_RANGE.min || v > MONTH_RANGE.max || !Number.isInteger(v))))
    errors.push(`비상금 개월 수는 ${MONTH_RANGE.min}~${MONTH_RANGE.max} 사이 정수로 입력해 주세요.`);
  for (const [warn, crit, label] of LOWER_IS_WORSE) {
    const w = draft[warn];
    const c = draft[crit];
    if (w !== "" && c !== "" && !(w > c)) errors.push(`${label}은(는) 경고 값이 위험 값보다 커야 합니다.`);
  }
  for (const [warn, crit, label] of HIGHER_IS_WORSE) {
    const w = draft[warn];
    const c = draft[crit];
    if (w !== "" && c !== "" && !(w < c)) errors.push(`${label}은(는) 경고 값이 위험 값보다 작아야 합니다.`);
  }
  const min = draft.emergency_fund_min_months;
  const target = draft.emergency_fund_target_months;
  if (min !== "" && target !== "" && !(min < target)) errors.push("비상금 개월은(는) 최소 값이 목표 값보다 작아야 합니다.");
  return errors;
}
