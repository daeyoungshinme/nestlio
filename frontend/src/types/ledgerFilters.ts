/** 가계부 목록 필터 값 — 필터 바(TransactionFilterBar)와 필터 로직(useLedgerFilters)이 공유한다. */
export type TopFilter = "all" | "income" | "expense" | "savings";
export type ExpenseTypeFilter = "all" | "fixed" | "variable" | "irregular";
/** "all" | "shared"(공통 — 쓴 사람 지정 없음) | 사용자 id. 기준은 기록자가 아니라 실제로 쓴 사람(owner_user_id). */
export type UserFilter = string;
export const SHARED_OWNER_FILTER = "shared";
/** "all" | `card:<id>` | `account:<id>` — 계좌는 그 계좌에서 빠져나간 거래(그 계좌를 결제계좌로 둔 카드 거래 포함). */
export type PaymentFilter = string;
/** "all" | 거래 출처(화면 입력·CSV 가져오기·반복거래). */
export type SourceFilter = "all" | "manual" | "import" | "recurring";
