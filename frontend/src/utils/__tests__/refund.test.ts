import { describe, expect, it } from "vitest";
import {
  absAmount,
  amountSign,
  hasRefunds,
  isLinkedRefund,
  isRefund,
  netExpenseCompactLabel,
  netExpenseLabel,
  netExpensePct,
  refundableAmount,
} from "@/utils/refund";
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

  it("환불 기록 여부와 원 거래 연결을 가린다", () => {
    expect(hasRefunds(tx({ refunded_amount: "10000.00" }))).toBe(true);
    expect(hasRefunds(tx())).toBe(false);
    expect(isLinkedRefund({ type: "expense", amount: "-1000.00", refund_of_id: 3 })).toBe(true);
    expect(isLinkedRefund({ type: "expense", amount: "-1000.00", refund_of_id: null })).toBe(false); // CSV·원 거래 삭제
    expect(isLinkedRefund({ type: "expense", amount: "1000.00", refund_of_id: null })).toBe(false);
  });

  it("환불이 더 많은 순액은 음수 대신 '환불 N원'", () => {
    expect(netExpenseLabel("-5000.00")).toBe("환불 5,000원");
    expect(netExpenseLabel(12000)).toBe("12,000원");
    expect(netExpenseLabel("0")).toBe("0원");
  });

  it("좁은 자리의 순액은 만원 단위로, 음수면 '환불'로 적고 비율은 0에서 자른다", () => {
    expect(netExpenseCompactLabel("-30000.00")).toBe("환불 3만원");
    expect(netExpenseCompactLabel(1_200_000)).toBe("120만원");
    expect(netExpenseCompactLabel("0")).toBe("0원");
    expect(netExpensePct(-10)).toBe(0);
    expect(netExpensePct(42.5)).toBe(42.5);
  });
});
