/** app/schemas/*.py를 손으로 옮긴 타입. 백엔드가 안정화되면
 * `npm run generate:api-types` (openapi-typescript)로 자동 생성 타입으로 대체할 수 있다. */

export interface UserOut {
  id: string;
  email: string;
  display_name: string;
}

export interface InviteOut {
  id: string;
  email: string;
  invited_by_id: string;
  created_at: string;
  expires_at: string;
  accepted_at: string | null;
  accept_url: string;
  email_sent: boolean | null;
}

export interface InviteAcceptIn {
  display_name: string;
}

export type CategoryType = "fixed" | "variable" | "irregular";

// app/constants/benchmark_groups.py의 BENCHMARK_GROUPS 키를 손으로 미러링.
export type BenchmarkGroup =
  | "food"
  | "housing"
  | "communication"
  | "transport"
  | "leisure"
  | "healthcare"
  | "education"
  | "insurance"
  | "other";

export interface CategoryOut {
  id: number;
  name: string;
  kind: "income" | "expense";
  type: CategoryType;
  color: string;
  is_active: boolean;
  is_discretionary: boolean;
  is_debt: boolean;
  is_savings: boolean;
  sort_order: number;
  benchmark_group: BenchmarkGroup | null;
  /** 지난달 남은 예산(넘쳤으면 모자란 만큼)을 이번 달 상한에 더한다 — 지출 카테고리만. */
  budget_rollover: boolean;
}

export interface CategoryCreateIn {
  name: string;
  kind: "income" | "expense";
  type: CategoryType;
  color: string;
  benchmark_group?: BenchmarkGroup | null;
  /** 생략하면 서버가 지금 값을 유지한다. */
  budget_rollover?: boolean | null;
}

export type CategoryUpdateIn = CategoryCreateIn;

export type AccountType = "bank" | "cash";

/** 부부 통장 구성에서의 용도 — 백엔드 `app/constants/account_roles.py`. 라벨은 `constants/accounts.ts`. */
export type AccountRole = "salary" | "fixed" | "living" | "allowance" | "other";

export interface AccountOut {
  id: number;
  name: string;
  account_type: AccountType;
  initial_balance: string;
  is_active: boolean;
  sort_order: number;
  growlio_account_id: string | null;
  last_synced_at: string | null;
  owner_user_id: string | null;
  role: AccountRole | null;
}

export interface AccountWithBalanceOut {
  account: AccountOut;
  /** 미래 날짜로 미리 적은 내역까지 든 잔액 */
  balance: string;
  /** 오늘까지의 내역만 본 잔액. 영속 캐시에 남은 옛 응답엔 없다 — `utils/balanceCheck.todayBalance`로 읽는다. */
  today_balance?: string;
}

/** "잔액 맞추기" 한 줄 — `balance`는 오늘까지의 거래로 계산한 잔액(미래 날짜로 적은 거래 제외). */
export interface BalanceCheckOut {
  account_id: number;
  account_name: string;
  balance: string;
  checked_at: string | null;
}

export interface BalanceCheckItemIn {
  account_id: number;
  actual_balance: string;
}

export interface BalanceCheckIn {
  items: BalanceCheckItemIn[];
}

export interface AccountCreateIn {
  name: string;
  account_type: AccountType;
  initial_balance: string;
  owner_user_id?: string | null;
  role?: AccountRole | null;
}

export interface AccountUpdateIn {
  name: string;
  account_type: AccountType;
  /** 오늘 잔액. 생략하면 그대로 — 폼을 연 사이 적힌 거래를 옛 잔액으로 지우지 않게 고쳤을 때만 보낸다. */
  current_balance?: string | null;
  owner_user_id?: string | null;
  /** 생략하면 기존 용도 유지 */
  role?: AccountRole | null;
}

export type CardType = "credit" | "debit";

/** 결제카드 — 가계부에서 고르면 거래의 계좌·결제수단을 결제계좌·종류로 채운다(백엔드가 덮어씀). */
export interface CardOut {
  id: number;
  name: string;
  card_type: CardType;
  payment_account_id: number | null;
  payment_account: AccountOut | null;
  owner_user_id: string | null;
  /** 혜택을 받으려면 한 달에 쓸 금액(실적), 없으면 null */
  monthly_target: string | null;
  is_active: boolean;
  sort_order: number;
}

export interface CardWithUsageOut {
  card: CardOut;
  /** 결제계좌 없이 기록된 이 카드의 거래 수 */
  unlinked_transaction_count: number;
  /** 이 카드로 쓴 돈(환불 차감) — 이번 달은 오늘까지 */
  spent_this_month: string;
  spent_last_month: string;
}

export interface CardCreateIn {
  name: string;
  card_type: CardType;
  payment_account_id?: number | null;
  owner_user_id?: string | null;
  /** 수정에서 생략하면 그대로, null이면 지운다 */
  monthly_target?: string | null;
}

export interface CardUpdateIn extends CardCreateIn {
  /** 결제계좌 없이 기록된 지난 거래에도 결제계좌를 채운다 */
  apply_to_unlinked?: boolean;
}

/** growlio 계좌 가져오기 요청 — 계좌·저축/투자·부동산 가져오기가 백엔드의 같은 GrowlioImportIn을 쓴다. */
export interface GrowlioImportIn {
  growlio_account_ids: string[];
}

export interface TotalsOut {
  income: string;
  expense: string;
  fixed: string;
  variable: string;
  irregular: string;
  savings: string;
}

/** owner_user_id(거래가 실제로 속한 사람, null이면 "공통") 기준 집계 - user_id(기록자) 기준과는
 * 다른 축이다. */
export interface OwnerTotalsOut {
  owner_user_id: string | null;
  display_name: string;
  income: string;
  expense: string;
  savings: string;
  savings_investment: string;
}

export interface CategoryAmountOut {
  category_id: number;
  name: string;
  color: string;
  type: CategoryType;
  amount: string;
}

export interface TrendRowOut {
  year_month: string;
  income: string;
  expense: string;
  fixed: string;
  variable: string;
  irregular: string;
}

export interface InsightOut {
  rule_code: string;
  severity: InsightSeverityLevel;
  message: string;
  /** 카테고리 단위 조언(예산 초과·지출 증가)만 — 링크가 그 카테고리 지출로 간다. */
  category_id: number | null;
  /** 어느 달을 본 조언인지(YYYY-MM). */
  year_month: string | null;
}

export interface OwnerOverspendHighlightOut {
  owner_user_id: string | null;
  display_name: string;
  category_name: string;
  amount: string;
  avg_amount: string;
  delta: string;
}

export interface DashboardOut {
  start: string;
  end: string;
  totals: TotalsOut;
  owner_totals: OwnerTotalsOut[];
  expense_breakdown: CategoryAmountOut[];
  owner_overspend_highlights: OwnerOverspendHighlightOut[];
  trend: TrendRowOut[];
  insights: InsightOut[];
  current_ym: string;
  savings_streak_months: number;
  investable_surplus: string;
  surplus_allocation: SurplusAllocationOut;
  /** 12~1월에 새해(12월 → 이듬해, 1월 → 올해) 연간계획이 비어 있으면 그 해 — 홈 "계획 세우기" 줄. 옛 영속 캐시엔 없다(undefined). */
  plan_year_to_start?: number | null;
  /** 손 입력·CSV 가져오기로 거래를 마지막으로 기록한 날(반복거래 자동 생성 제외) — 홈 `EntryGapLine`. 옛 영속 캐시엔 없다. */
  last_recorded_on?: string | null;
}

export interface SurplusAllocationOut {
  emergency_fund_portion: string;
  investable_portion: string;
}

/** 대시보드 첫 화면에 필요한 참조 데이터(설정/순자산/목표/저축상품/유저)를 한 번에 묶어
 * 조회하는 GET /dashboard/bootstrap의 응답. dashboard/cashflow-plan/events/notifications는
 * 갱신 주기가 달라 포함하지 않는다. */
export interface DashboardBootstrapOut {
  settings: SettingsOut;
  net_worth: NetWorthOut;
  goals: FinancialGoalOut[];
  savings_products: SavingsProductOut[];
  users: UserOut[];
  /** 일정 리마인더 예약 작업이 하루 넘게 성공하지 않음 — 홈 "자동 작업이 멈췄어요" 배너. 옛 영속 캐시엔 없다(undefined). */
  jobs_stale?: boolean;
  /** 연달아 실패 중인 예약 작업 이름 — 홈 "자동 작업이 계속 실패해요" 배너. 옛 영속 캐시엔 없다. */
  failing_jobs?: string[];
  /** 응답 뒤 서버가 밀린 예약 작업(반복거래 기록 등)을 돌린다 — 홈이 잠시 뒤 거래 관련 캐시를 다시 받는다(`useCatchUpRefresh`). 옛 영속 캐시엔 없다. */
  catch_up_scheduled?: boolean;
}

export interface MonthlyRetrospectiveOut {
  year_month: string;
  start: string;
  end: string;
  totals: TotalsOut;
  owner_totals: OwnerTotalsOut[];
  top_categories: CategoryAmountOut[];
  insights: InsightOut[];
  /** 지난달 계획 대비 실적 — 계획 항목이 없던 달이면 null. */
  plan_summary: CashflowPlanSummaryOut | null;
  /** 예산을 넘긴 카테고리(넘친 금액 큰 순, 최대 2개). */
  overspent_categories: BudgetRowOut[];
}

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

/** 거래 태그. 따로 만들지 않고 거래를 저장할 때 이름으로 만든다. */
export interface TagOut {
  id: number;
  name: string;
}

/** 설정 › 태그 목록 — 붙은 거래 수(환불 제외). */
export interface TagListItemOut extends TagOut {
  transaction_count: number;
  /** 붙은 반복거래 수(끈 것 포함) — 삭제·합치기가 함께 떼고 옮긴다 */
  recurring_count: number;
}

export interface TagRenameIn {
  name: string;
}

/** 이 태그로 합친다 — 원래 태그는 지워진다. */
/** 고른 거래들에 태그 하나를 붙이거나 뗀다(최대 500건) — 하나라도 못 바꾸면 아무것도 안 바뀐다. */
/** 부부 정산 — from이 to에게 amount를 보내면 그 달 정산이 끝난다. */
export interface SettlementTransferOut {
  from_user_id: string;
  to_user_id: string;
  amount: string;
}

/** "정산했어요"를 누를 때의 금액 — 그 뒤 거래가 바뀌면 `SettlementOut.remaining`에 차액. */
export interface SettlementSettledOut extends SettlementTransferOut {
  settled_at: string;
  settled_by_user_id: string | null;
}

/** 정산 근거 거래 — 누가 냈고(payer) 누가 얼마를 갚을지(owed_by). 공통이면 절반, 개인 지출이면 전액(환불이면 음수). */
export interface SettlementItemOut {
  transaction_id: number;
  transaction_date: string;
  description: string | null;
  category_name: string;
  amount: string;
  /** 쓴 사람(null = 공통) */
  owner_user_id: string | null;
  payer_user_id: string;
  owed_by_user_id: string;
  owed_amount: string;
}

/** 명의자 없는 계좌·카드 하나 — 그걸로 낸 지출은 공동 돈으로 보고 정산하지 않는다. */
export interface SettlementJointSourceOut {
  kind: "account" | "card";
  id: number;
  name: string;
  count: number;
  amount: string;
}

/** 공통 지출 중 그 사람이 부담하는 % (두 사람 합 100) */
export interface SettlementShareOut {
  user_id: string;
  pct: number;
}

export interface SettlementOut {
  year_month: string;
  /** 가구가 두 사람일 때만 — 아니면 나머지는 비어 있다 */
  available: boolean;
  transfer: SettlementTransferOut | null;
  items: SettlementItemOut[];
  /** 카드·계좌를 안 적어 누가 냈는지 모르는 공통 지출(정산에서 빠진다) */
  unknown_count: number;
  unknown_amount: string;
  /** 명의자 없는 계좌·카드로 낸 지출(정산에서 빠진다) — 금액 큰 순 */
  joint_sources: SettlementJointSourceOut[];
  /** 그 달 공통 지출 부담 비율(기본 반반) */
  shares: SettlementShareOut[];
  /** 그 비율을 정한 달(YYYY-MM) — null이면 정한 적 없음(반반) */
  share_since: string | null;
  settled: SettlementSettledOut | null;
  /** 정산한 뒤 그 달 거래가 바뀌어 더 보낼 돈 */
  remaining: SettlementTransferOut | null;
}

/** 공통 지출 부담 비율을 그 달부터 바꾼다 — user_id의 부담 %, 상대는 100 - pct */
export interface SettlementShareIn {
  year_month: string;
  user_id: string;
  pct: number;
}

/** 화면이 본 금액으로 "정산했어요" — 지금 계산과 다르면 409 */
export interface SettlementSettleIn {
  year_month: string;
  from_user_id: string;
  to_user_id: string;
  amount: string;
}

export interface TagAssignIn {
  transaction_ids: number[];
  name: string;
  action: "add" | "remove";
}

export interface TagAssignOut {
  /** 실제로 바뀐 거래 수(이미 붙어 있거나 없던 거래는 세지 않는다) */
  updated: number;
  tag: TagOut;
}

export interface TagMergeIn {
  target_id: number;
}

/** 기간 안 태그별 합(`GET /tags/summary`). 한 거래에 태그가 여럿이면 각 태그에 모두 더한다. */
export interface TagSummaryOut extends TagOut {
  /** 지출 순액(환불 차감, 저축·투자 제외 — 음수일 수 있다) */
  expense: string;
  savings: string;
  income: string;
  /** 붙은 거래 수(환불 제외) */
  transaction_count: number;
}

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
}

export type TransactionUpdateIn = TransactionCreateIn;

export interface ExpenseProjectItemIn {
  id?: number | null;
  name: string;
  budget_amount?: string;
}

export interface ExpenseProjectIn {
  name: string;
  items: ExpenseProjectItemIn[];
}

export interface ExpenseProjectAssignIn {
  transaction_ids: number[];
  /** null이면 묶음에서 푼다 */
  item_id: number | null;
}

export interface ExpenseProjectAssignOut {
  updated: number;
}

export interface ExpenseProjectItemOut {
  id: number;
  name: string;
  budget_amount: string;
  spent: string;
  transaction_count: number;
  /** 환불만 묶여 건수가 0이어도 true — 이 항목·묶음 삭제는 서버가 409로 막는다 */
  has_transactions: boolean;
}

export interface ExpenseProjectOut {
  id: number;
  name: string;
  is_active: boolean;
  total_budget: string;
  total_spent: string;
  transaction_count: number;
  has_transactions: boolean;
  items: ExpenseProjectItemOut[];
}

export interface ExpenseProjectOwnerOut {
  /** 실제로 쓴 사람, null = 공통 */
  owner_user_id: string | null;
  display_name: string;
  amount: string;
}

export interface ExpenseProjectDetailOut extends ExpenseProjectOut {
  owners: ExpenseProjectOwnerOut[];
  transactions: TransactionOut[];
}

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

export type RecurringFrequency = "weekly" | "monthly" | "yearly";

export interface RecurringOut {
  id: number;
  name: string;
  category_id: number;
  amount: string;
  /** 금액이 매번 다르면 amount는 예상 금액이다. 구버전 응답에는 없을 수 있다 */
  amount_varies?: boolean;
  type: TransactionType;
  frequency: RecurringFrequency;
  day_of_month: number | null;
  days_of_month: number[] | null;
  start_date: string;
  end_date: string | null;
  reminder_days_before: number;
  next_due_date: string;
  /** 회차가 주말·공휴일일 때 옮겨 적는 규칙. 구버전 응답에는 없을 수 있다 */
  holiday_rule?: HolidayRule;
  /** 다음 회차가 실제로 적히는 날(옮기지 않으면 next_due_date). 구버전 응답에는 없을 수 있다 */
  next_post_date?: string;
  /** 되살릴 수 있는 건너뛴 회차. 구버전 응답에는 없을 수 있다 */
  skipped_due_date?: string | null;
  is_active: boolean;
  savings_product_id: number | null;
  loan_id?: number | null;
  /** 자동 생성 거래에 넘기는 결제 칸 — 카드가 있으면 계좌·결제수단은 카드의 결제계좌·종류로 저장된다. */
  account_id: number | null;
  card_id: number | null;
  /** 쓴 사람(null = 공통) */
  owner_user_id: string | null;
  payment_method: PaymentMethod | null;
  /** 자동 생성 거래에 붙일 태그(이름순) */
  tags: TagOut[];
  category: CategoryOut;
}

/** 회차가 주말·공휴일이면 — 그대로 / 다음 평일(자동이체) / 전 평일(월급) */
export type HolidayRule = "none" | "next" | "prev";

export interface RecurringListOut {
  items: RecurringOut[];
  upcoming: RecurringOut[];
}

/** 금액이 매번 다른 반복거래의 예상 금액을 최근 실제 금액 평균으로 바꾸자는 제안. */
export interface RecurringAmountSuggestionOut {
  recurring_id: number;
  name: string;
  /** 지금 예상 금액 */
  amount: string;
  /** 최근 확인된 실제 금액 평균(원 단위) */
  suggested_amount: string;
  /** 평균에 쓴 건수 */
  sample_count: number;
}

/** 매달 손으로 적고 있어 반복 내역으로 등록할 만한 것 — 등록 폼을 이 값으로 채운다. */
export interface RecurringCandidateOut {
  name: string;
  type: TransactionType;
  category_id: number;
  category_name: string;
  /** `amount_varies`면 최근 세 번 평균 */
  amount: string;
  amount_varies: boolean;
  day_of_month: number;
  month_count: number;
  /** 등록하면 처음 기록될 날 */
  start_date: string;
  card_id: number | null;
  account_id: number | null;
  payment_method: PaymentMethod | null;
  owner_user_id: string | null;
  savings_product_id: number | null;
  loan_id: number | null;
  tags: TagOut[];
}

export interface RecurringCreateIn {
  name: string;
  category_id: number;
  amount: string;
  amount_varies?: boolean;
  type: TransactionType;
  frequency: RecurringFrequency;
  days_of_month?: number[] | null;
  start_date: string;
  end_date?: string | null;
  reminder_days_before?: number;
  savings_product_id?: number | null;
  loan_id?: number | null;
  account_id?: number | null;
  card_id?: number | null;
  owner_user_id?: string | null;
  payment_method?: PaymentMethod | null;
  tags?: string[] | null;
  /** 시작일이 지났을 때 지난 회차도 적을지(기본 false — 오늘 이후 첫 회차부터) */
  backfill?: boolean;
  holiday_rule?: HolidayRule;
}

/** 회차 건너뛰기·되살리기 — 화면이 본 회차(서버의 다음 기한·건너뛴 회차와 다르면 409) */
export interface RecurringSkipIn {
  due_date: string;
}

/** 다음 회차 미리 적기 — 실제 낸 날짜(오늘까지)·금액 */
export interface RecurringRecordIn extends RecurringSkipIn {
  amount: string;
  transaction_date: string;
}

export interface RecurringUpdateIn {
  name?: string;
  category_id?: number;
  amount?: string;
  amount_varies?: boolean;
  type?: TransactionType;
  frequency?: RecurringFrequency;
  days_of_month?: number[] | null;
  start_date?: string;
  end_date?: string | null;
  reminder_days_before?: number;
  savings_product_id?: number | null;
  loan_id?: number | null;
  account_id?: number | null;
  card_id?: number | null;
  owner_user_id?: string | null;
  payment_method?: PaymentMethod | null;
  /** 생략하거나 null이면 기존 태그 유지, []이면 모두 뗀다 */
  tags?: string[] | null;
  holiday_rule?: HolidayRule;
}

export interface YearlyMonthRowOut {
  year_month: string;
  income: string;
  expense: string;
  fixed: string;
  variable: string;
  irregular: string;
  savings: string;
}

export interface CategoryBenchmarkRowOut {
  group: BenchmarkGroup;
  label: string;
  amount: string;
  pct: number;
  benchmark_pct: number;
  status: "ok" | "warn";
}

export interface YearlyReportOut {
  year: number;
  prev_year: number;
  next_year: number;
  monthly: YearlyMonthRowOut[];
  totals: TotalsOut;
  breakdown: CategoryAmountOut[];
  benchmark: CategoryBenchmarkRowOut[];
}

export interface CategoryTrendSeriesOut {
  category_id: number | null;
  name: string;
  color: string;
  amounts: string[];
}

export interface CategoryTrendOut {
  months: string[];
  series: CategoryTrendSeriesOut[];
}

export type EventFrequency = "once" | "weekly" | "monthly";

export interface EventOut {
  id: number;
  title: string;
  description: string | null;
  location: string | null;
  all_day: boolean;
  start_at: string;
  end_at: string | null;
  frequency: EventFrequency;
  recurrence_end_date: string | null;
  reminder_minutes_before: number | null;
  creator: UserOut;
  /** 담당자 - null이면 공동(두 사람 모두 담당) */
  assignee: UserOut | null;
  completed_at: string | null;
  occurrence_start: string;
  /** 그 회차가 끝나는 시각(끝을 안 정했으면 null, 옛 응답이면 없음). 종일 일정은 끝나는 날 00:00 */
  occurrence_end?: string | null;
}

export interface RecurringOccurrenceOut {
  recurring_id: number;
  date: string;
}

export interface EventListOut {
  items: EventOut[];
  /** 조회 범위에 회차가 있는 반복 거래(다음 기한이 범위 앞이어도 담긴다) */
  recurring_due: RecurringOut[];
  /** 범위 안의 회차 날짜(다음 기한부터) — 캘린더는 이 날짜로 표시한다 */
  recurring_occurrences: RecurringOccurrenceOut[];
}

export interface EventCreateIn {
  title: string;
  description?: string | null;
  location?: string | null;
  all_day?: boolean;
  start_at: string;
  end_at?: string | null;
  frequency?: EventFrequency;
  recurrence_end_date?: string | null;
  reminder_minutes_before?: number | null;
  assignee_id?: string | null;
}

export type EventUpdateIn = EventCreateIn;

export type TodoFrequency = "once" | "weekly" | "monthly" | "yearly";
export type TodoStatus = "open" | "done";

export interface TodoCompletionOut {
  user: UserOut;
  completed_at: string;
}

export type TodoPriority = "urgent" | "high" | "normal" | "low";

export interface TodoOut {
  id: number;
  title: string;
  memo: string | null;
  due_date: string | null;
  frequency: TodoFrequency;
  creator: UserOut;
  /** 담당자 - null이면 공동(두 사람 모두 담당) */
  assignee: UserOut | null;
  /** 각자 완료 - 켜져 있으면 completions(사람별 체크)에 전원이 있어야 completed_at이 채워진다. */
  each_completes: boolean;
  completions: TodoCompletionOut[];
  /** 우선순위 - 정렬·배지는 utils/todos.ts(sortOpenTodos, TODO_PRIORITY_LABEL). */
  priority: TodoPriority;
  completed_at: string | null;
  completer: UserOut | null;
  created_at: string;
}

export interface TodoCreateIn {
  title: string;
  memo?: string | null;
  due_date?: string | null;
  frequency?: TodoFrequency;
  assignee_id?: string | null;
  each_completes?: boolean;
  priority?: TodoPriority;
}

export type TodoUpdateIn = TodoCreateIn;

export interface CoachingThresholdsOut {
  savings_rate_warn: number;
  savings_rate_critical: number;
  fixed_cost_ratio_warn: number;
  fixed_cost_ratio_critical: number;
  budget_warn_pct: number;
  budget_critical_pct: number;
  discretionary_ratio_warn: number;
  debt_ratio_warn: number;
  benchmark_food_warn_pct: number;
  benchmark_housing_warn_pct: number;
  benchmark_communication_warn_pct: number;
  benchmark_transport_warn_pct: number;
  benchmark_leisure_warn_pct: number;
  benchmark_healthcare_warn_pct: number;
  benchmark_education_warn_pct: number;
  benchmark_insurance_warn_pct: number;
  variable_trend_flag_pct: number;
  goal_pace_info_pct: number;
  goal_pace_critical_pct: number;
  savings_execution_warn_pct: number;
  savings_execution_critical_pct: number;
  emergency_fund_min_months: number;
  emergency_fund_target_months: number;
}

export type CoachingThresholdsIn = CoachingThresholdsOut;

/** 사람별 월 용돈액(0 = 용돈 예산 안 씀). */
export interface AllowanceOut {
  user_id: string;
  display_name: string;
  amount: string;
}

export interface AllowanceItemIn {
  user_id: string;
  amount: string;
}

export interface AllowancesIn {
  items: AllowanceItemIn[];
}

/** 그 달 용돈 대비 실적 — 쓴 돈은 그 사람이 쓴 변동·비정기 지출(공통·고정비·저축 제외). */
export interface AllowanceStatusOut {
  user_id: string;
  display_name: string;
  allowance: string;
  spent: string;
  remaining: string;
  pct: number;
  status: "ok" | "warn" | "critical";
}

/** 이번 달 앞으로 쓸 수 있는 돈 — available이 음수면 부족액이고 daily는 null. */
export interface MonthPaceCategoryOut {
  category_id: number;
  name: string;
  /** 이번 달 오늘까지 */
  amount: string;
  /** 지난달 같은 날까지 */
  last_amount: string;
  diff: string;
}

/** 일주일 안에 나갈 돈 때문에 모자라게 될 통장 — `GET /dashboard/low-balance`. */
export interface LowBalanceOut {
  account_id: number;
  account_name: string;
  /** 앱에 적힌 오늘 잔액 */
  balance: string;
  /** 처음 모자라는 날 */
  short_on: string;
  short_by: string;
  outgoing_total: string;
  outgoing_count: number;
  largest_outgoing_name: string;
}

/** 지난달 같은 날까지와 견준 이번 달 생활비(변동 지출) — `GET /dashboard/month-pace`, 월초 이틀·지난달 기록이 없으면 null. */
export interface MonthPaceOut {
  year_month: string;
  day: number;
  /** 지난달 견준 날(지난달이 짧으면 말일) */
  last_day: number;
  this_total: string;
  last_total: string;
  diff: string;
  increases: MonthPaceCategoryOut[];
}

export interface MonthOutlookOut {
  year_month: string;
  expected_income: string;
  spent: string;
  saved: string;
  remaining_fixed: string;
  remaining_flexible: string;
  remaining_irregular: string;
  remaining_savings: string;
  available: string;
  days_left: number;
  daily: string | null;
}

/** 다가오는 큰 지출 — plan=연간계획, recurring=매년 반복거래(날짜 있음), insurance=연납 보험의 갱신(날짜 있음), last_year=작년 같은 달에 쓴 비정기 지출 */
export type UpcomingExpenseSource = "plan" | "recurring" | "insurance" | "last_year";

export interface UpcomingExpenseOut {
  source: UpcomingExpenseSource;
  name: string;
  amount: string;
  category_id: number | null;
  due_date: string | null;
  /** last_year만 — 작년에 가장 크게 쓴 것의 메모 */
  memo: string | null;
  /** insurance·last_year만 — add=계획에 바로 넣기, start_plan=그해 계획이 비어 새해 계획부터, null=그 달 계획에 이미 금액이 있음 */
  plan_action: "add" | "start_plan" | null;
}

export interface UpcomingExpenseMonthOut {
  year_month: string;
  total: string;
  items: UpcomingExpenseOut[];
}

export interface UpcomingExpensesOut {
  /** 다음 달부터 석 달 중 큰 지출이 있는 달만 */
  months: UpcomingExpenseMonthOut[];
  total: string;
  monthly_reserve: string;
}

/** 통장 구성 추천의 칸 하나(각자 월급·용돈 통장, 공동 고정비·생활비 통장). */
export type AccountStructureSlotStatus = "ok" | "missing" | "optional" | "duplicate";

export interface AccountRefOut {
  id: number;
  name: string;
}

export interface AccountStructureSlotOut {
  role: AccountRole;
  label: string;
  owner_user_id: string | null;
  owner_name: string | null;
  accounts: AccountRefOut[];
  status: AccountStructureSlotStatus;
  hint: string | null;
}

/** 공동 수입으로 먼저 채우고 남아 두 사람이 나눠 낼 몫. */
export interface AccountStructureSharedOut {
  fixed: string;
  living: string;
  savings: string;
  shared_income: string;
}

/** 한 사람이 그 달 각 통장으로 보낼 금액 — remaining이 음수면 부족. */
export interface AccountStructureMemberOut {
  user_id: string;
  display_name: string;
  income: string;
  ratio_pct: number;
  fixed: string;
  living: string;
  savings: string;
  allowance: string;
  shared_total: string;
  remaining: string;
}

export interface EmergencyFundGapOut {
  balance: string;
  target: string;
  target_months: number;
  shortfall: string;
}

/** 수입 비율의 근거 — 그 달 수입 계획 / 직전 3개월 실제 수입 평균 / 똑같이. */
export type IncomeBasis = "plan" | "recent_average" | "equal";

export interface AccountStructureOut {
  year_month: string;
  basis: IncomeBasis;
  shared: AccountStructureSharedOut;
  members: AccountStructureMemberOut[];
  slots: AccountStructureSlotOut[];
  emergency_fund: EmergencyFundGapOut | null;
  notes: string[];
}

/** 연말정산 점검용 사람별 총급여("0" = 미입력)·자녀 수. */
export interface CardDeductionProfileOut {
  user_id: string;
  display_name: string;
  salary: string;
  children: number;
}

export interface CardDeductionProfileItemIn {
  user_id: string;
  salary: string;
  children: number;
}

export interface CardDeductionProfilesIn {
  items: CardDeductionProfileItemIn[];
}

export interface CardDeductionExcludedOut {
  category_name: string;
  amount: string;
}

/** 명의자별 사용 누계 — cash(현금·이체 등)와 excluded(공제 제외로 추정한 카드 결제)는 예상액에 안 들어간다. */
export interface CardDeductionUsageOut {
  credit: string;
  debit: string;
  cash: string;
  excluded_total: string;
  excluded: CardDeductionExcludedOut[];
}

export interface CardDeductionEstimateOut {
  threshold: string;
  remaining_to_threshold: string;
  limit: string;
  deduction: string;
  next_method: "credit" | "debit" | "any";
  credit_room: string;
}

export interface CardDeductionPersonOut extends CardDeductionProfileOut {
  usage: CardDeductionUsageOut;
  estimate: CardDeductionEstimateOut | null;
}

export interface CardDeductionOut {
  year: number;
  rule_registered: boolean;
  as_of: string;
  people: CardDeductionPersonOut[];
  unassigned: CardDeductionUsageOut;
}

/** refund·extra_refund는 지방소득세를 포함해 줄어드는 세금(추정) — 총급여를 모르면 null. */
export interface PensionCreditEstimateOut {
  credited: string;
  room: string;
  pension_room: string;
  refund: string | null;
  extra_refund: string | null;
}

export interface PensionCreditPersonOut {
  user_id: string;
  display_name: string;
  pension_paid: string;
  irp_paid: string;
  estimate: PensionCreditEstimateOut | null;
}

export interface PensionCreditOut {
  year: number;
  rule_registered: boolean;
  can_still_pay: boolean;
  has_products: boolean;
  people: PensionCreditPersonOut[];
  unassigned: string;
}

/** deduction은 돌려받는 세금이 아니라 소득에서 빼 주는 금액. subscription_eligible은 총급여를 모르면 null. */
export interface HousingDeductionEstimateOut {
  subscription_eligible: boolean | null;
  deduction: string;
  limit: string;
  subscription_room: string;
  extra_deduction: string;
}

export interface HousingDeductionPersonOut {
  user_id: string;
  display_name: string;
  subscription_paid: string;
  jeonse_repaid: string;
  estimate: HousingDeductionEstimateOut | null;
}

export interface HousingDeductionOut {
  year: number;
  rule_registered: boolean;
  can_still_pay: boolean;
  has_subscription: boolean;
  has_jeonse: boolean;
  people: HousingDeductionPersonOut[];
  unassigned: string;
}

/** refund는 지방소득세를 포함해 줄어드는 세금(추정). */
export interface MedicalCreditEstimateOut {
  threshold: string;
  remaining_to_threshold: string;
  refund: string;
}

/** 이 사람이 낸 의료비 — own_paid는 본인 것, family_paid는 배우자·공통 것. 총급여를 모르면 estimate가 null. */
export interface MedicalCreditPersonOut {
  user_id: string;
  display_name: string;
  own_paid: string;
  family_paid: string;
  estimate: MedicalCreditEstimateOut | null;
}

export interface MedicalCreditCategoryOut {
  category_name: string;
  amount: string;
}

export interface MedicalCreditOut {
  year: number;
  rule_registered: boolean;
  can_still_pay: boolean;
  people: MedicalCreditPersonOut[];
  unassigned: string;
  categories: MedicalCreditCategoryOut[];
}

export interface NotificationPrefsOut {
  email_weekly: boolean;
  email_monthly: boolean;
  threshold_alert: boolean;
  goal_milestone: boolean;
  challenge_success: boolean;
  event_reminder: boolean;
  savings_pace_reminder: boolean;
  settlement_reminder: boolean;
  insurance_renewal: boolean;
  recurring_reminder: boolean;
  savings_maturity: boolean;
  loan_maturity: boolean;
  low_balance: boolean;
  deduction_deadline: boolean;
  partner_saving: boolean;
  partner_daily_spending: boolean;
  todo: boolean;
}

export type NotificationPrefsIn = NotificationPrefsOut;

export interface SettingsOut {
  google_connected: boolean;
  notify_emails: string[];
  coaching_thresholds: CoachingThresholdsOut;
  notification_prefs: NotificationPrefsOut;
  couple_photo_url: string | null;
  insurance_targets: InsuranceTargetsOut;
  insurance_over_coverage_tolerance_pct: number;
  /** 요청한 사람이 홈에서 숨긴 카드(사람마다 다르다). 라벨은 `constants/homeCards.ts`. */
  home_hidden_cards: HomeCardId[];
}

/** 홈에서 각자 숨길 수 있는 카드 — 백엔드 `app/schemas/settings.HomeCardId`. */
export type HomeCardId =
  | "retrospective"
  | "settlement"
  | "low_balance"
  | "maturity"
  | "card_target"
  | "upcoming_expense"
  | "today_schedule"
  | "todos"
  | "allowance"
  | "coaching"
  | "review_links";

export interface HomeCardsIn {
  hidden: HomeCardId[];
}

/** 정액 보장별 적정 가입금액(원, 입원일당은 1일 금액). "0"이면 기준 없음. */
export interface InsuranceTargetsOut {
  cancer: string;
  stroke: string;
  heart: string;
  hospitalization: string;
  death: string;
  disability: string;
}

export type InsuranceTargetsIn = InsuranceTargetsOut;

export interface NotifyEmailsIn {
  emails: string[];
}

export interface TestEmailResultOut {
  sent: boolean;
  message: string;
}

export type CashflowSection = "income" | "fixed" | "variable" | "irregular";

export interface CashflowPlanItemOut {
  /** AnnualPlanItem.id — 이번 달 계획은 연간계획 항목의 한 달 단면이다(계획 원본은 연간계획 하나). */
  id: number;
  section: CashflowSection;
  year_month: string;
  owner_user_id: string | null;
  name: string;
  amount: string;
  category_id: number | null;
  category_name: string | null;
  category_color: string | null;
  sort_order: number;
  installment_no: number | null;
  installment_total: number | null;
  installment_total_amount: string | null;
  recurring_expense_id: number | null;
  recurring_active: boolean | null;
  /** 이번 달 말고도 다른 달에 금액이 있는 연간계획 항목이면 true — 여기서 바꾸는 금액은 이번 달에만 적용된다. */
  spans_multiple_months: boolean;
}

export interface CashflowPlanItemUpsertIn {
  id?: number | null;
  section: CashflowSection;
  year_month: string;
  owner_user_id?: string | null;
  name: string;
  amount: string;
  category_id?: number | null;
  sort_order?: number;
}

export interface CashflowPlanItemSplitIn {
  section: CashflowSection;
  owner_user_id?: string | null;
  name: string;
  total_amount: string;
  start_year_month: string;
  category_id?: number | null;
  sort_order?: number;
}

export interface CashflowPlanSplitResultOut {
  created: number;
}

export interface CashflowPlanSectionSummaryOut {
  planned: string;
  actual: string | null;
  pct: number | null;
  status: "ok" | "warn" | "critical" | null;
  suggested_amount: string | null;
}

export interface CashflowPlanSummaryOut {
  income: CashflowPlanSectionSummaryOut;
  fixed: CashflowPlanSectionSummaryOut;
  variable: CashflowPlanSectionSummaryOut;
  irregular: CashflowPlanSectionSummaryOut;
  expense_total: string;
  available: string;
}

/** 카테고리별 이번 달/올해 예산(카테고리 태깅 계획 항목 합계) 대비 실적. 구 `/budgets` 응답이
 * `/cashflow-plan`·`/annual-plan` 응답의 `category_budgets`로 흡수됐다. */
export interface BudgetRowOut {
  category_id: number;
  name: string;
  type: "fixed" | "variable" | "irregular";
  color: string;
  budget: string;
  actual: string;
  pct: number;
  status: "ok" | "warn" | "critical";
  suggested_amount: string | null;
  /** 계획에 적은 금액 — `budget`은 여기에 지난달 이월(`carried`)을 더한 이번 달 상한이다. */
  planned_budget: string;
  /** 지난달에서 넘어온 금액(남으면 +, 넘쳤으면 −). 이월을 켜지 않았거나 두 달 중 예산이 없으면 null. */
  carried: string | null;
}

export interface CashflowPlanListOut {
  year_month: string;
  prev_month: string;
  next_month: string;
  items: CashflowPlanItemOut[];
  summary: CashflowPlanSummaryOut;
  category_budgets: BudgetRowOut[];
}

export interface CashflowPlanCopyResultOut {
  copied: number;
}

export interface CashflowPlanLinkRecurringIn {
  recurring_expense_id: number;
  /** 응답으로 돌려받을 이번 달 계획의 월 */
  year_month: string;
}

export interface NotificationReactionOut {
  user_id: string;
  display_name: string;
  emoji: string;
  message: string | null;
  created_at: string;
}

/** 알림 종류 — 백엔드 schemas/notification.py NotifType과 같은 값(apiDrift.check.ts가 가드). "other"는 모르는 옛 값의 폴백. */
export type NotifType =
  | "email_weekly"
  | "email_monthly"
  | "threshold_alert"
  | "goal_milestone"
  | "challenge_success"
  | "event_reminder"
  | "event_change"
  | "goal_cheer"
  | "savings_pace_reminder"
  | "partner_saving"
  | "allowance_alert"
  | "settlement_reminder"
  | "insurance_renewal"
  | "recurring_reminder"
  | "savings_maturity"
  | "loan_maturity"
  | "low_balance"
  | "deduction_deadline"
  | "loan_paid_off"
  | "partner_daily_spending"
  | "todo"
  | "google_reauth"
  | "app_error"
  | "year_review"
  | "other";

export interface NotificationOut {
  id: number;
  notif_type: NotifType;
  related_type: string | null;
  related_id: number | null;
  year_month: string | null;
  sent_at: string;
  detail: string | null;
  is_read: boolean;
  reactions: NotificationReactionOut[];
}

export interface NotificationListOut {
  items: NotificationOut[];
  unread_count: number;
}

export type FundingSourceType = "savings_product" | "account" | "loan";

export interface FundingSourceOut {
  type: FundingSourceType;
  id: number;
  name: string;
  amount: string;
}

export interface FundingSourceIn {
  type: FundingSourceType;
  id: number;
}

/** net_worth = 부부 자산증식 목표(가구 순자산 전체가 진행금액, 가구당 하나).
 * combined = 부부 통합 목표(장기 목표 + 부부 각자의 growlio 투자목표의 합, 가구당 하나). */
export type GoalKind = "goal" | "challenge" | "net_worth" | "combined";

/** 부부 통합 목표의 구성 하나. growlio 값이 저장 전이거나 growlio에 목표가 없으면 금액이 null(합계에서 빠짐). */
export interface CombinedMemberOut {
  type: "goal" | "growlio";
  goal_id: number | null;
  user_id: string | null;
  name: string;
  current_amount: string | null;
  required_amount: string | null;
  progress_pct: string | null;
  synced_at: string | null;
  growlio: GrowlioGoalSnapshotOut | null;
}

export interface GoalMonthlyTargetOut {
  year_month: string;
  target_amount: string;
  achieved_amount: string;
  is_achieved: boolean;
  is_auto_computed: boolean;
}

export interface GoalMonthlyTargetIn {
  year_month: string;
  target_amount: string;
}

export interface FinancialGoalOut {
  id: number;
  kind: GoalKind;
  priority: number;
  name: string;
  description: string | null;
  target_age: number | null;
  target_date: string | null;
  required_amount: string;
  monthly_saving_amount: string;
  /** 실제 월 계획액 — 저축·투자 상품이 연동되면 그 상품들의 이번 달 계획 합, 아니면 monthly_saving_amount. */
  planned_monthly_amount: string;
  /** 부부가 기대하는 연 투자수익률(%) — 있으면 eta_with_return_year_month(월 복리 ETA)가 채워진다. */
  expected_annual_return_pct: string | null;
  eta_with_return_year_month: string | null;
  current_amount: string;
  progress_pct: string;
  sort_order: number;
  funding_sources: FundingSourceOut[];
  months_remaining: number | null;
  suggested_monthly_amount: string | null;
  eta_year_month: string | null;
  ahead_behind_months: number | null;
  // 아래 4개는 kind==="challenge"(단기 부부 챌린지)일 때만 의미가 있다.
  start_date: string | null;
  status: "active" | "succeeded";
  effective_status: "active" | "succeeded" | "expired" | null;
  created_by_id: string | null;
  completed_at: string | null;
  /** 진행금액이 목표금액에 처음 닿은 날(YYYY-MM-DD) — 한 번 채우면 유지된다. */
  achieved_on: string | null;
  /** 보관 시각(goal/challenge만) — 보관된 목표는 목록 기본 보기에서 빠지고, 홈(bootstrap)·코칭·알림엔 백엔드가 아예 싣지 않는다(goal_service.list_goals). */
  archived_at: string | null;
  // kind==="goal"이면서 미연동(funding_sources 없음)일 때 월별 계획을 쓰면 채워진다.
  monthly_targets: GoalMonthlyTargetOut[];
  // kind==="combined"만: 구성과, 현재금액에서 뺀 겹침(growlio 투자자산에 이미 잡힌 구성 목표 자금원).
  combined_members: CombinedMemberOut[];
  overlap_amount: string | null;
  /** kind==="net_worth"만: true면 진행금액에서 부동산과 그 짝 담보대출을 뺀다(growlio 투자자산 기준). */
  exclude_real_estate: boolean;
}

export interface FinancialGoalCreateIn {
  kind?: GoalKind;
  priority: number;
  name: string;
  description?: string | null;
  target_age?: number | null;
  target_date?: string | null;
  required_amount: string;
  monthly_saving_amount: string;
  expected_annual_return_pct?: string | null;
  current_amount?: string;
  funding_sources?: FundingSourceIn[];
  start_date?: string | null;
  monthly_targets?: GoalMonthlyTargetIn[] | null;
  /** kind==="combined"만 — 수정 시 둘 다 생략하면 구성을 그대로 둔다. */
  member_goal_ids?: number[] | null;
  growlio_user_ids?: string[] | null;
  /** kind==="net_worth"만 — 다른 kind는 백엔드가 false로 저장한다. */
  exclude_real_estate?: boolean | null;
}

export type FinancialGoalUpdateIn = Omit<FinancialGoalCreateIn, "kind">;

export interface GoalArchiveIn {
  release_funding?: boolean;
}

export interface GoalCheerIn {
  emoji: string;
  message?: string | null;
}

export interface GoalCheerOut {
  notification_id: number;
}

export interface GrowlioPerformanceOut {
  xirr_pct: number | null;
  annual_return_pct: number | null;
  cumulative_return_pct: number | null;
  goal_annual_return_pct: number | null;
  return_goal_gap_pct: number | null;
  annual_deposit_goal: number | null;
  annual_deposit_current: number | null;
  deposit_achievement_pct: number | null;
}

export interface GrowlioDepositGuideOut {
  annual_return_pct: number;
  required_monthly_deposit: number | null;
  required_annual_deposit: number | null;
}

export interface GrowlioFeasibilityOut {
  required_return_pct: number | null;
  pv: number;
  n_months: number;
  note: string | null;
  deposit_guide: GrowlioDepositGuideOut[];
}

export interface GrowlioAccountPerformanceOut {
  xirr_pct: number | null;
  current_value_krw: number;
  net_invested_krw: number;
  account_count: number;
}

export interface GrowlioDirectDepositOut {
  month: string;
  amount: string;
}

export interface GrowlioGoalInsightOut {
  performance: GrowlioPerformanceOut;
  feasibility: GrowlioFeasibilityOut | null;
  /** 목표에 연동된 growlio 계좌만의 실적 — 연동이 없거나 growlio가 구버전이면 null. */
  linked_performance: GrowlioAccountPerformanceOut | null;
  /** 연동 계좌의 실제 XIRR로 계산한 예상 도달 달("YYYY-MM"). */
  eta_with_actual_return_year_month: string | null;
  /** 증권사에서 growlio로 직접 들어온 월 순입금(nestlio 가계부에 없는 돈) — 최근 6개월. */
  direct_deposits: GrowlioDirectDepositOut[];
}

export interface GrowlioGoalSettingsOut {
  is_configured: boolean;
  goal_amount: number | null;
  goal_annual_return_pct: number | null;
  goal_start_date: string | null;
  goal_initial_amount: number | null;
  annual_deposit_goal: number | null;
  annual_dividend_goal: number | null;
}

/** 한 사람의 growlio 투자목표 마지막 저장값 — 금액은 growlio 기준(투자자산은 부동산 제외). */
export interface GrowlioGoalSnapshotOut {
  user_id: string;
  is_configured: boolean;
  goal_amount: string | null;
  investable_assets: string | null;
  monthly_deposit_amount: string | null;
  annual_deposit_goal: string | null;
  annual_deposit_current: string | null;
  annual_dividend_goal: string | null;
  estimated_annual_dividend: string | null;
  goal_annual_return_pct: string | null;
  actual_return_pct: string | null;
  retirement_target_year: number | null;
  synced_at: string;
}

export interface AnnualPlanItemMonthlyTargetOut {
  year_month: string;
  target_amount: string;
}

export interface AnnualPlanItemMonthlyTargetIn {
  year_month: string;
  target_amount: string;
}

export interface AnnualPlanItemOut {
  id: number;
  year: number;
  section: CashflowSection;
  owner_user_id: string | null;
  name: string;
  category_id: number | null;
  category_name: string | null;
  category_color: string | null;
  sort_order: number;
  updated_at: string;
  start_month: string;
  end_month: string;
  installment_total: number | null;
  installment_total_amount: string | null;
  recurring_expense_id: number | null;
  recurring_active: boolean | null;
  annual_target: string;
  monthly_targets: AnnualPlanItemMonthlyTargetOut[];
}

export type AnnualPlanSeedSource = "previous_year" | "recurring" | "recent_average" | "recent_year_average";

export interface AnnualPlanSeedIn {
  year: number;
  source: AnnualPlanSeedSource;
  /** 미리보기에서 고른 항목의 key — 없으면 전부 */
  keys?: string[] | null;
}

/** 새해 계획 마법사가 만들 항목 하나(저장 전). key는 출처 안에서 고유(`plan:`·`recurring:`·`category:`). */
export interface AnnualPlanSeedCandidateOut {
  key: string;
  section: CashflowSection;
  name: string;
  category_id: number | null;
  owner_user_id: string | null;
  recurring_linked: boolean;
  months: number;
  /** 금액을 채운 달(YYYY-MM) */
  year_months: string[];
  monthly_average: string;
  year_total: string;
}

/** 새해 계획 마법사 미리보기 — `has_items`면 그해에 이미 항목이 있어 저장은 409. */
export interface AnnualPlanSeedPreviewOut {
  year: number;
  source: AnnualPlanSeedSource;
  has_items: boolean;
  items: AnnualPlanSeedCandidateOut[];
}

export interface AnnualPlanItemUpsertIn {
  id: number | null;
  year: number;
  section: CashflowSection;
  owner_user_id: string | null;
  name: string;
  category_id: number | null;
  sort_order: number;
  start_month: string;
  end_month: string;
  monthly_targets: AnnualPlanItemMonthlyTargetIn[];
}

/** 다가오는 큰 지출을 그 달 비정기 계획에 바로 넣기 */
export interface AnnualPlanIrregularMonthIn {
  year_month: string;
  category_id: number;
  amount: string;
}

export interface AnnualPlanSectionMonthOut {
  year_month: string;
  target_amount: string;
  actual: string | null;
  pct: number | null;
  status: "ok" | "warn" | "critical" | null;
}

export interface AnnualPlanSectionSummaryOut {
  section: CashflowSection;
  elapsed_months: number;
  annual_target: string;
  target_to_date: string;
  actual: string;
  pct: number | null;
  annual_pct: number | null;
  status: "ok" | "warn" | "critical" | null;
  monthly: AnnualPlanSectionMonthOut[];
}

export interface AnnualPlanSummaryOut {
  income: AnnualPlanSectionSummaryOut;
  fixed: AnnualPlanSectionSummaryOut;
  variable: AnnualPlanSectionSummaryOut;
  irregular: AnnualPlanSectionSummaryOut;
  expense_total: string;
  available: string;
}

export interface AnnualPlanListOut {
  year: number;
  items: AnnualPlanItemOut[];
  summary: AnnualPlanSummaryOut;
  category_budgets: AnnualCategoryBudgetRowOut[];
}

export interface AnnualCategoryBudgetRowOut {
  category_id: number;
  name: string;
  type: "fixed" | "variable" | "irregular";
  color: string;
  budget: string;
  actual: string;
  pct: number;
  status: "ok" | "warn" | "critical";
}

export type SavingsProductType = "savings" | "investment" | "real_estate" | "emergency_fund";

/** 예금(한 번에 맡김) | 적금(매달 넣음) */
export type DepositKind = "lump" | "installment";

export interface SavingsProductOut {
  id: number;
  name: string;
  current_balance: string;
  monthly_saving_amount: string;
  product_type: SavingsProductType;
  principal_amount: string | null;
  return_amount: string | null;
  return_rate_pct: string | null;
  opened_on: string | null;
  maturity_date: string | null;
  interest_rate: string | null;
  deposit_kind: DepositKind | null;
  pension_type: PensionType | null;
  is_housing_subscription: boolean;
  sort_order: number;
  is_active: boolean;
  growlio_account_id: string | null;
  auto_sync_enabled: boolean;
  last_synced_at: string | null;
  owner_user_id: string | null;
  linked_goal_id: number | null;
  linked_goal_name: string | null;
}

/** 연금저축 | IRP·퇴직연금 본인 납입 — 세액공제 점검 대상 */
export type PensionType = "pension" | "irp";

export interface SavingsProductCreateIn {
  name: string;
  current_balance: string;
  monthly_saving_amount: string;
  product_type: SavingsProductType;
  principal_amount?: string | null;
  owner_user_id?: string | null;
  opened_on?: string | null;
  maturity_date?: string | null;
  interest_rate?: string | null;
  deposit_kind?: DepositKind | null;
  pension_type?: PensionType | null;
  is_housing_subscription?: boolean;
}

/** 단리·일반과세 추정 — principal은 만기까지 넣을 돈을 포함한다. */
export interface MaturityEstimateOut {
  principal: string;
  interest: string;
  interest_after_tax: string;
  total_after_tax: string;
}

export interface SavingsProductMaturityOut {
  product_id: number;
  name: string;
  maturity_date: string;
  days_left: number;
  estimate: MaturityEstimateOut | null;
}

/** `current_balance`를 생략하면 잔액은 그대로 — 폼을 연 사이 기록된 납입을 옛 잔액으로 덮지 않게 바꿨을 때만 보낸다. */
export type SavingsProductUpdateIn = Omit<SavingsProductCreateIn, "current_balance"> & { current_balance?: string };

export interface SavingsProductGrowlioLinkIn {
  growlio_account_id: string | null;
  auto_sync_enabled: boolean;
}

export interface SavingsProductPlanItemOut {
  id: number;
  name: string;
  product_type: "savings" | "investment";
  planned: string;
  actual: string;
  pct: number;
  status: "ok" | "warn" | "critical";
  suggested_monthly_saving_amount: string | null;
}

export interface SavingsProductPlanGroupOut {
  planned: string;
  actual: string | null;
  pct: number | null;
  status: "ok" | "warn" | "critical" | null;
}

export interface SavingsProductPlanListOut {
  year_month: string;
  items: SavingsProductPlanItemOut[];
  savings: SavingsProductPlanGroupOut;
  investment: SavingsProductPlanGroupOut;
}

export interface SavingsProductAnnualPlanItemOut {
  id: number;
  name: string;
  product_type: "savings" | "investment";
  annual_target: string;
  target_to_date: string;
  actual: string;
  pct: number;
  status: "ok" | "warn" | "critical";
}

export interface SavingsProductAnnualPlanGroupOut {
  annual_target: string;
  target_to_date: string;
  actual: string | null;
  pct: number | null;
  annual_pct: number | null;
  status: "ok" | "warn" | "critical" | null;
}

export interface SavingsProductAnnualPlanListOut {
  year: number;
  elapsed_months: number;
  items: SavingsProductAnnualPlanItemOut[];
  savings: SavingsProductAnnualPlanGroupOut;
  investment: SavingsProductAnnualPlanGroupOut;
}

export interface SavingsProductAnnualPlanMonthlyTargetOut {
  year_month: string;
  target_amount: string;
}

export interface SavingsProductAnnualPlanMonthlyTargetIn {
  year_month: string;
  target_amount: string;
}

export interface SavingsProductAnnualPlanDetailOut {
  product_id: number;
  year: number;
  start_month: string;
  end_month: string;
  monthly_targets: SavingsProductAnnualPlanMonthlyTargetOut[];
}

export interface SavingsProductAnnualPlanUpsertIn {
  year: number;
  start_month: string;
  end_month: string;
  monthly_targets: SavingsProductAnnualPlanMonthlyTargetIn[];
}

export interface GrowlioAccountOut {
  id: string;
  name: string;
  asset_type: string;
  current_value_krw: number;
  as_of: string | null;
}

export interface GrowlioSyncFailureOut {
  id: number;
  name: string;
  reason: string;
}

export interface GrowlioSyncAllOut {
  synced_count: number;
  failed: GrowlioSyncFailureOut[];
}

export interface GrowlioRealEstateOut {
  id: string;
  name: string;
  address: string | null;
  property_type: string | null;
  market_value_krw: number;
  mortgage_balance_krw: number;
  net_equity_krw: number;
  purchase_price_krw: number | null;
  purchase_date: string | null;
  as_of: string | null;
}

export interface RealEstateImportResultOut {
  savings_product: SavingsProductOut;
  loan: LoanOut | null;
}

export type RepaymentMethod = "equal_payment" | "equal_principal" | "bullet" | "grace_period" | "other";

export interface LoanOut {
  id: number;
  name: string;
  balance: string;
  monthly_payment: string;
  origination_year_month: string | null;
  term_months: number | null;
  /** 거치식에서 이자만 내는 개월 수(대출기간에 포함) */
  grace_months: number | null;
  interest_rate: string | null;
  repayment_method: RepaymentMethod | null;
  /** 전세·월세 보증금 대출 — 갚은 원리금이 소득공제 대상 */
  is_jeonse: boolean;
  sort_order: number;
  is_active: boolean;
  growlio_account_id: string | null;
  auto_sync_enabled: boolean;
  last_synced_at: string | null;
  owner_user_id: string | null;
}

export interface LoanLinkPastIn {
  transaction_ids: number[];
}

export interface LoanLinkPastOut {
  updated: number;
}

export interface LoanScheduleOut {
  payoff_month: string;
  months: number;
  total_interest: string;
  /** 만기에 한꺼번에 갚을 원금 — 없으면 0 */
  balloon: string;
}

export interface LoanExtraScheduleOut extends LoanScheduleOut {
  months_saved: number;
  interest_saved: string;
}

export type LoanProjectionUnavailableReason =
  | "missing_fields"
  | "matured"
  | "payment_too_small"
  | "paid_off";
export type LoanProjectionField =
  | "interest_rate"
  | "monthly_payment"
  | "origination_year_month"
  | "term_months"
  | "grace_months";

/** 상환 전망(추정) — 계산할 수 없으면 `unavailable_reason`만 있고 나머지는 null. */
export interface LoanProjectionOut {
  loan_id: number;
  unavailable_reason: LoanProjectionUnavailableReason | null;
  missing_fields: LoanProjectionField[];
  /** 거치 중이면 거치가 끝난 뒤의 예상 월 납입액 */
  payment_after_grace: string | null;
  next_interest: string | null;
  next_principal: string | null;
  base: LoanScheduleOut | null;
  with_extra: LoanExtraScheduleOut | null;
}

export interface LoanCreateIn {
  name: string;
  balance: string;
  monthly_payment: string;
  origination_year_month?: string | null;
  term_months?: number | null;
  grace_months?: number | null;
  interest_rate?: string | null;
  repayment_method?: RepaymentMethod | null;
  is_jeonse?: boolean;
  owner_user_id?: string | null;
}

/** balance는 직접 고쳤을 때만 보낸다(생략·null이면 그대로) — 폼을 연 사이 상환 거래가 줄인 잔액을 되돌리지 않게. */
export type LoanUpdateIn = Omit<LoanCreateIn, "balance"> & { balance?: string | null };

export interface NetWorthBreakdownOut {
  accounts_total: string;
  savings_total: string;
  loans_total: string;
  net_worth: string;
}

export interface NetWorthSnapshotOut {
  year_month: string;
  accounts_total: string;
  savings_total: string;
  loans_total: string;
  net_worth: string;
}

export interface NetWorthOut {
  current: NetWorthBreakdownOut;
  history: NetWorthSnapshotOut[];
}

export interface NetWorthGrowlioUnlinkedOut {
  bank_total: string;
  investment_total: string;
  real_estate_total: string;
  real_estate_loan_total: string;
  net_total: string;
  item_count: number;
}

/** growlio 반영을 자동으로 포기한 저축·투자 입출금(GET /net-worth/growlio-pushes/failed) — 자산 화면 경고. */
export interface GrowlioPushFailedOut {
  id: number;
  product_name: string | null;
  transaction_type: "DEPOSIT" | "WITHDRAWAL";
  amount: string;
  transaction_date: string;
  last_error: string | null;
}

export interface GrowlioPushRetryOut {
  sent: boolean;
}

// --- 절감 점검 (GET /reports/savings-review, /insurance-policies) ---

export type InsightSeverityLevel = "info" | "warning" | "critical";

export type SavingOpportunityRule =
  | "trend_up"
  | "benchmark_excess"
  | "chronic_overrun"
  | "small_frequent"
  | "subscription"
  | "unregistered_recurring"
  | "price_increase";

/** 거래 메모로 묶은 가게별 지출. `name`은 가계부 검색어로도 쓴다. */
export interface MerchantSpendingItemOut {
  name: string;
  category_name: string;
  amount: string;
  count: number;
  /** 이 기간에 환불만 있으면 null */
  average_amount: string | null;
}

export interface MerchantSpendingOut {
  date_from: string;
  date_to: string;
  total_expense: string;
  unlabeled_amount: string;
  unlabeled_count: number;
  /** 가게 전체 수 — items는 많이 쓴 순 일부 */
  merchant_count: number;
  items: MerchantSpendingItemOut[];
}

export interface SavingOpportunityOut {
  rule_code: SavingOpportunityRule;
  severity: InsightSeverityLevel;
  category_id: number | null;
  title: string;
  detail: string;
  current_monthly_amount: string;
  estimated_monthly_saving: string;
  related: string[];
}

export interface SpendingReviewOut {
  year_month: string;
  months_analyzed: number;
  items: SavingOpportunityOut[];
  total_estimated_monthly_saving: string;
}

export type InsuranceFindingRule =
  | "insurance_ratio"
  | "indemnity_duplicate"
  | "coverage_overlap"
  | "renewal_soon"
  | "auto_renewal_soon"
  | "renewal_date_passed"
  | "savings_type"
  | "payment_ending"
  | "unregistered_premium"
  | "over_coverage"
  | "coverage_gap"
  | "renewable_rider_share"
  | "rider_premium_mismatch";

export interface InsuranceFindingOut {
  rule_code: InsuranceFindingRule;
  severity: InsightSeverityLevel;
  title: string;
  detail: string;
  estimated_monthly_saving: string;
  policy_ids: number[];
}

export interface InsuredPremiumOut {
  label: string;
  monthly_premium: string;
  count: number;
}

export type CoverageStatus = "over" | "ok" | "gap" | "no_target";

/** 피보험자 × 정액 보장별 합계 가입금액 vs 적정 기준(입력한 특약 기준). coverage는 Coverage 키(백엔드 str). */
export interface CoverageStatusOut {
  insured_label: string;
  coverage: string;
  total_amount: string;
  target_amount: string;
  status: CoverageStatus;
  rider_count: number;
}

export interface TopRiderOut {
  policy_name: string;
  rider_name: string;
  coverage: string;
  monthly_premium: string;
  is_renewable: boolean;
}

export interface InsuranceSummaryOut {
  policies_count: number;
  total_monthly_premium: string;
  protection_monthly_premium: string;
  savings_monthly_premium: string;
  avg_monthly_income: string;
  protection_income_pct: number | null;
  guideline_pct: number;
  by_insured: InsuredPremiumOut[];
  coverage_table: CoverageStatusOut[];
  top_riders: TopRiderOut[];
}

export interface InsuranceReviewOut {
  summary: InsuranceSummaryOut;
  findings: InsuranceFindingOut[];
  total_estimated_monthly_saving: string;
}

export interface SavingsReviewOut {
  year_month: string;
  spending: SpendingReviewOut;
  insurance: InsuranceReviewOut;
  total_estimated_monthly_saving: string;
}

export type PolicyType = "indemnity" | "diagnosis" | "life" | "accident" | "auto" | "home" | "savings" | "other";

export type PaymentFrequency = "monthly" | "yearly";

export type Coverage =
  | "medical_indemnity"
  | "cancer"
  | "stroke"
  | "heart"
  | "surgery"
  | "hospitalization"
  | "death"
  | "disability"
  | "driver"
  | "driver_legal"
  | "liability"
  | "dental";

export type RiderCoverage = Coverage | "other";

export interface InsuranceRiderOut {
  id: number;
  name: string;
  coverage: RiderCoverage;
  coverage_amount: string | null;
  premium: string;
  monthly_premium: string;
  is_renewable: boolean;
  end_date: string | null;
}

export interface InsuranceRiderIn {
  id?: number | null;
  name: string;
  coverage: RiderCoverage;
  coverage_amount?: string | null;
  premium?: string;
  is_renewable?: boolean;
  end_date?: string | null;
}

export interface InsurancePolicyOut {
  id: number;
  name: string;
  insurer: string | null;
  policy_type: PolicyType;
  insured_user_id: string | null;
  insured_name: string | null;
  premium_amount: string;
  payment_frequency: PaymentFrequency;
  monthly_premium: string;
  is_renewable: boolean;
  next_renewal_date: string | null;
  payment_end_date: string | null;
  coverage_end_date: string | null;
  coverages: Coverage[];
  riders: InsuranceRiderOut[];
  riders_monthly_premium: string;
  main_monthly_premium: string;
  recurring_expense_id: number | null;
  memo: string | null;
  is_active: boolean;
  sort_order: number;
  updated_at?: string | null;
}

export interface InsurancePolicyIn {
  name: string;
  insurer?: string | null;
  policy_type: PolicyType;
  insured_user_id?: string | null;
  insured_name?: string | null;
  premium_amount: string;
  payment_frequency?: PaymentFrequency;
  is_renewable?: boolean;
  next_renewal_date?: string | null;
  payment_end_date?: string | null;
  coverage_end_date?: string | null;
  coverages?: Coverage[];
  /** 생략(undefined)하면 기존 특약 유지, []이면 전부 삭제. */
  riders?: InsuranceRiderIn[] | null;
  recurring_expense_id?: number | null;
  memo?: string | null;
}

/** 예약 작업 하나의 마지막 실행 기록(`GET /settings/jobs`) — 한 번도 돌지 않았으면 시각이 전부 null. */
export interface JobStatusOut {
  job_name: string;
  last_started_at: string | null;
  last_succeeded_at: string | null;
  last_failed_at: string | null;
  last_error: string | null;
  /** 마지막 성공 뒤 연달아 실패한 횟수(성공하면 0) */
  consecutive_failures: number;
}

/** 처리 안 된 서버 오류·실패한 예약 작업 한 종류(`GET /settings/errors`) — `source`는 "GET /api/v1/…" 경로 템플릿 또는 "job:<잡 이름>". */
export interface ErrorEventOut {
  id: number;
  source: string;
  error_type: string;
  last_message: string;
  last_request_id: string | null;
  count: number;
  first_seen_at: string;
  last_seen_at: string;
}

export interface YearReviewMonthOut {
  year_month: string;
  expense: string;
}

export interface YearReviewGoalOut {
  goal_id: number;
  name: string;
  kind: string;
  required_amount: string;
  achieved_on: string;
}

/** 시작은 지난해 12월(없으면 그해 첫 달) 스냅샷, 끝은 그해 마지막 스냅샷 */
export interface YearReviewNetWorthOut {
  /** 기록한 날 — 연초(그해 1월 1일)부터 연말(이듬해 1월 1일) 스냅샷, 없으면 그 사이 가장 가까운 기록 */
  start_date: string;
  start: string;
  end_date: string;
  end: string;
  change: string;
}

/** 결산의 계획 대비 섹션 한 줄 — 지나간 달까지의 계획(끝난 해면 한 해 전체)과 실적. */
export interface YearReviewPlanSectionOut {
  section: CashflowSection;
  planned: string;
  actual: string;
}

/** 결산의 계획 대비 카테고리 — 한 해 예산(연간계획 카테고리 합)과 그해 실적. */
export interface YearReviewPlanCategoryOut {
  category_id: number;
  name: string;
  budget: string;
  actual: string;
}

/** 그해 연간계획 대비 실적 — 많이 쓴 곳·계획 없이 쓴 곳·덜 쓴 곳(끝난 해만)은 각 3개까지. */
export interface YearReviewPlanOut {
  sections: YearReviewPlanSectionOut[];
  over_categories: YearReviewPlanCategoryOut[];
  unplanned_categories: YearReviewPlanCategoryOut[];
  under_categories: YearReviewPlanCategoryOut[];
}

/** 결산의 지난해 비교 — 진행 중인 올해면 지난해 1월 1일 ~ 1년 전 오늘(같은 기간), 아니면 지난해 한 해. */
export interface YearReviewPreviousOut {
  start: string;
  end: string;
  income: string;
  expense: string;
  savings: string;
  savings_investment: string;
  savings_rate_pct: string | null;
}

/** 연말 부부 결산 — 한 해 요약. 올해면 오늘까지(`in_progress`). */
export interface YearReviewOut {
  year: number;
  in_progress: boolean;
  /** 집계한 마지막 날(YYYY-MM-DD) — 끝난 해는 12월 31일, 올해는 오늘(미래 날짜로 미리 적은 거래는 빠진다) */
  end: string;
  months_with_records: number;
  totals: TotalsOut;
  /** 저축·투자로 넣은 돈(지출이 아니다) */
  savings_investment: string;
  /** (수입 − 지출) / 수입 % — 수입이 없으면 null */
  savings_rate_pct: string | null;
  owner_totals: OwnerTotalsOut[];
  biggest_expense_month: YearReviewMonthOut | null;
  /** 기록이 있는 달 기준 한 달 평균 지출 */
  monthly_average_expense: string | null;
  top_categories: CategoryAmountOut[];
  top_tags: TagSummaryOut[];
  goals_achieved: YearReviewGoalOut[];
  net_worth: YearReviewNetWorthOut | null;
  settled_months: number;
  settled_total: string;
  /** 그해 연간계획 대비 실적 — 계획이 없으면 null */
  plan: YearReviewPlanOut | null;
  /** 지난해 같은 기간 — 그 기간 기록이 없으면 null */
  previous_year: YearReviewPreviousOut | null;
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
