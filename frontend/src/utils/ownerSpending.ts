import { sumAmounts } from "@/utils/amount";
import { SHARED_OWNER_FILTER } from "@/types/ledgerFilters";
import type { TransactionOut, UserOut } from "@/types";

export interface OwnerSpending {
  /** 가계부 사람 필터 값 — 사용자 id 또는 "shared"(공통). */
  value: string;
  label: string;
  amount: number;
}

/** 지출(저축 제외)을 실제로 쓴 사람(owner_user_id) 기준으로 나눈 합계 — 공통 · 나 · 배우자 순. 가계부 사람 필터와
 * 같은 축이라 칩을 누르면 그 사람 지출만 보인다. 0원인 사람도 보여 준다(누가 안 썼는지도 정보다). */
export function ownerSpending(items: readonly TransactionOut[], users: readonly UserOut[], meId?: string): OwnerSpending[] {
  const expenses = items.filter((tx) => tx.type === "expense" && !tx.category.is_savings);
  const people = [...users].sort((a, b) => Number(b.id === meId) - Number(a.id === meId));
  return [
    {
      value: SHARED_OWNER_FILTER,
      label: "공통",
      amount: sumAmounts(expenses.filter((tx) => tx.owner_user_id === null), (tx) => tx.amount),
    },
    ...people.map((u) => ({
      value: u.id,
      label: u.id === meId ? "나" : u.display_name,
      amount: sumAmounts(expenses.filter((tx) => tx.owner_user_id === u.id), (tx) => tx.amount),
    })),
  ];
}
