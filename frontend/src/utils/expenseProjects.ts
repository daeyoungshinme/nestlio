import { diffAmounts } from "@/utils/amount";
import type { PlanStatus } from "@/utils/colors";
import type { ExpenseProjectOwnerOut } from "@/types";
import { meFirst, personLabel } from "@/utils/ownerSpending";

/** 예산 대비 사용액 — 예산을 안 정했으면(0원) null. 예산을 넘겼을 때만 critical. */
export function projectBudgetView(
  spent: string,
  budget: string,
): { pct: number; remaining: number; over: boolean; status: PlanStatus } | null {
  const budgetAmount = Number(budget);
  if (!(budgetAmount > 0)) return null;
  const remaining = diffAmounts(budget, spent);
  const over = remaining < 0;
  return { pct: (Number(spent) / budgetAmount) * 100, remaining, over, status: over ? "critical" : "ok" };
}

/** 사람별 합계 — 나 → 배우자 → 공통 순(서버가 공통을 맨 뒤로 준다). */
export function projectOwnerRows(owners: readonly ExpenseProjectOwnerOut[], meId?: string) {
  const rows = owners.map((o) => ({ id: o.owner_user_id ?? "", display_name: o.display_name, amount: o.amount }));
  return meFirst(rows, meId).map((row) => ({ key: row.id || "shared", label: personLabel(row, meId), amount: row.amount }));
}
