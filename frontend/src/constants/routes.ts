/** 앱 라우트 경로와 딥링크 조립 헬퍼의 단일 소스. 컴포넌트에 `"/plan?view=이번 달"`
 * 같은 문자열을 직접 쓰지 않는다 — 오타·정규화 드리프트(LegacyFinancialPlanRedirect 참고) 방지. */

export const ROUTES = {
  dashboard: "/",
  transactions: "/transactions",
  transactionImport: "/transactions/import",
  /** 부부 일정 — 독립 페이지였다가 가계부의 "일정" 보기로 병합됐다. 구 `/schedule` 경로는 리다이렉트만 남는다. */
  schedule: "/transactions?view=일정",
  categories: "/categories",
  accounts: "/accounts",
  plan: "/plan",
  goals: "/goals",
  settings: "/settings",
  /** 절감 점검(소비·보험·연말정산) — 주 메뉴에 없고 홈 코칭·계획 실적 분석에서 들어간다. */
  savingsReview: "/review",
  /** 부부 할일 — 주 메뉴에 없고 홈의 "우리 할일" 카드에서 들어간다. */
  todos: "/todos",
  /** 지출 묶음(결혼 준비 등) — 주 메뉴에 없고 가계부 상단 버튼으로 들어간다. */
  expenseProjects: "/expense-projects",
  /** 연말 부부 결산(`?year=`) — 주 메뉴에 없고 홈 연말 카드·계획 실적 분석에서 들어간다. */
  yearReview: "/year-review",
  monthClose: "/month-close",
  /** 경조사 장부 — 주 메뉴에 없고 가계부 상단 버튼·경조사비 거래의 수정 폼에서 들어간다. */
  gifts: "/gifts",
  /** 함께 사기 목록 — 주 메뉴에 없고 목표 화면 위 버튼·알림함에서 들어간다. */
  wishlist: "/wishlist",
  login: "/login",
  inviteAccept: "/invite/accept",
  authCallback: "/auth/callback",
} as const;

/** `/transactions`의 세그먼트(`?view=`) — 캘린더는 공유하고 아래 목록만 바뀐다. */
export const LEDGER_VIEWS = ["내역", "일정"] as const;
export type LedgerView = (typeof LEDGER_VIEWS)[number];

/** `/plan`의 세그먼트(`?view=`). PlanPage가 이 값을 그대로 탭 라벨로 쓴다. */
export const PLAN_VIEWS = ["이번 달", "연간"] as const;
type PlanView = (typeof PLAN_VIEWS)[number];

export function planViewLink(view: PlanView): string {
  return `${ROUTES.plan}?view=${view}`;
}

/** 계획 › 연간을 그해로 연다 — AnnualPlanPanel이 처음 그릴 해를 `?year=`에서 읽는다(연말 결산의 "새해 계획 세우기"). */
export function annualPlanLink(year: number): string {
  return `${planViewLink("연간")}&year=${year}`;
}

/** 계획 › 연간 하단 "실적 분석"(구 연간리포트 `/reports/yearly`) 앵커. AnnualPlanPanel이 `section=분석`을 보고 스크롤한다. */
export const PLAN_ANALYSIS_SECTION = "분석";

export function planAnalysisLink(): string {
  return `${planViewLink("연간")}&section=${PLAN_ANALYSIS_SECTION}`;
}

/** 가계부의 반복 내역 관리 시트를 바로 여는 딥링크 — useLedgerDeepLinks가 `recurring=manage`를 소비한다. */
export function recurringManageLink(): string {
  return `${ROUTES.transactions}?recurring=manage`;
}

/** 가계부를 그 카테고리 지출 필터로 연다(코칭 조언의 "보기") — TransactionsPage가 `category`·`month`를 소비한다.
 * `yearMonth`가 없으면 지금 보고 있던 달 그대로. */
export function ledgerCategoryLink(categoryId: number, yearMonth?: string | null): string {
  const params = new URLSearchParams({ category: String(categoryId) });
  if (yearMonth) params.set("month", yearMonth);
  return `${ROUTES.transactions}?${params.toString()}`;
}

/** 그 달 가계부(내역)를 연다 — 홈 무지출 줄. 보던 달은 `?month=`에 둔다(useLedgerDeepLinks). */
export function ledgerMonthLink(yearMonth: string): string {
  return `${ROUTES.transactions}?month=${yearMonth}`;
}

/** 그 달 가계부를 열고 정산 창을 띄운다 — 백엔드 `email_templates.settlement_ledger_link`(알림·월간 메일)와 같은 주소. */
export function ledgerSettlementLink(yearMonth: string): string {
  return `${ROUTES.transactions}?settlement=${yearMonth}`;
}

/** 가계부에서 배우자에게 물어본 질문 하나를 연다(알림함·메일 — 서버 `email_messages.transaction_question_link`와 같은 모양). */
export function ledgerQuestionLink(questionId: number): string {
  return `${ROUTES.transactions}?question=${questionId}`;
}

/** 가계부에서 거래 하나의 "배우자에게 물어보기" 창을 연다(큰 지출 알림 — 이미 물어봤으면 그 대화). */
export function ledgerAskLink(transactionId: number): string {
  return `${ROUTES.transactions}?ask=${transactionId}`;
}

/** 가계부에서 해결 안 된 질문 목록을 연다(홈 "확인할 것"). */
export function ledgerQuestionsLink(): string {
  return `${ROUTES.transactions}?questions=open`;
}

/** 가계부를 전체 기간 검색으로 연다(절감 점검의 가게별 지출). */
export function ledgerSearchLink(query: string): string {
  return `${ROUTES.transactions}?${new URLSearchParams({ q: query }).toString()}`;
}

/** 설정 › 태그의 "이 태그 거래 보기" — 전체 기간에서 태그 이름으로 찾고 그 태그로 거른다(`useLedgerDeepLinks`). */
export function ledgerTagLink(tag: { id: number; name: string }): string {
  const params = new URLSearchParams({ tag: String(tag.id), q: tag.name });
  return `${ROUTES.transactions}?${params.toString()}`;
}

/** 지난 경조사 일정에서 장부의 낸 돈 폼을 연다(홈 "장부에 적기") — GiftLedgerPage가 `from_event`를 소비한다. */
export function giftFromEventLink(eventId: number): string {
  return `${ROUTES.gifts}?from_event=${eventId}`;
}

/** 장부에서 한 사람의 기록 창을 연다(경조사 전날 알림) — GiftLedgerPage가 `person`을 소비한다. */
export function giftPersonLink(name: string): string {
  return `${ROUTES.gifts}?${new URLSearchParams({ person: name }).toString()}`;
}

export function expenseProjectLink(projectId: number): string {
  return `${ROUTES.expenseProjects}/${projectId}`;
}

/** 월말 정리 — 그 달을 닫으며 볼 다섯 단계. 백엔드 `email_templates.retrospective_links`(월간 메일)와 같은 주소. */
export function monthCloseLink(yearMonth?: string): string {
  return yearMonth ? `${ROUTES.monthClose}?month=${yearMonth}` : ROUTES.monthClose;
}

/** 계획 › 이번 달을 그 달로 연다 — CashflowPlanTab이 `?month=`을 읽는다. */
export function planMonthLink(yearMonth: string): string {
  return `${planViewLink("이번 달")}&month=${yearMonth}`;
}

export function yearReviewLink(year: number): string {
  return `${ROUTES.yearReview}?year=${year}`;
}

/** 끝난 챌린지 다시 하기 — GoalsTab이 `?repeat=`을 소비해 채워진 새 챌린지 폼을 연다. */
export function goalRepeatLink(goalId: number): string {
  return `${ROUTES.goals}?repeat=${goalId}`;
}

export function goalDetailLink(goalId: number): string {
  return `${ROUTES.goals}/${goalId}`;
}

/** `/accounts`의 접이식 섹션(`?section=`). AccountsPage가 이 값을 그대로 섹션 제목으로 쓴다. */
export const ACCOUNTS_SECTIONS = ["계좌", "저축·투자", "부동산", "대출", "통장 구성"] as const;
export type AccountsSection = (typeof ACCOUNTS_SECTIONS)[number];

export function accountsSectionLink(section: AccountsSection): string {
  return `${ROUTES.accounts}?section=${section}`;
}

/** `/review`의 탭(`?tab=`). SavingsReviewPage가 이 값을 그대로 탭 라벨로 쓴다. */
export const SAVINGS_REVIEW_TABS = ["소비", "보험", "연말정산"] as const;
type SavingsReviewTab = (typeof SAVINGS_REVIEW_TABS)[number];

/** `/todos`의 탭(`?tab=`). */
export const TODO_TABS = ["진행 중", "완료"] as const;
export const GIFT_TABS = ["사람별", "기록"] as const;

export function savingsReviewLink(tab?: SavingsReviewTab): string {
  return tab ? `${ROUTES.savingsReview}?tab=${tab}` : ROUTES.savingsReview;
}
