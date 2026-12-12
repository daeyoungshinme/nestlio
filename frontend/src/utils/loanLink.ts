import type { LoanOut } from "@/types";

/** 상환 거래에 새로 연결할 수 있는 대출인지 — 서버 `loan_repayment_service.is_linkable`과 같은 기준. growlio 담보대출은
 * 동기화가 잔액을 덮어쓰고, 이자율이 없으면 원금을 나눌 수 없다. */
export function isLoanLinkable(loan: LoanOut): boolean {
  return loan.is_active && loan.growlio_account_id === null && loan.interest_rate !== null;
}
