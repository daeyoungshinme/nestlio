import { describe, expect, it } from "vitest";
import { ownerSpending } from "@/utils/ownerSpending";
import type { CategoryOut, TransactionOut, UserOut } from "@/types";

const food = { id: 1, is_savings: false } as CategoryOut;
const savings = { id: 2, is_savings: true } as CategoryOut;
const tx = (amount: string, owner: string | null, t: Partial<TransactionOut> = {}) =>
  ({ type: "expense", amount, owner_user_id: owner, category: food, ...t }) as TransactionOut;
const users = [
  { id: "spouse", display_name: "지은" },
  { id: "me", display_name: "대영" },
] as UserOut[];

describe("ownerSpending", () => {
  it("공통 · 나 · 배우자 순으로, 수입·저축은 빼고 쓴 사람 기준으로 합친다", () => {
    const items = [
      tx("10000", "me"),
      tx("5000", "me"),
      tx("20000", null),
      tx("7000", "spouse"),
      tx("3000000", "me", { type: "income" }),
      tx("300000", "me", { category: savings }),
    ];
    expect(ownerSpending(items, users, "me")).toEqual([
      { value: "shared", label: "공통", amount: 20000 },
      { value: "me", label: "나", amount: 15000 },
      { value: "spouse", label: "지은", amount: 7000 },
    ]);
  });
});
