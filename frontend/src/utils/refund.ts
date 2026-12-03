import type { TransactionOut } from "@/types";

/** 환불·취소 — 금액이 음수인 지출(CSV로 들어온 환불은 `refund_of_id`가 없어 부호로 판단한다). */
export function isRefund(tx: { type: string; amount: string }): boolean {
  return tx.type === "expense" && Number(tx.amount) < 0;
}

/** 이 거래에 더 기록할 수 있는 환불 금액 — 저축이 아닌 지출만, 아니면 0. */
export function refundableAmount(tx: TransactionOut): number {
  if (tx.type !== "expense" || isRefund(tx) || tx.category.is_savings || tx.savings_product_id) return 0;
  return Math.max(Number(tx.amount) - Number(tx.refunded_amount), 0);
}

/** 금액 앞에 붙일 부호 — 환불은 돈이 돌아온 것이라 "+". 금액은 `absAmount`로 부호 없이 적는다. */
export function amountSign(tx: { type: string; amount: string }): "+" | "-" {
  return tx.type === "income" || isRefund(tx) ? "+" : "-";
}

export function absAmount(amount: string): string {
  return amount.startsWith("-") ? amount.slice(1) : amount;
}
