import { describe, expect, it } from "vitest";
import { absAmount, amountSign, isRefund, refundableAmount } from "@/utils/refund";
import type { TransactionOut } from "@/types";

function tx(overrides: object = {}): TransactionOut {
  return {
    type: "expense",
    amount: "30000.00",
    refunded_amount: "0",
    savings_product_id: null,
    category: { is_savings: false },
    ...overrides,
  } as unknown as TransactionOut;
}

describe("refund", () => {
  it("부호로 환불을 가린다", () => {
    expect(isRefund(tx({ amount: "-1000.00" }))).toBe(true);
    expect(isRefund(tx())).toBe(false);
    expect(amountSign(tx({ amount: "-1000.00" }))).toBe("+");
    expect(amountSign(tx())).toBe("-");
    expect(absAmount("-1000.00")).toBe("1000.00");
  });

  it("남은 금액까지만, 저축 아닌 지출만 환불할 수 있다", () => {
    expect(refundableAmount(tx({ refunded_amount: "10000.00" }))).toBe(20000);
    expect(refundableAmount(tx({ refunded_amount: "30000.00" }))).toBe(0);
    expect(refundableAmount(tx({ amount: "-1000.00" }))).toBe(0);
    expect(refundableAmount(tx({ type: "income" }))).toBe(0);
    expect(refundableAmount(tx({ savings_product_id: 1 }))).toBe(0);
    expect(refundableAmount(tx({ category: { is_savings: true } }))).toBe(0);
  });
});
