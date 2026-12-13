import { apiGet, apiPost, apiPut } from "@/api/client";
import type { LoanCreateIn, LoanLinkPastOut, LoanOut, LoanProjectionOut, LoanUpdateIn } from "@/types";

export const fetchLoans = () => apiGet<LoanOut[]>("/loans");

/** `extraMonthly`는 매달 더 갚을 금액(빈 값이면 비교 없음). */
export const fetchLoanProjection = (id: number, extraMonthly: string) =>
  apiGet<LoanProjectionOut>(`/loans/${id}/projection`, { params: { extra_monthly: extraMonthly || undefined } });

export const createLoan = (payload: LoanCreateIn) => apiPost<LoanOut>("/loans", payload);

export const updateLoan = (id: number, payload: LoanUpdateIn) => apiPut<LoanOut>(`/loans/${id}`, payload);

/** 지난 상환 거래를 잔액은 그대로 두고 대출에 연결한다. */
export const linkPastRepayments = (id: number, transactionIds: number[]) =>
  apiPost<LoanLinkPastOut>(`/loans/${id}/link-past`, { transaction_ids: transactionIds });

export const deactivateLoan = (id: number) => apiPost(`/loans/${id}/deactivate`);
