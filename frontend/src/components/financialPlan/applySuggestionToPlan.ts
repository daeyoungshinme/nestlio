import type {
  SavingsProductAnnualPlanDetailOut,
  SavingsProductAnnualPlanMonthlyTargetIn,
  SavingsProductAnnualPlanUpsertIn,
} from "@/types";
import { buildYearMonthRange } from "@/utils/monthRange";

/** 저축·투자 상품의 그 해 계획에서 `yearMonth` 한 달만 제안값(`amount`)으로 바꾼 저장 본문.
 *
 * 그 달이 저장된 목록에 없어도 반영한다 — 백엔드 규칙(`savings_product_plan_service._planned_amount`)상 기간 안의 빈
 * 달은 `monthly_saving_amount`, 기간 밖 달은 0으로 계획되고 두 경우 모두 제안이 뜨는데, 목록에 있는 달만 바꾸면 같은
 * 계획을 다시 보내고 성공 토스트만 띄운다. 기간 밖이면 기간을 그 달까지 넓히고, 새로 기간에 들어온 사이 달은 0으로
 * 채운다(안 채우면 `monthly_saving_amount`로 계획돼 다른 달 계획까지 바뀐다). */
export function applySuggestionToPlan(
  plan: Pick<SavingsProductAnnualPlanDetailOut, "year" | "start_month" | "end_month" | "monthly_targets">,
  yearMonth: string,
  amount: string,
): SavingsProductAnnualPlanUpsertIn {
  const start = yearMonth < plan.start_month ? yearMonth : plan.start_month;
  const end = yearMonth > plan.end_month ? yearMonth : plan.end_month;
  const byMonth = new Map(plan.monthly_targets.map((t) => [t.year_month, t.target_amount]));
  for (const ym of buildYearMonthRange(start, end)) {
    const wasInPeriod = ym >= plan.start_month && ym <= plan.end_month;
    if (!wasInPeriod && !byMonth.has(ym)) byMonth.set(ym, "0");
  }
  byMonth.set(yearMonth, amount);
  const monthlyTargets: SavingsProductAnnualPlanMonthlyTargetIn[] = [...byMonth]
    .filter(([ym]) => ym >= start && ym <= end)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([year_month, target_amount]) => ({ year_month, target_amount }));
  return { year: plan.year, start_month: start, end_month: end, monthly_targets: monthlyTargets };
}
