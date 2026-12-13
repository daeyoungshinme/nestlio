import type { HousingDeductionEstimateOut } from "@/types";
import { formatKrw } from "@/utils/format";

/** 청약저축을 더 넣었을 때의 안내 — 전세대출만 있는 집에 청약 가입을 권하지 않게 청약저축이 있을 때만 부른다. */
export function housingDeductionAdvice(estimate: HousingDeductionEstimateOut): string {
  if (estimate.subscription_eligible === false) return "총급여가 7천만원을 넘어 청약저축은 공제되지 않아요.";
  if (Number(estimate.subscription_room) <= 0) return "청약저축으로 더 늘릴 수 있는 공제는 없어요.";
  return `12월 31일까지 청약저축에 ${formatKrw(estimate.subscription_room)} 더 넣으면 공제액이 ${formatKrw(estimate.extra_deduction)} 늘어요.`;
}
