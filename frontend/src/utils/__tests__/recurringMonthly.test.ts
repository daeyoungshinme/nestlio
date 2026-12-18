import { describe, expect, it } from "vitest";
import type { RecurringOut } from "@/types";
import { monthlyShare, recurringMonthlyTotals } from "@/utils/recurringMonthly";

const item = (over: Partial<RecurringOut>): RecurringOut =>
  ({
    id: 1,
    name: "x",
    amount: "120000.00",
    type: "expense",
    frequency: "monthly",
    days_of_month: null,
    is_active: true,
    amount_varies: false,
    category: { id: 1, name: "고정비", is_savings: false },
    ...over,
  }) as RecurringOut;

describe("monthlyShare", () => {
  it("매주는 52번을 12달로, 매년은 12로 나누고, 한 달 여러 날은 날 수만큼", () => {
    expect(monthlyShare(item({ frequency: "weekly", amount: "30000" }))).toBe(130000);
    expect(monthlyShare(item({ frequency: "yearly", amount: "240000" }))).toBe(20000);
    expect(monthlyShare(item({ days_of_month: [5, 25], amount: "50000" }))).toBe(100000);
    expect(monthlyShare(item({ amount: "800000" }))).toBe(800000);
  });
});

describe("recurringMonthlyTotals", () => {
  it("지출·저축·수입을 따로 더하고 꺼진 내역은 뺀다", () => {
    const totals = recurringMonthlyTotals([
      item({ amount: "800000" }),
      item({ amount: "500000", category: { id: 2, name: "적금", is_savings: true } as RecurringOut["category"] }),
      item({ type: "income", amount: "3000000" }),
      item({ amount: "99999", is_active: false }),
    ]);
    expect(totals).toEqual({ expense: 800000, savings: 500000, income: 3000000, approximate: false });
  });

  it("매주·매년이나 금액이 매번 다른 내역이 있으면 어림값이다", () => {
    expect(recurringMonthlyTotals([item({ frequency: "yearly", amount: "100000" })])).toMatchObject({
      expense: 8333,
      approximate: true,
    });
    expect(recurringMonthlyTotals([item({ amount_varies: true })])?.approximate).toBe(true);
  });

  it("켜진 내역이 없으면 null", () => {
    expect(recurringMonthlyTotals([])).toBeNull();
    expect(recurringMonthlyTotals([item({ is_active: false })])).toBeNull();
  });
});
