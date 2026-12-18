import { describe, expect, it } from "vitest";
import type { RecurringOut, TransactionOut } from "@/types";
import { recurringAmountOffer } from "@/utils/recurringAmountOffer";

const RENT = { id: 5, amount: "800000.00", is_active: true, amount_varies: false, type: "expense" } as RecurringOut;
const TX = {
  id: 1,
  amount: "800000.00",
  type: "expense",
  transaction_date: "2026-08-15",
  recurring_expense_id: 5,
} as TransactionOut;
const raised = { ...TX, amount: "850000.00" };

describe("recurringAmountOffer", () => {
  it("반복 내역이 적은 최근 거래의 금액을 바꾸면 그 반복 내역을 준다", () => {
    expect(recurringAmountOffer(TX, raised, [RENT], "2026-08-20")).toBe(RENT);
  });

  const manual = { ...TX, recurring_expense_id: null };
  it.each([
    ["금액이 그대로", TX, TX, [RENT], "2026-08-20"],
    ["손으로 적은 거래", manual, { ...manual, amount: "850000.00" }, [RENT], "2026-08-20"],
    ["오래된 거래", TX, raised, [RENT], "2026-10-15"],
    ["중지한 반복 내역", TX, raised, [{ ...RENT, is_active: false }], "2026-08-20"],
    ["금액이 매번 다른 반복 내역", TX, raised, [{ ...RENT, amount_varies: true }], "2026-08-20"],
    ["이미 같은 금액", TX, raised, [{ ...RENT, amount: "850000.00" }], "2026-08-20"],
  ])("%s이면 묻지 않는다", (_, before, saved, recurring, today) => {
    expect(
      recurringAmountOffer(before as TransactionOut, saved as TransactionOut, recurring as RecurringOut[], today),
    ).toBeNull();
  });
});
