import type { RecurringOut } from "@/types";

/** 반복 내역 한 건이 한 달에 차지하는 금액(원, 반올림 전) — 매주는 1년 52번을 12달로, 매년은 12로 나누고, 한 달에 여러 날이면
 * 날 수만큼 곱한다. */
export function monthlyShare(item: Pick<RecurringOut, "amount" | "frequency" | "days_of_month">): number {
  const amount = Number(item.amount);
  if (item.frequency === "weekly") return (amount * 52) / 12;
  if (item.frequency === "yearly") return amount / 12;
  return amount * Math.max(1, item.days_of_month?.length ?? 0);
}

/** 돈이 움직이는 쪽 — 한 달 합계와 관리 시트의 묶음이 같은 기준을 쓴다(저축 카테고리의 지출은 저축). */
export type RecurringFlow = "expense" | "savings" | "income";

export function recurringFlow(item: Pick<RecurringOut, "type" | "category">): RecurringFlow {
  return item.type === "income" ? "income" : item.category?.is_savings ? "savings" : "expense";
}

export interface RecurringMonthlyTotals {
  expense: number;
  savings: number;
  income: number;
  /** 매주·매년이 섞였거나 금액이 매번 다른 내역이 있어 어림값이다 */
  approximate: boolean;
}

/** 켜진 반복 내역의 한 달 기준 합계(원 단위 반올림) — 지출·저축(저축 카테고리)·수입을 따로. 켜진 게 없으면 null. */
export function recurringMonthlyTotals(items: RecurringOut[]): RecurringMonthlyTotals | null {
  const active = items.filter((item) => item.is_active);
  if (active.length === 0) return null;
  const sums = { expense: 0, savings: 0, income: 0 };
  for (const item of active) {
    sums[recurringFlow(item)] += monthlyShare(item);
  }
  return {
    expense: Math.round(sums.expense),
    savings: Math.round(sums.savings),
    income: Math.round(sums.income),
    approximate: active.some((item) => item.frequency !== "monthly" || item.amount_varies),
  };
}
