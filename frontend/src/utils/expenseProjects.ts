import { diffAmounts, sumAmounts } from "@/utils/amount";
import type { PlanStatus } from "@/utils/colors";
import type { ExpenseProjectItemOut, ExpenseProjectOwnerOut } from "@/types";
import { meFirst, personLabel } from "@/utils/ownerSpending";

/** 예산 대비 사용액 — 예산을 안 정했으면(0원) null. 예산을 넘겼을 때만 critical. 환불이 더 많아 순액이 음수면 비율은 0. */
export function projectBudgetView(
  spent: string,
  budget: string,
): { pct: number; remaining: number; over: boolean; status: PlanStatus } | null {
  const budgetAmount = Number(budget);
  if (!(budgetAmount > 0)) return null;
  const remaining = diffAmounts(budget, spent);
  const over = remaining < 0;
  return { pct: Math.max((Number(spent) / budgetAmount) * 100, 0), remaining, over, status: over ? "critical" : "ok" };
}

/** 총예산 막대에 섞인, 예산을 정하지 않은 항목의 사용액 — 총사용액은 모든 항목의 합인데 총예산은 예산을 정한 항목의
 * 합이라, 예산 없는 항목에서 쓴 돈이 "초과"로 보인다. 예산을 정한 항목이 하나도 없으면(막대가 없음) 0. */
export function unbudgetedSpent(items: readonly Pick<ExpenseProjectItemOut, "budget_amount" | "spent">[]): number {
  if (!items.some((item) => Number(item.budget_amount) > 0)) return 0;
  return Math.max(
    sumAmounts(
      items.filter((item) => !(Number(item.budget_amount) > 0)),
      (item) => item.spent,
    ),
    0,
  );
}

/** 사람별 합계 — 나 → 배우자 → 공통 순(서버가 공통을 맨 뒤로 준다). */
export function projectOwnerRows(owners: readonly ExpenseProjectOwnerOut[], meId?: string) {
  const rows = owners.map((o) => ({ id: o.owner_user_id ?? "", display_name: o.display_name, amount: o.amount }));
  return meFirst(rows, meId).map((row) => ({ key: row.id || "shared", label: personLabel(row, meId), amount: row.amount }));
}

/** 항목 머리의 건수 — 건수는 지출만 세므로 환불만 묶인 항목은 "0건" 대신 "환불만"(그 항목은 지울 수 없다). */
export function itemCountLabel(item: Pick<ExpenseProjectItemOut, "transaction_count" | "has_transactions">): string {
  return item.transaction_count === 0 && item.has_transactions ? "환불만" : `${item.transaction_count}건`;
}
