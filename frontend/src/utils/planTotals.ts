import { SAVINGS_INVESTMENT_LABEL, SECTIONS } from "@/constants/planSections";
import { pctOf } from "@/utils/format";
import { worseStatus, type PlanStatus } from "@/utils/colors";
import type { CashflowPlanSummaryOut, CashflowSection, SavingsProductPlanListOut } from "@/types";
/** 저축·투자 계획의 저축 + 투자 그룹 합 — 홈 "이번 달 흐름"과 계획 화면(이번 달·연간)이 같은 규칙을 쓴다.
 * 한쪽 실적이라도 없으면(null) 합계 실적도 없음으로 본다 — 0으로 메우면 화면마다 진행률이 달라진다. */
interface GroupActual {
  actual: string | null;
}

export function savingsInvestmentActual(plan: { savings: GroupActual; investment: GroupActual } | undefined): number | null {
  if (!plan || plan.savings.actual === null || plan.investment.actual === null) return null;
  return Number(plan.savings.actual) + Number(plan.investment.actual);
}

export function savingsInvestmentPlanned(plan: { savings: { planned: string }; investment: { planned: string } } | undefined): number {
  return plan ? Number(plan.savings.planned) + Number(plan.investment.planned) : 0;
}

/** 이번 달 흐름의 한 줄 — 수입·고정·변동·비정기 + 저축·투자. */
export interface MonthFlowRow {
  key: CashflowSection | "savings_investment";
  label: string;
  planned: number;
  /** 아직 집계할 실적이 없으면 null */
  actual: number | null;
  pct: number | null;
  status: PlanStatus | null;
}

/** 한 달 계획 대비 실적 5줄 — 홈 "이번 달 흐름"(MonthFlowCard)과 계획 탭 이번 달 섹션 헤더(CashflowPlanMonthView)가 같은
 * 값을 보이도록 한 곳에서 만든다. 저축·투자 계획을 아직 못 받았으면(undefined) 그 줄은 계획 0·상태 없음. */
export function monthFlowRows(
  summary: CashflowPlanSummaryOut,
  savingsPlan: SavingsProductPlanListOut | undefined,
): MonthFlowRow[] {
  const savingsPlanned = savingsInvestmentPlanned(savingsPlan);
  const savingsActual = savingsInvestmentActual(savingsPlan);
  return [
    ...SECTIONS.map(({ key, label }) => ({
      key,
      label,
      planned: Number(summary[key].planned),
      actual: summary[key].actual !== null ? Number(summary[key].actual) : null,
      pct: summary[key].pct,
      status: summary[key].status,
    })),
    {
      key: "savings_investment" as const,
      label: SAVINGS_INVESTMENT_LABEL,
      planned: savingsPlanned,
      actual: savingsActual,
      pct: pctOf(savingsActual, savingsPlanned),
      status: savingsPlan ? worseStatus(savingsPlan.savings.status, savingsPlan.investment.status) : null,
    },
  ];
}
