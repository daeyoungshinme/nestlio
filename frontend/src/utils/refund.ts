import { formatKrw, formatKrwCompact } from "@/utils/format";
import type { TransactionOut } from "@/types";

/** 이 지출에 환불이 기록돼 있는지. */
export function hasRefunds(tx: { refunded_amount: string }): boolean {
  return Number(tx.refunded_amount) > 0;
}

/** 원 거래가 남아 있는 환불 — 카테고리·쓴 사람·결제수단·지출 묶음은 원 거래를 따라가 따로 바꿀 수 없다(서버 409). */
export function isLinkedRefund(tx: { type: string; amount: string; refund_of_id: number | null }): boolean {
  return isRefund(tx) && tx.refund_of_id !== null;
}

/** 환불을 뺀 지출 순액(카테고리·묶음 항목·하루 합계 등) — 환불이 더 많아 음수면 "환불 N원"으로, 아니면 그대로. */
export function netExpenseLabel(amount: string | number): string {
  const n = Number(amount);
  return n < 0 ? `환불 ${formatKrw(-n)}` : formatKrw(n);
}

/** `netExpenseLabel`의 축약판(만원·억원) — 홈 카드·가계부 요약처럼 좁은 자리. */
export function netExpenseCompactLabel(amount: string | number): string {
  const n = Number(amount);
  return n < 0 ? `환불 ${formatKrwCompact(-n)}` : formatKrwCompact(n);
}

/** 순액으로 낸 사용 비율 — 환불이 더 많아 음수면 0(쓴 게 없다). */
export function netExpensePct(pct: number): number {
  return Math.max(pct, 0);
}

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
