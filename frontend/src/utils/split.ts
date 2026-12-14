import type { TransactionOut } from "@/types";
import { refundableAmount } from "@/utils/refund";

/** 카테고리별로 나눌 수 있는 거래 — 저축·대출 상환이 아닌 지출이고 떼어 낼 금액이 남아 있을 때(서버 409 조건과 같다). */
export function canSplit(tx: TransactionOut): boolean {
  return !tx.loan_id && refundableAmount(tx) > 0;
}
