import { apiGet, apiPost, apiPut } from "@/api/client";
import type {
  RecurringAmountSuggestionOut,
  RecurringCandidateOut,
  RecurringCreateIn,
  RecurringListOut,
  RecurringOut,
  RecurringRecordIn,
  RecurringSkipIn,
  RecurringUpdateIn,
  TransactionOut,
} from "@/types";

export const fetchRecurring = (params?: { include_inactive?: boolean }) =>
  apiGet<RecurringListOut>("/recurring", { params });

/** 금액이 매번 다른 반복거래 중 최근 실제 금액 평균이 예상 금액과 다른 것. */
export const fetchRecurringAmountSuggestions = () =>
  apiGet<RecurringAmountSuggestionOut[]>("/recurring/amount-suggestions");

/** 매달 손으로 적고 있는데 반복 내역으로 등록하지 않은 것. */
export const fetchRecurringCandidates = () => apiGet<RecurringCandidateOut[]>("/recurring/candidates");

export const createRecurring = (payload: RecurringCreateIn) => apiPost<RecurringOut>("/recurring", payload);

export const updateRecurring = (id: number, payload: RecurringUpdateIn) =>
  apiPut<RecurringOut>(`/recurring/${id}`, payload);

export const deactivateRecurring = (id: number) => apiPost<void>(`/recurring/${id}/deactivate`);

export const reactivateRecurring = (id: number) => apiPost<RecurringOut>(`/recurring/${id}/reactivate`);

/** 다음 회차(`due_date`) 하나를 거래 없이 건너뛴다 — 서버의 다음 기한과 다르면 409. */
export const skipNextRecurring = (id: number, payload: RecurringSkipIn) =>
  apiPost<RecurringOut>(`/recurring/${id}/skip-next`, payload);

/** 마지막으로 건너뛴 회차(`due_date`)를 되살린다 — 그 뒤 다음 회차가 기록됐거나 일정이 바뀌었으면 409. */
export const unskipRecurring = (id: number, payload: RecurringSkipIn) =>
  apiPost<RecurringOut>(`/recurring/${id}/unskip`, payload);

/** 다음 회차를 예정일 전에 낸 날짜·금액으로 적는다 — 예정일에는 또 적지 않는다. */
export const recordRecurringEarly = (id: number, payload: RecurringRecordIn) =>
  apiPost<TransactionOut>(`/recurring/${id}/record`, payload);
