import { api, apiDelete, apiGet, apiPost, apiPut } from "@/api/client";
import type {
  BulkDeleteResultOut,
  BulkEditIn,
  BulkEditOut,
  CategoryAmountOut,
  CategorySuggestionOut,
  ConfirmAmountIn,
  DeletedTransactionOut,
  DuplicateDismissIn,
  DuplicateListOut,
  DuplicatePairOut,
  UpcomingRecurringOut,
  ImportResultOut,
  MemoSuggestionOut,
  RefundCreateIn,
  SplitIn,
  TransactionCreateIn,
  TransactionFilters,
  TransactionListOut,
  TransactionOut,
  TransactionRestoreOut,
  TransactionType,
  TransactionUpdateIn,
} from "@/types";

export const fetchTransactions = (filters: TransactionFilters) =>
  apiGet<TransactionListOut>("/transactions", { params: filters });

export const fetchCategoryBreakdown = (filters: {
  date_from: string;
  date_to: string;
  type?: "income" | "expense";
  /** 실제로 쓴 사람 — 사용자 id 또는 "shared"(공통). */
  owner?: string;
}) => apiGet<CategoryAmountOut[]>("/transactions/category-breakdown", { params: filters });

/** 메모 칸에 적는 중인 글자가 들어간 예전 메모(최대 5개). */
export const fetchMemoSuggestions = (params: { type: "income" | "expense"; q: string }) =>
  apiGet<MemoSuggestionOut[]>("/transactions/memo-suggestions", { params });

export const fetchCategorySuggestion = (params: { type: "income" | "expense"; memo: string }) =>
  apiGet<CategorySuggestionOut | null>("/transactions/category-suggestion", { params });

export const fetchRecentTransactions = (params: { type: TransactionType; is_savings?: boolean; limit?: number }) =>
  apiGet<TransactionOut[]>("/transactions/recent-items", { params });

export const fetchTransaction = (id: number) => apiGet<TransactionOut>(`/transactions/${id}`);

export const createTransaction = (payload: TransactionCreateIn) =>
  apiPost<TransactionOut>("/transactions", payload);

export const updateTransaction = (id: number, payload: TransactionUpdateIn) =>
  apiPut<TransactionOut>(`/transactions/${id}`, payload);

export const createRefund = (id: number, payload: RefundCreateIn) =>
  apiPost<TransactionOut>(`/transactions/${id}/refund`, payload);

export const fetchEstimatedTransactions = () => apiGet<TransactionOut[]>("/transactions/estimated");

export const confirmTransactionAmount = (id: number, payload: ConfirmAmountIn) =>
  apiPost<TransactionOut>(`/transactions/${id}/confirm-amount`, payload);

/** 줄어든 원래 내역과 새로 생긴 조각들. */
export const splitTransaction = (id: number, payload: SplitIn) =>
  apiPost<TransactionOut[]>(`/transactions/${id}/split`, payload);

export const deleteTransaction = (id: number) => apiDelete(`/transactions/${id}`);

/** 백엔드 `schemas/transaction.BULK_DELETE_MAX`와 같은 값 — 넘기면 422(`tests/test_dev_tooling.py`가 대조). */
const BULK_DELETE_MAX = 500;
/** 행 수에 비례해 오래 걸리는 가져오기·일괄 삭제용. 기본 15초면 서버는 저장을 마치는데 화면은 실패로 뜬다. */
const BULK_TIMEOUT_MS = 90_000;

/** 상한만큼 나눠 차례로 지운다. 중간에 실패하면 앞 묶음은 이미 지워진 채 거부한다 — 같은 ids로 다시 부르면 지운 id는
 * `failed`로 돌아온다. */
export async function bulkDeleteTransactions(ids: number[]): Promise<BulkDeleteResultOut> {
  const total: BulkDeleteResultOut = { deleted: 0, failed: [], refunds_deleted: 0 };
  for (let start = 0; start < ids.length; start += BULK_DELETE_MAX) {
    const result = await apiPost<BulkDeleteResultOut>(
      "/transactions/bulk-delete",
      { ids: ids.slice(start, start + BULK_DELETE_MAX) },
      { timeout: BULK_TIMEOUT_MS },
    );
    total.deleted += result.deleted;
    total.failed.push(...result.failed);
    total.refunds_deleted += result.refunds_deleted;
  }
  return total;
}

export const bulkEditTransactions = (payload: BulkEditIn) =>
  apiPost<BulkEditOut>("/transactions/bulk-edit", payload, { timeout: BULK_TIMEOUT_MS });

export const fetchTransactionDuplicates = () => apiGet<DuplicateListOut>("/transactions/duplicates");

export const fetchTransactionDuplicate = (id: number) =>
  apiGet<DuplicatePairOut | null>(`/transactions/${id}/duplicate`);

export const fetchUpcomingRecurringMatch = (id: number) =>
  apiGet<UpcomingRecurringOut | null>(`/transactions/${id}/upcoming-recurring`);

export const dismissTransactionDuplicate = (payload: DuplicateDismissIn) =>
  apiPost<void>("/transactions/duplicates/dismiss", payload);

export const fetchDeletedTransactions = () => apiGet<DeletedTransactionOut[]>("/transactions/deleted");

export const restoreDeletedTransaction = (id: number) =>
  apiPost<TransactionRestoreOut>(`/transactions/deleted/${id}/restore`);

export const importTransactionsCsv = (file: File, fallbackCategoryId?: number, projectItemId?: number) => {
  const form = new FormData();
  form.append("file", file);
  if (fallbackCategoryId !== undefined) form.append("fallback_category_id", String(fallbackCategoryId));
  if (projectItemId !== undefined) form.append("project_item_id", String(projectItemId));
  return apiPost<ImportResultOut>("/transactions/import", form, {
    headers: { "Content-Type": "multipart/form-data" },
    timeout: BULK_TIMEOUT_MS,
  });
};

export const fetchTransactionsCsv = (period: { date_from: string; date_to: string }) =>
  api
    .get<Blob>("/transactions/export.csv", { params: period, responseType: "blob" })
    .then((r) => r.data)
    .catch(async (err: unknown) => {
      throw await withJsonErrorBody(err);
    });

/** `responseType: "blob"` 요청은 에러 응답 본문도 Blob으로 온다 — `extractErrorMessage`가 `detail`을 읽을 수 있게
 * JSON으로 풀어 둔다. 풀 수 없으면 원래 에러를 그대로 돌려준다. */
export async function withJsonErrorBody(err: unknown): Promise<unknown> {
  const response = (err as { response?: { data?: unknown } })?.response;
  if (!(response?.data instanceof Blob)) return err;
  try {
    response.data = JSON.parse(await response.data.text());
  } catch {
    // JSON이 아닌 본문(프록시 HTML 등)은 그대로 둔다 — extractErrorMessage가 상태 코드별 문구로 대체한다.
  }
  return err;
}
