/** 거래 — 입력·목록·환불·나누기·CSV 가져오기·두 번 적은 내역·일괄 수정·휴지통 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */
import type { AccountOut, CardOut } from "@/types/accounts";
import type { CategoryOut, CategoryType } from "@/types/categories";
import type { TotalsOut } from "@/types/dashboard";
import type { SavingsProductOut } from "@/types/savings";
import type { TagOut } from "@/types/tags";
import type { UserOut } from "@/types/users";

export type TransactionType = "income" | "expense";

export type PaymentMethod = "cash" | "credit_card" | "debit_card" | "transfer" | "other";

/** 거래에 붙은 지출 묶음 항목(배지·폼 초기값용). */
export interface TransactionProjectItemOut {
  id: number;
  name: string;
  project_id: number;
  project_name: string;
}

export type TransactionSource = "manual" | "import" | "recurring";

/** 외화로 낸 지출의 통화(ISO 4217) — 백엔드 `app/constants/currencies.py`와 같은 값. */
export type ForeignCurrency =
  | "USD"
  | "JPY"
  | "EUR"
  | "CNY"
  | "GBP"
  | "VND"
  | "THB"
  | "TWD"
  | "HKD"
  | "SGD"
  | "PHP"
  | "AUD"
  | "CAD"
  | "NZD"
  | "CHF"
  | "MYR"
  | "IDR";

export interface TransactionOut {
  id: number;
  type: TransactionType;
  amount: string;
  transaction_date: string;
  description: string | null;
  payment_method: PaymentMethod | null;
  account_id: number | null;
  savings_product_id: number | null;
  card_id: number | null;
  category: CategoryOut;
  account: AccountOut | null;
  card: CardOut | null;
  savings_product: SavingsProductOut | null;
  /** 배포 직후의 옛 캐시·구버전 응답에는 없을 수 있다 */
  expense_project_item?: TransactionProjectItemOut | null;
  /** 상환한 대출과 이 거래로 줄어든 원금 — 대출은 있는데 원금이 null이면 잔액은 두고 연결만 한 지난 상환 */
  loan_id?: number | null;
  loan_principal?: string | null;
  user: UserOut;
  owner_user_id: string | null;
  /** 환불(금액이 음수인 지출)의 원 거래. CSV 환불·원 거래를 지운 환불은 null. */
  refund_of_id: number | null;
  /** 이 거래에 기록된 환불 합(양수). */
  refunded_amount: string;
  /** 예상 금액으로 자동 기록돼 아직 확인하지 않음. 배포 직후의 옛 캐시·구버전 응답에는 없을 수 있다 */
  amount_estimated?: boolean;
  /** 외화로 냈으면 통화와 외화 금액(둘 다 있거나 둘 다 null) — 합계는 원화 amount만 본다. 옛 캐시·구버전 응답에는 없다 */
  foreign_currency?: ForeignCurrency | null;
  foreign_amount?: string | null;
  /** 어디서 생겼나 — 화면 입력·CSV 가져오기·반복거래 자동 생성 */
  source: TransactionSource;
  /** 이 거래를 적은 반복 내역(자동 기록·미리 적기). 구버전 응답에는 없다 */
  recurring_expense_id?: number | null;
  /** 이름순. 배포 직후의 옛 캐시·구버전 응답에는 없을 수 있다 */
  tags?: TagOut[];
  created_at: string;
  updated_at: string;
}

/** 환불 기록 — 금액은 양수로 보낸다. */
export interface RefundCreateIn {
  amount: string;
  transaction_date: string;
  description?: string | null;
}

export interface ConfirmAmountIn {
  amount: string;
}

export interface SplitPartIn {
  category_id: number;
  amount: string;
  /** 비우면 원래 내역의 메모 */
  description?: string | null;
}

/** 거래 나누기 — 원래 내역에는 떼어 낸 나머지가 남는다. */
export interface SplitIn {
  /** 화면이 본 원래 금액. 그 사이 바뀌었으면 409 */
  original_amount: string;
  parts: SplitPartIn[];
}

export interface TransactionCreateIn {
  amount: string;
  type: TransactionType;
  category_id: number;
  transaction_date: string;
  description?: string | null;
  payment_method?: PaymentMethod | null;
  account_id?: number | null;
  savings_product_id?: number | null;
  /** 지정하면 account_id·payment_method는 무시되고 카드의 결제계좌·종류로 저장된다 */
  card_id?: number | null;
  /** 지출 묶음 항목. 수정에서 생략하면 기존 연결 유지, null이면 푼다 */
  expense_project_item_id?: number | null;
  /** 상환한 대출 — 이자를 뺀 원금만큼 잔액이 준다. 수정에서 생략하면 유지, null이면 풀고 잔액을 되돌린다 */
  loan_id?: number | null;
  owner_user_id?: string | null;
  /** 태그 이름(없으면 만든다, 최대 10개·30자). 수정에서 생략하면 기존 태그 유지, []이면 모두 뗀다 */
  tags?: string[] | null;
  /** 외화로 냈으면 통화와 외화 금액 — 함께 보내거나 함께 비운다(하나만 보내면 422). 수정에서 둘 다 생략하면 그대로 */
  foreign_currency?: ForeignCurrency | null;
  foreign_amount?: string | null;
}

export type TransactionUpdateIn = TransactionCreateIn;

export interface TransactionListOut {
  items: TransactionOut[];
  totals: TotalsOut;
  /** 기간 없이 검색해 최근 500건만 왔다 — 합계는 전체 기준 */
  truncated: boolean;
}

export interface TransactionFilters {
  date_from?: string;
  date_to?: string;
  category_id?: number;
  type?: TransactionType;
  user_id?: string;
  q?: string;
  /** 실제로 쓴 사람 — 사용자 id 또는 "shared"(공통) */
  owner?: string;
  account_id?: number;
  card_id?: number;
  /** 금액 범위(절댓값 — 환불도 양수로 비교) */
  min_amount?: string;
  max_amount?: string;
  source?: TransactionSource;
  /** true면 저축·투자 거래만, false면 뺀다(가계부의 "저축"/"지출" 구분) */
  savings?: boolean;
  /** 카테고리 유형(고정·변동·비정기) */
  category_type?: CategoryType;
  /** 이 태그가 붙은 거래 */
  tag_id?: number;
}

export interface SkippedRowOut {
  line: number;
  row: string[];
  reason: string;
}

export type AutoCategorySource = "history" | "keyword" | "fallback";

export interface AutoCategorizedRowOut {
  line: number;
  description: string;
  category_name: string;
  source: AutoCategorySource;
}

/** 거래 입력 폼의 메모 자동완성(`GET /transactions/memo-suggestions`) — 예전 메모와 그 메모로 가장 최근에 고른 카테고리. */
export interface MemoSuggestionOut {
  description: string;
  category_id: number;
  /** 최근 1년 그 메모로 적은 건수 */
  count: number;
}

/** 거래 입력 폼의 메모 → 카테고리 제안(`GET /transactions/category-suggestion`, 없으면 null). */
export interface CategorySuggestionOut {
  category_id: number;
  category_name: string;
  source: "history" | "keyword";
}

export interface MergedRowsOut {
  lines: number[];
  description: string;
  amount: string;
}

export interface ImportResultOut {
  created: number;
  skipped: SkippedRowOut[];
  created_ids: number[];
  auto_categorized: AutoCategorizedRowOut[];
  merged: MergedRowsOut[];
  unmatched_accounts: string[];
  unmatched_owners: string[];
  unmatched_cards: string[];
  unmatched_project_items: string[];
  updated: number;
  /** 예상 금액으로 자동 기록된 반복거래에 파일의 실제 금액을 적은 건수. 구버전 응답에는 없다 */
  confirmed?: number;
  /** 가져온 거래와 같은 돈 같은, 곧 자동으로 기록될 반복거래 회차. 구버전 응답에는 없다 */
  upcoming_recurring?: ImportUpcomingRecurringOut[];
}

export interface BulkDeleteResultOut {
  deleted: number;
  failed: number[];
  /** 지운 거래에 연결돼 함께 지운 환불 수 — 지운 거래 목록에서 되살릴 수 있다 */
  refunds_deleted: number;
}

/** 왜 두 번 적은 것 같은지 — 가져온 내역·반복거래와 겹침, 두 사람이 각자 적음, 비슷한 메모로 두 번 적음 */
export type DuplicateReason = "imported" | "recurring" | "both_recorded" | "similar_memo";

/** 두 번 적은 것 같은 거래 쌍(구분·금액이 같다). */
export interface DuplicatePairOut {
  reason: DuplicateReason;
  first: TransactionOut;
  second: TransactionOut;
}

export interface DuplicateListOut {
  /** 최근 날짜부터 일부만 — 정리하면 다음 쌍이 이어서 나온다 */
  pairs: DuplicatePairOut[];
  total: number;
}

export interface DuplicateDismissIn {
  first_id: number;
  second_id: number;
}

/** 거래 여러 건 한꺼번에 고치기 — 보낸 칸만 바뀐다. 카드와 계좌는 하나만 보낸다. */
export interface BulkEditIn {
  transaction_ids: number[];
  category_id?: number | null;
  /** 생략하면 그대로, null이면 공통 */
  owner_user_id?: string | null;
  card_id?: number | null;
  /** 계좌를 고르면 연결돼 있던 카드는 떼어진다 */
  account_id?: number | null;
}

export interface BulkEditOut {
  /** 실제로 바뀐 거래 수 — 이미 그 값이던 거래와 따라간 환불은 세지 않는다 */
  updated: number;
}

/** 되돌릴 수 있는 지운 거래(최근 30일, `GET /transactions/deleted`). id = 지운 거래 id(되돌리면 같은 id로 다시 생긴다). */
export interface DeletedTransactionOut {
  id: number;
  deleted_at: string;
  deleted_by_name: string | null;
  transaction_date: string;
  type: TransactionType;
  amount: string;
  description: string | null;
  category_name: string | null;
}

export interface TransactionRestoreOut {
  transaction: TransactionOut;
  /** 없어졌거나 비활성이라 비우고 되돌린 계좌·저축상품·결제카드 안내 */
  warnings: string[];
}

/** 방금 적은 거래와 같은 돈 같은, 곧 자동으로 기록될 반복거래 회차. */
export interface UpcomingRecurringOut {
  recurring_id: number;
  name: string;
  /** 건너뛸 때 보내는 회차(일정상의 날짜) */
  due_date: string;
  /** 그 회차가 실제로 적힐 날 — 주말·공휴일이면 옮긴 날. 구버전 응답에는 없을 수 있다 */
  post_date?: string;
}

/** 가져온 거래(날짜·메모·금액)와 겹치는 반복거래의 다음 회차. */
export interface ImportUpcomingRecurringOut extends UpcomingRecurringOut {
  transaction_date: string;
  description: string;
  amount: string;
}

/** 거래 확인 요청 — 질문 한 줄. 답은 묻지 않은 사람(배우자)만. */
export interface TransactionQuestionIn {
  body: string;
}

export interface TransactionAnswerIn {
  answer: string;
}

/** 질문이 달린 거래 요약(환불은 음수 금액 그대로). */
export interface TransactionQuestionTxOut {
  id: number;
  transaction_date: string;
  type: string;
  amount: string;
  description: string | null;
  category_name: string;
}

/** 거래 확인 요청 — `GET /transactions/questions`·`/transactions/{id}/question`. 해결 전이면 `resolved_at`이 null. */
export interface TransactionQuestionOut {
  id: number;
  transaction_id: number;
  asked_by_id: string;
  asked_by_name: string;
  body: string;
  answer: string | null;
  answered_by_id: string | null;
  answered_by_name: string | null;
  created_at: string;
  answered_at: string | null;
  resolved_at: string | null;
  transaction: TransactionQuestionTxOut | null;
}
