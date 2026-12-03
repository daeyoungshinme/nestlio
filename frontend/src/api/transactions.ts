import { api, apiDelete, apiGet, apiPost, apiPut } from "@/api/client";
import type {
  BulkDeleteResultOut,
  CategoryAmountOut,
  CategorySuggestionOut,
  DeletedTransactionOut,
  ImportResultOut,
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

export const fetchCategorySuggestion = (params: { type: "income" | "expense"; memo: string }) =>
  apiGet<CategorySuggestionOut | null>("/transactions/category-suggestion", { params });

export const fetchRecentTransactions = (params: { type: TransactionType; is_savings?: boolean; limit?: number }) =>
  apiGet<TransactionOut[]>("/transactions/recent-items", { params });

export const createTransaction = (payload: TransactionCreateIn) =>
  apiPost<TransactionOut>("/transactions", payload);

export const updateTransaction = (id: number, payload: TransactionUpdateIn) =>
  apiPut<TransactionOut>(`/transactions/${id}`, payload);

export const deleteTransaction = (id: number) => apiDelete(`/transactions/${id}`);

export const bulkDeleteTransactions = (ids: number[]) =>
  apiPost<BulkDeleteResultOut>("/transactions/bulk-delete", { ids });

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
