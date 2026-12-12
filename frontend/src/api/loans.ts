import { apiGet, apiPost, apiPut } from "@/api/client";
import type { LoanCreateIn, LoanOut, LoanProjectionOut, LoanUpdateIn } from "@/types";

export const fetchLoans = () => apiGet<LoanOut[]>("/loans");

/** `extraMonthly`는 매달 더 갚을 금액(빈 값이면 비교 없음). */
export const fetchLoanProjection = (id: number, extraMonthly: string) =>
  apiGet<LoanProjectionOut>(`/loans/${id}/projection`, { params: { extra_monthly: extraMonthly || undefined } });

export const createLoan = (payload: LoanCreateIn) => apiPost<LoanOut>("/loans", payload);

export const updateLoan = (id: number, payload: LoanUpdateIn) => apiPut<LoanOut>(`/loans/${id}`, payload);

export const deactivateLoan = (id: number) => apiPost(`/loans/${id}/deactivate`);
