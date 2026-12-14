import { describe, expect, it } from "vitest";
import type { CategoryOut, ExpenseProjectOut, LoanOut, SavingsProductOut } from "@/types";
import { repeatFormValues } from "@/utils/repeatTransaction";

const values = {
  amount: "87000",
  category_id: "1",
  transaction_date: "2025-12-01",
  description: "보험료",
  savings_product_id: "2",
  expense_project_item_id: "3",
  loan_id: "4",
  card_id: "9",
  tags: null,
};
const refs = (usable: boolean) => ({
  categories: [{ id: 1, is_active: usable }] as CategoryOut[],
  savingsProducts: (usable ? [{ id: 2 }] : []) as SavingsProductOut[],
  expenseProjects: [{ id: 7, is_active: usable, items: [{ id: 3 }] }] as unknown as ExpenseProjectOut[],
  loans: [{ id: 4, is_active: true, growlio_account_id: null, interest_rate: usable ? "3.5" : null }] as unknown as LoanOut[],
});

describe("repeatFormValues", () => {
  it("날짜만 바꾸고 나머지는 그대로 채운다", () => {
    expect(repeatFormValues(values, "2026-12-14", refs(true))).toEqual({
      ...values,
      transaction_date: "2026-12-14",
      tags: [],
    });
  });

  it("새 거래에 쓸 수 없게 된 것은 비운다", () => {
    expect(repeatFormValues(values, "2026-12-14", refs(false))).toMatchObject({
      amount: "87000",
      category_id: "",
      savings_product_id: "",
      expense_project_item_id: "",
      loan_id: "",
    });
  });

  it("목록을 아직 못 받았으면 그대로 둔다", () => {
    const unknown = { categories: undefined, savingsProducts: undefined, expenseProjects: undefined, loans: undefined };
    expect(repeatFormValues(values, "2026-12-14", unknown)).toMatchObject({ category_id: "1", loan_id: "4" });
  });
});
