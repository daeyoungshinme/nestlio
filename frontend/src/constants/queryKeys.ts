import type { QueryKey } from "@tanstack/react-query";
import type { TodoStatus } from "@/types";

export const QUERY_KEYS = {
  dashboard: (yearMonth: string) => ["dashboard", yearMonth] as const,
  /** Prefix for invalidating every dashboard month at once. */
  dashboardAll: ["dashboard"] as const,
  /** dashboardAll 하위 — 지난달 회고의 코칭 인사이트는 계획·목표·자산·코칭 임계값을 모두 읽으므로,
   * 그 변경들이 이미 무효화하는 dashboardAll에 자동으로 걸리게 둔다(따로 나열하면 빠뜨린다). */
  /** 화면을 연 달(`yearMonth`)의 지난달 회고 — 달이 키에 있어야 1일에 영속 캐시의 지지난달 회고가 먼저 그려지지 않는다. */
  monthlyRetrospective: (yearMonth: string) => ["dashboard", "retrospective", yearMonth] as const,
  monthlyRetrospectiveAll: ["dashboard", "retrospective"] as const,
  /** 월말 정리 — dashboardAll 하위라 거래·자산·계획 저장이 이미 무효화한다. 달을 안 정하면 서버가 고른다("auto"). */
  monthClose: (yearMonth: string | null) => ["dashboard", "month-close", yearMonth ?? "auto"] as const,
  monthCloseAll: ["dashboard", "month-close"] as const,
  categories: (kind?: "income" | "expense") => ["categories", kind ?? "all"] as const,
  /** Prefix for invalidating every categories kind variant at once. */
  categoriesAll: ["categories"] as const,
  transactions: (filters: Record<string, string | number | boolean | undefined>) =>
    ["transactions", filters] as const,
  /** Prefix for invalidating every transactions filter variant at once. */
  transactionsAll: ["transactions"] as const,
  /** 거래 하나(알림함 "물어보기") — transactionsAll 하위라 거래 저장 때 함께 무효화된다. */
  transaction: (id: number) => ["transactions", "id", id] as const,
  /** 최근 지운 거래(되돌리기 목록) — transactionsAll 하위라 거래 삭제·되돌리기 때 함께 무효화된다. */
  deletedTransactions: ["transactions", "deleted"] as const,
  /** 예약 작업 마지막 실행 기록(설정 › 데이터 지키기) */
  jobStatus: ["settings", "jobs"] as const,
  errorEvents: ["settings", "errors"] as const,
  recentTransactions: (filters: Record<string, string | number | boolean | undefined>) =>
    ["recent-transactions", filters] as const,
  /** Prefix for invalidating every recent-transactions filter variant at once. */
  recentTransactionsAll: ["recent-transactions"] as const,
  /** 두 번 적은 것 같은 거래 쌍 — 거래 행(카테고리·기록자 이름)을 실어 recentTransactionsAll과 같은 묶음이 무효화한다. */
  transactionDuplicates: ["transaction-duplicates"] as const,
  /** 예상 금액으로 자동 기록돼 확인할 거래. */
  estimatedTransactions: ["transactions-estimated"] as const,
  /** 배우자에게 물어본 내역 — 거래 요약(메모·카테고리 이름)을 실어 거래 묶음이 함께 무효화한다. */
  transactionQuestionsAll: ["transaction-questions"] as const,
  /** 해결 안 된 질문 목록(가계부 카드·홈 줄이 같은 캐시). */
  openTransactionQuestions: ["transaction-questions", "open"] as const,
  transactionQuestion: (questionId: number) => ["transaction-questions", "id", questionId] as const,
  transactionQuestionFor: (txId: number) => ["transaction-questions", "tx", txId] as const,
  /** 경조사 장부 — 기록·사람별 합·한 사람 기록이 모두 이 접두어 아래(저장 뒤 한 번에 무효화). */
  giftsAll: ["gifts"] as const,
  gifts: ["gifts", "list"] as const,
  giftPeople: ["gifts", "people"] as const,
  giftHistory: (name: string) => ["gifts", "history", name] as const,
  /** 장부에 아직 안 적은 지난 경조사 일정 — giftsAll 하위(장부 저장이 무효화), 일정 저장·삭제도 무효화한다. */
  giftPendingEvents: ["gifts", "pending-events"] as const,
  /** 함께 사기 목록 — 한 응답에 열린 것·산 것·접은 것이 모두 든다. */
  wishItems: ["wish-items"] as const,
  /** 메모 → 카테고리 제안. 거래 이력에서 배우므로 recentTransactionsAll 하위에 두어 거래 저장 때 함께 무효화된다. */
  /** recentTransactionsAll 하위 — 거래를 저장하면 다시 받는다. */
  memoSuggestions: (type: "income" | "expense", q: string) => ["recent-transactions", "memo-suggestions", type, q] as const,
  categorySuggestion: (type: "income" | "expense", memo: string) =>
    ["recent-transactions", "category-suggestion", type, memo] as const,
  categoryBreakdown: (filters: Record<string, string | number | undefined>) =>
    ["category-breakdown", filters] as const,
  /** Prefix for invalidating every category-breakdown filter variant at once. */
  categoryBreakdownAll: ["category-breakdown"] as const,
  events: (dateFrom: string, dateTo: string) => ["events", dateFrom, dateTo] as const,
  /** Prefix for invalidating every events date-range variant at once. */
  eventsAll: ["events"] as const,
  todos: (status: TodoStatus) => ["todos", status] as const,
  /** Prefix for invalidating both todo status lists at once. */
  todosAll: ["todos"] as const,
  accounts: ["accounts"] as const,
  /** "잔액 맞추기" — `accounts` 하위라 거래·자산 저장에 함께 갱신된다. */
  balanceChecks: ["accounts", "balance-check"] as const,
  accountStructure: (yearMonth: string) => ["account-structure", yearMonth] as const,
  /** Prefix for invalidating every account-structure month variant at once. */
  accountStructureAll: ["account-structure"] as const,
  cards: ["cards"] as const,
  /** 거래 태그 목록 — 거래 저장이 새 태그를 만들 수 있어 거래 묶음(`TRANSACTION_RELATED_KEYS`)에 든다 */
  tags: ["tags"] as const,
  tagSummary: (params: { date_from?: string; date_to?: string }) => ["tags", "summary", params] as const,
  /** 태그 일괄 붙이기 후보 — 1년치 거래라 localStorage에 남는 transactions 키를 쓰지 않는다(tags 하위라 거래 저장 때 함께 무효화). */
  tagAssignCandidates: (filters: Record<string, string | undefined>) => ["tags", "candidates", filters] as const,
  yearlyReport: (year: number, owner?: string) => ["yearly-report", year, owner ?? "all"] as const,
  /** Prefix for invalidating every yearly-report year/owner variant at once. */
  yearlyReportAll: ["yearly-report"] as const,
  /** 연말 부부 결산 — 연간 리포트 하위라 거래·카테고리 저장이 함께 무효화한다(목표·순자산·정산은 자주 안 바뀌어 다음 방문 때). */
  yearReview: (year: number) => ["yearly-report", "review", year] as const,
  categoryTrend: (months: number) => ["category-trend", months] as const,
  /** Prefix for invalidating every category-trend months variant at once. */
  categoryTrendAll: ["category-trend"] as const,
  settings: ["settings"] as const,
  /** settings/financial-goals/savings-products/users/net-worth 중 하나라도 invalidate하는
   * 곳은 DashboardPage가 이 데이터를 dashboard-bootstrap으로 묶어서 읽으므로 이 키도 함께
   * invalidate한다. */
  dashboardBootstrap: ["dashboard-bootstrap"] as const,
  me: ["me"] as const,
  users: ["users"] as const,
  invites: ["invites"] as const,
  inviteToken: (token: string) => ["invite-token", token] as const,
  cashflowPlan: (yearMonth: string) => ["cashflow-plan", yearMonth] as const,
  /** Prefix for invalidating every cashflow-plan month variant at once. */
  cashflowPlanAll: ["cashflow-plan"] as const,
  financialGoals: ["financial-goals"] as const,
  /** financialGoals 하위라 목표 저장 시 financialGoals 무효화에 함께 걸린다. */
  financialGoalGrowlioInsight: (goalId: number) => ["financial-goals", goalId, "growlio-insight"] as const,
  /** 상한 제안 — financialGoals 하위라 거래 저장(TRANSACTION_RELATED_KEYS)이 함께 무효화한다. */
  capSuggestion: (categoryIds: readonly string[], startDate: string, endDate: string) =>
    ["financial-goals", "cap-suggestion", [...categoryIds].sort(), startDate, endDate] as const,
  annualPlan: (year: number) => ["annual-plan", year] as const,
  /** Prefix for invalidating every annual-plan year variant at once. */
  annualPlanAll: ["annual-plan"] as const,
  /** 새해 계획 마법사 미리보기 — 연간계획 하위라 거래·계획 저장이 함께 무효화한다. */
  annualPlanSeedPreview: (year: number, source: string) => ["annual-plan", "seed-preview", year, source] as const,
  /** savingsProductsPlan/savingsProductsAnnualPlan/…Detail의 공통 프리픽스이기도 하다 —
   * invalidateQueries({ queryKey: QUERY_KEYS.savingsProducts })는 계획·연간계획 캐시까지
   * 전부 무효화한다 (상품 변경이 계획 화면에도 반영돼야 하므로 의도된 동작). */
  savingsProducts: ["savings-products"] as const,
  /** 예적금 만기 예상 금액 — savingsProducts 하위라 상품·거래 저장이 함께 무효화한다. */
  savingsMaturities: ["savings-products", "maturity"] as const,
  savingsProductsPlan: (yearMonth: string) => ["savings-products", "plan", yearMonth] as const,
  savingsProductsAnnualPlan: (year: number) => ["savings-products", "annual-plan", year] as const,
  savingsProductAnnualPlanDetail: (productId: number, year: number) =>
    ["savings-products", productId, "annual-plan", year] as const,
  growlioInvestmentAccounts: ["growlio-accounts", "savings-products"] as const,
  growlioBankAccounts: ["growlio-accounts", "accounts"] as const,
  growlioRealEstateAccounts: ["growlio-accounts", "real-estate"] as const,
  loans: ["loans"] as const,
  /** 지난 상환 연결 후보 거래 — loans 하위라 거래 저장 때 함께 무효화된다. */
  loanLinkCandidates: (filters: Record<string, string | undefined>) => ["loans", "candidates", filters] as const,
  /** 상환 전망 — loans 하위라 대출 저장·부동산 동기화가 함께 무효화한다. */
  loanProjection: (loanId: number, extraMonthly: string) => ["loans", loanId, "projection", extraMonthly] as const,
  netWorth: (months = 12) => ["net-worth", months] as const,
  /** Prefix for invalidating every net-worth months variant at once. */
  netWorthAll: ["net-worth"] as const,
  netWorthGrowlioUnlinked: ["net-worth", "growlio-unlinked"] as const,
  /** netWorthAll 하위 — 자산 변경·전체 동기화 때 함께 다시 조회된다. */
  growlioPushFailures: ["net-worth", "growlio-pushes", "failed"] as const,
  recurring: ["recurring"] as const,
  /** recurring 하위 — 반복거래 저장이 함께 무효화하고, 실제 금액을 확인하는 거래 저장은 TRANSACTION 묶음이 무효화한다. */
  recurringAmountSuggestions: ["recurring", "amount-suggestions"] as const,
  recurringCandidates: ["recurring", "candidates"] as const,
  /** 절감 점검 — dashboardAll 하위. 거래·계획·예산·반복거래·카테고리·사용자 이름·코칭 임계값을 모두 읽는데,
   * 그 변경들은 이미 dashboardAll을 무효화하므로 자동으로 함께 갱신된다(monthlyRetrospective와 같은 이유).
   * 보험 계약·적정 기준은 대시보드와 무관하니 그쪽 저장만 savingsReviewAll을 직접 무효화한다. */
  savingsReview: (yearMonth: string | undefined, owner?: string) =>
    ["dashboard", "savings-review", yearMonth ?? "default", owner ?? "all"] as const,
  savingsReviewAll: ["dashboard", "savings-review"] as const,
  /** 절감 점검 › 소비의 가게별 지출 — 거래·카테고리 이름만 읽어 dashboardAll과 함께 갱신된다. */
  merchantSpending: (yearMonth: string, months: number, owner?: string) =>
    ["dashboard", "merchants", yearMonth, months, owner ?? "all"] as const,
  /** 지출 묶음 목록(합계 포함) — 거래 폼의 묶음 선택도 같은 캐시를 읽는다. */
  expenseProjects: ["expense-projects", "list"] as const,
  expenseProject: (id: number) => ["expense-projects", "detail", id] as const,
  /** 일괄 묶기 후보. 1년치 거래라 localStorage에 남는 transactions 키를 쓰지 않는다. */
  expenseProjectCandidates: (filters: Record<string, string | undefined>) =>
    ["expense-projects", "candidates", filters] as const,
  /** Prefix for invalidating the project list, details and candidates at once. */
  expenseProjectsAll: ["expense-projects"] as const,
  insurancePolicies: ["insurance-policies"] as const,
  notifications: ["notifications"] as const,
  /** 사람별 월 용돈액(설정). 저장하면 allowanceStatus(dashboardAll 하위)도 함께 무효화한다. */
  allowances: ["settings", "allowances"] as const,
  /** 그 달 용돈 대비 실적 — dashboardAll 하위라 거래·카테고리·사용자 변경에 자동 갱신된다. */
  allowanceStatus: (yearMonth: string) => ["dashboard", "allowance-status", yearMonth] as const,
  /** 이번 달 앞으로 쓸 수 있는 돈 — dashboardAll 하위라 거래·계획·반복거래·저축 상품 변경에 자동 갱신된다. 하루 금액이
   * 날마다 달라져 키가 달이 아니라 오늘 날짜다. */
  monthOutlook: (today: string) => ["dashboard", "month-outlook", today] as const,
  /** dashboardAll 하위 — 거래 저장이 함께 무효화한다. `today`가 있어 날이 바뀌면 다시 받는다. */
  monthPace: (today: string) => ["dashboard", "month-pace", today] as const,
  /** 이번 주 생활비 — dashboardAll 하위라 거래·계획 저장이 함께 무효화한다. 홈·거래 폼·가계부가 같은 캐시를 쓰고, `today`로 날이 바뀌면 다시 받는다. */
  weekBudget: (today: string) => ["dashboard", "week-budget", today] as const,
  /** 그 달 무지출 날 — dashboardAll 하위라 거래·카테고리 저장이 함께 무효화한다. 이번 달은 어제까지 세므로 `today`로 날이 바뀌면 다시 받는다. */
  noSpend: (yearMonth: string, today: string) => ["dashboard", "no-spend", yearMonth, today] as const,
  /** 일주일 안에 모자라게 될 통장 — dashboardAll 하위라 거래·반복거래·계좌·카드 저장이 함께 무효화한다. */
  lowBalance: (today: string) => ["dashboard", "low-balance", today] as const,
  /** 다음 달부터 석 달 안의 큰 지출 — 거래·계획·반복거래를 읽어 dashboardAll과 함께 갱신된다. */
  upcomingExpenses: (yearMonth: string) => ["dashboard", "upcoming-expenses", yearMonth] as const,
  /** 연말정산 점검. 총급여가 실려 있어 localStorage에 남는 dashboardAll 하위에 두지 않는다 — 대신 아래 묶음에 넣는다. */
  cardDeduction: (year: number) => ["card-deduction", year] as const,
  /** 연금저축·IRP 세액공제 — 총급여·상품·거래를 카드 공제와 같이 쓰므로 그 하위에 두어 함께 무효화한다. */
  pensionCredit: (year: number) => ["card-deduction", "pension", year] as const,
  housingDeduction: (year: number) => ["card-deduction", "housing", year] as const,
  medicalCredit: (year: number) => ["card-deduction", "medical", year] as const,
  /** 연말정산 간소화 대조 — 카드·의료비·연금 점검을 함께 읽어 같은 묶음이 무효화한다. */
  taxSimplified: (year: number) => ["card-deduction", "simplified", year] as const,
  cardDeductionAll: ["card-deduction"] as const,
  /** 부부 정산(달별) — 거래·계좌/카드 소유자·카테고리·사람 이름을 실어 그 묶음들이 모두 무효화한다. */
  settlement: (yearMonth: string) => ["settlement", yearMonth] as const,
  settlementAll: ["settlement"] as const,
};

/** 계좌/대출/저축·투자 상품/부동산 중 하나라도 바뀌면 함께 무효화해야 하는 캐시 묶음.
 * 순자산(net-worth)과 대시보드 번들은 이 자산들의 합계이고, 재무목표 진행률은 연결된 상품
 * 잔액을 따라가므로 자산 섹션마다 따로 고르지 않고 이 목록을 그대로 쓴다. 대시보드 본문
 * (`dashboardAll`)도 목표 페이스·비상금 잔액·잉여자금 배분 코칭이 이 값들을 읽으므로 포함한다. */
export const ASSET_RELATED_KEYS: QueryKey[] = [
  // 거래 행이 계좌·카드 이름과 결제계좌를 싣는다 — 이름을 바꾸거나 비활성화하면 가계부 목록도 새로 받는다.
  QUERY_KEYS.transactionsAll,
  QUERY_KEYS.expenseProjectsAll,
  QUERY_KEYS.accounts,
  QUERY_KEYS.cards,
  QUERY_KEYS.loans,
  QUERY_KEYS.savingsProducts,
  QUERY_KEYS.netWorthAll,
  QUERY_KEYS.dashboardBootstrap,
  QUERY_KEYS.financialGoals,
  QUERY_KEYS.dashboardAll,
  QUERY_KEYS.cardDeductionAll,
  QUERY_KEYS.settlementAll,
  // 통장 구성 — 계좌 용도·카드 결제계좌·비상금 잔액을 읽는다
  QUERY_KEYS.accountStructureAll,
  // 거래를 저장하며 새 태그가 생기고, 지우면 사용 건수·태그별 합계가 바뀐다(tagSummary는 tags 하위)
  QUERY_KEYS.tags,
];

/** 카테고리 이름·색·활성 여부를 응답에 박아 두는 캐시 묶음 — 카테고리를 추가/수정/비활성화하면
 * 전부 무효화한다. 거래(TransactionOut.category), 고정지출(RecurringOut.category), 카테고리 추이
 * 차트·월간 회고(name/color), 계획·리포트·대시보드의 카테고리 행이 여기에 해당한다.
 * 새 응답이 카테고리 정보를 싣게 되면 여기에 추가한다(queryKeyGroups.test.ts가 일부를 가드). */
export const CATEGORY_RELATED_KEYS: QueryKey[] = [
  QUERY_KEYS.categoriesAll,
  QUERY_KEYS.transactionsAll,
  QUERY_KEYS.expenseProjectsAll,
  QUERY_KEYS.categoryBreakdownAll,
  QUERY_KEYS.recentTransactionsAll,
  QUERY_KEYS.transactionDuplicates,
  QUERY_KEYS.estimatedTransactions,
  QUERY_KEYS.recurring,
  QUERY_KEYS.categoryTrendAll,
  QUERY_KEYS.cashflowPlanAll,
  QUERY_KEYS.annualPlanAll,
  QUERY_KEYS.yearlyReportAll,
  QUERY_KEYS.dashboardAll,
  QUERY_KEYS.monthlyRetrospectiveAll,
  QUERY_KEYS.cardDeductionAll,
  QUERY_KEYS.settlementAll,
];

/** 가구 구성원의 표시 이름을 응답에 박아 두는 캐시 묶음 — 본인/배우자 이름 변경, 배우자 제거 시
 * 전부 무효화한다. 거래 기록자(TransactionOut.user), 일정·할일 작성자·담당자(EventOut·TodoOut), 알림 응원
 * 반응, 대시보드·월간 회고의 부부 기여도(OwnerTotalsOut), 통합 목표 구성 이름이 여기에 해당한다. */
export const USER_RELATED_KEYS: QueryKey[] = [
  QUERY_KEYS.me,
  QUERY_KEYS.users,
  QUERY_KEYS.transactionsAll,
  QUERY_KEYS.expenseProjectsAll,
  QUERY_KEYS.eventsAll,
  QUERY_KEYS.todosAll,
  QUERY_KEYS.notifications,
  QUERY_KEYS.dashboardAll,
  QUERY_KEYS.dashboardBootstrap,
  QUERY_KEYS.monthlyRetrospectiveAll,
  // 연말 결산 "각자 한 해"(OwnerTotalsOut) — 연간 리포트 하위
  QUERY_KEYS.yearlyReportAll,
  // 통합 목표 구성 이름("{표시 이름}의 growlio 투자목표")
  QUERY_KEYS.financialGoals,
  // 설정 › 각자 용돈 목록 — 사람별 행·이름이라 제거된 배우자 줄이 남지 않게
  QUERY_KEYS.allowances,
  QUERY_KEYS.cardDeductionAll,
  QUERY_KEYS.settlementAll,
  QUERY_KEYS.accountStructureAll,
];

/** 거래 추가/수정/삭제/가져오기가 바꾸는 캐시 묶음 — 거래 목록, 대시보드, 카테고리 분해, 저축·투자 상품,
 * 순자산, 계좌 잔액·연결 목표 진행률(백엔드가 거래에서 파생), 연간 리포트·추이·월간 회고, 그리고
 * summary.actual·category_budgets를 거래에서 계산하는 현금흐름/연간 계획 응답. */
export const TRANSACTION_RELATED_KEYS: QueryKey[] = [
  // 대출 상환으로 연결한 거래가 잔액을 바꾼다
  QUERY_KEYS.loans,
  QUERY_KEYS.transactionsAll,
  QUERY_KEYS.expenseProjectsAll,
  QUERY_KEYS.dashboardAll,
  QUERY_KEYS.categoryBreakdownAll,
  QUERY_KEYS.savingsProducts,
  QUERY_KEYS.netWorthAll,
  QUERY_KEYS.dashboardBootstrap,
  QUERY_KEYS.cashflowPlanAll,
  QUERY_KEYS.annualPlanAll,
  QUERY_KEYS.accounts,
  QUERY_KEYS.cards,
  QUERY_KEYS.financialGoals,
  QUERY_KEYS.recentTransactionsAll,
  QUERY_KEYS.transactionDuplicates,
  QUERY_KEYS.estimatedTransactions,
  QUERY_KEYS.transactionQuestionsAll,
  QUERY_KEYS.recurringAmountSuggestions,
  QUERY_KEYS.recurringCandidates,
  QUERY_KEYS.yearlyReportAll,
  QUERY_KEYS.categoryTrendAll,
  QUERY_KEYS.monthlyRetrospectiveAll,
  QUERY_KEYS.cardDeductionAll,
  QUERY_KEYS.settlementAll,
  // 통장 구성 — 계획이 없을 때 최근 3개월 사람별 수입 평균, 비상금 판단의 평균 고정지출
  QUERY_KEYS.accountStructureAll,
];

/** 지출 묶음 저장·보관·일괄 묶기 — 거래 행도 묶음 항목 이름을 싣는다. 월 집계는 묶음과 무관해 무효화하지 않는다. */
export const EXPENSE_PROJECT_RELATED_KEYS: QueryKey[] = [QUERY_KEYS.expenseProjectsAll, QUERY_KEYS.transactionsAll];

/** 현금흐름(이번 달)·연간 계획을 저장하면 함께 무효화하는 묶음. 이번 달 계획은 연간계획의 한 달 단면이고
 * 항목 이름·카테고리는 모든 달 공통이라 월과 무관하게 두 계획 쿼리를 전부 무효화한다. 대시보드 코칭과
 * 절감 점검(savingsReview — dashboardAll 하위)도 계획을 읽는다. */
export const PLAN_RELATED_KEYS: QueryKey[] = [
  QUERY_KEYS.cashflowPlanAll,
  QUERY_KEYS.annualPlanAll,
  QUERY_KEYS.dashboardAll,
  // 통장 구성 배분표는 그 달 계획(수입·고정비·생활비)으로 계산한다
  QUERY_KEYS.accountStructureAll,
];
