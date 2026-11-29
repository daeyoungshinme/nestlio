/** 가계부 목록 필터 값 — 필터 바(TransactionFilterBar)와 필터 로직(useLedgerFilters)이 공유한다. */
export type TopFilter = "all" | "income" | "expense" | "savings";
export type ExpenseTypeFilter = "all" | "fixed" | "variable" | "irregular";
/** "all" | "shared"(공통 — 쓴 사람 지정 없음) | 사용자 id. 기준은 기록자가 아니라 실제로 쓴 사람(owner_user_id). */
export type UserFilter = string;
export const SHARED_OWNER_FILTER = "shared";
