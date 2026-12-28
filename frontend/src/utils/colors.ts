/** 상태/심각도별 Tailwind 색상 매핑을 한 곳에 모아둔다 - 컴포넌트에서 조건부 색상 클래스를
 * 직접 작성하지 않고 항상 이 유틸을 통해서만 가져온다 (growlio의 utils/colors.ts 컨벤션과 동일). */

import type { CoverageStatus, SavingsProductType } from "@/types";

type InsightSeverity = "info" | "warning" | "critical";

const INSIGHT_SEVERITY_STYLE: Record<InsightSeverity, string> = {
  info: "bg-blue-50 dark:bg-blue-950 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800",
  warning:
    "bg-amber-50 dark:bg-amber-950 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800",
  critical: "bg-red-50 dark:bg-red-950 text-red-700 dark:text-red-300 border-red-200 dark:border-red-800",
};

export function insightSeverityStyle(severity: InsightSeverity): string {
  return INSIGHT_SEVERITY_STYLE[severity];
}

const CATEGORY_TYPE_STYLE: Record<"fixed" | "variable" | "irregular", string> = {
  fixed: "bg-indigo-50 dark:bg-indigo-950 text-indigo-600 dark:text-indigo-400",
  variable: "bg-teal-50 dark:bg-teal-950 text-teal-600 dark:text-teal-400",
  irregular: "bg-rose-50 dark:bg-rose-950 text-rose-600 dark:text-rose-400",
};

export function categoryTypeBadgeStyle(type: "fixed" | "variable" | "irregular"): string {
  return CATEGORY_TYPE_STYLE[type];
}

const TRANSACTION_TYPE_STYLE: Record<"income" | "expense", string> = {
  income: "bg-primary-50 dark:bg-primary-950 text-primary-600 dark:text-primary-400",
  expense: "bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-400",
};

export function transactionTypeBadgeStyle(type: "income" | "expense"): string {
  return TRANSACTION_TYPE_STYLE[type];
}

const TRANSACTION_AMOUNT_TEXT: Record<"income" | "expense", string> = {
  income: "text-primary-600 dark:text-primary-400",
  expense: "text-gray-700 dark:text-gray-300",
};

export function transactionAmountTextColor(type: "income" | "expense"): string {
  return TRANSACTION_AMOUNT_TEXT[type];
}

export type PlanStatus = "ok" | "warn" | "critical";

const PLAN_STATUS_BAR: Record<PlanStatus, string> = {
  ok: "bg-primary-500",
  warn: "bg-amber-500",
  critical: "bg-red-500",
};

const PLAN_STATUS_TEXT: Record<PlanStatus, string> = {
  ok: "text-primary-600 dark:text-primary-400",
  warn: "text-amber-600 dark:text-amber-400",
  critical: "text-red-600 dark:text-red-400",
};

export function planStatusBarClass(status: PlanStatus): string {
  return PLAN_STATUS_BAR[status];
}

export function planStatusTextClass(status: PlanStatus): string {
  return PLAN_STATUS_TEXT[status];
}

const PLAN_STATUS_PRIORITY: Record<PlanStatus, number> = { ok: 0, warn: 1, critical: 2 };

/** 두 PlanStatus 중 더 심각한 쪽을 고른다 — 저축/투자처럼 두 그룹의 상태를 하나로 합쳐 보여줄 때
 * 쓴다(PlanSectionAccordion의 저축·투자 헤더가 이번 달/연간 뷰 양쪽에서 공유). null은 "아직 계산 불가"로 취급해
 * 상대편 값을 그대로 반환한다. */
export function worseStatus(a: PlanStatus | null, b: PlanStatus | null): PlanStatus | null {
  if (a === null) return b;
  if (b === null) return a;
  return PLAN_STATUS_PRIORITY[a] >= PLAN_STATUS_PRIORITY[b] ? a : b;
}


const SAVINGS_PRODUCT_TYPE_BADGE_STYLE: Record<SavingsProductType, string> = {
  savings: "bg-primary-50 dark:bg-primary-950 text-primary-600 dark:text-primary-400",
  investment: "bg-blue-50 dark:bg-blue-950 text-blue-600 dark:text-blue-400",
  real_estate: "bg-amber-50 dark:bg-amber-950 text-amber-600 dark:text-amber-400",
  emergency_fund: "bg-rose-50 dark:bg-rose-950 text-rose-600 dark:text-rose-400",
};

const SAVINGS_PRODUCT_TYPE_DOT: Record<SavingsProductType, string> = {
  savings: "bg-primary-500",
  investment: "bg-blue-500",
  real_estate: "bg-amber-500",
  emergency_fund: "bg-rose-500",
};

const SAVINGS_PRODUCT_TYPE_LABEL: Record<SavingsProductType, string> = {
  savings: "저축",
  investment: "투자",
  real_estate: "부동산",
  emergency_fund: "비상금",
};

export function savingsProductTypeBadgeStyle(type: SavingsProductType): string {
  return SAVINGS_PRODUCT_TYPE_BADGE_STYLE[type];
}

export function savingsProductTypeDotClass(type: SavingsProductType | undefined): string {
  return type ? SAVINGS_PRODUCT_TYPE_DOT[type] : "bg-gray-400 dark:bg-gray-600";
}

export function savingsProductTypeLabel(type: SavingsProductType): string {
  return SAVINGS_PRODUCT_TYPE_LABEL[type];
}

export function returnRateTextColor(pct: number): string {
  if (pct > 0) return "text-red-600 dark:text-red-400";
  if (pct < 0) return "text-blue-600 dark:text-blue-400";
  return "text-gray-500 dark:text-gray-400";
}

export function netWorthTextColor(netWorth: number): string {
  return netWorth >= 0 ? "text-primary-600 dark:text-primary-400" : "text-red-600 dark:text-red-400";
}

export type InviteStatus = "pending" | "accepted" | "expired";

const INVITE_STATUS_TEXT: Record<InviteStatus, string> = {
  pending: "text-blue-600 dark:text-blue-400",
  accepted: "text-primary-600 dark:text-primary-400",
  expired: "text-gray-400 dark:text-gray-500",
};

const INVITE_STATUS_LABEL: Record<InviteStatus, string> = {
  pending: "대기중",
  accepted: "수락됨",
  expired: "만료됨",
};

export function inviteStatusTextClass(status: InviteStatus): string {
  return INVITE_STATUS_TEXT[status];
}

export function inviteStatusLabel(status: InviteStatus): string {
  return INVITE_STATUS_LABEL[status];
}

type ConnectionStatus = "connected" | "disconnected";

const CONNECTION_STATUS_BADGE: Record<ConnectionStatus, string> = {
  connected: "bg-primary-50 dark:bg-primary-950 text-primary-700 dark:text-primary-300",
  disconnected: "bg-gray-100 dark:bg-gray-800 text-gray-500 dark:text-gray-400",
};

const CONNECTION_STATUS_LABEL: Record<ConnectionStatus, string> = {
  connected: "연결됨",
  disconnected: "연결 안 됨",
};

export function connectionStatusBadgeClass(status: ConnectionStatus): string {
  return CONNECTION_STATUS_BADGE[status];
}

export function connectionStatusLabel(status: ConnectionStatus): string {
  return CONNECTION_STATUS_LABEL[status];
}

/** 재무목표/챌린지가 공유하는 진행 상태 배지 타입 — 두 리소스가 각자 손으로 구현하던
 * 배지 색상표(구 challengeStatusBadgeClass 등)를 하나로 합친 것. 목표는 goalStatus.ts가,
 * 챌린지는 각 컴포넌트가 자신의 status 값을 이 타입으로 매핑해 재사용한다. */
/** `exceeded`는 지출 상한 챌린지가 상한을 넘은 상태. */
export type ProgressStatus = "on_track" | "behind" | "achieved" | "expired" | "exceeded" | "neutral";

const PROGRESS_STATUS_BADGE: Record<ProgressStatus, string> = {
  on_track: "bg-blue-50 dark:bg-blue-950 text-blue-700 dark:text-blue-300",
  behind: "bg-amber-50 dark:bg-amber-950 text-amber-700 dark:text-amber-300",
  achieved: "bg-primary-50 dark:bg-primary-950 text-primary-700 dark:text-primary-300",
  expired: "bg-gray-100 dark:bg-gray-800 text-gray-500 dark:text-gray-400",
  exceeded: "bg-red-50 dark:bg-red-950 text-red-700 dark:text-red-300",
  neutral: "bg-gray-100 dark:bg-gray-800 text-gray-500 dark:text-gray-400",
};

const PROGRESS_STATUS_LABEL: Record<ProgressStatus, string> = {
  on_track: "정상",
  behind: "지연",
  achieved: "달성",
  expired: "기간종료",
  exceeded: "넘었어요",
  neutral: "진행중",
};

export function progressStatusBadgeClass(status: ProgressStatus): string {
  return PROGRESS_STATUS_BADGE[status];
}

export function progressStatusLabel(status: ProgressStatus): string {
  return PROGRESS_STATUS_LABEL[status];
}

export type AssetCategory = "accounts" | "savings_investment" | "real_estate";

/** 자산현황 도넛(계좌/저축·투자/부동산 구성비) 전용 팔레트. 파이 조각이 서로 모두 인접하는
 * all-pairs 형태라 dataviz 스킬 검증 스크립트로 라이트/다크 모두 CVD·명도 기준 통과를 확인한
 * 조합(라이트 모드 부동산 슬라이스만 배경 대비 WARN)이다 — 색만으로 구분하지 않도록
 * AssetCompositionDonut은 항상 텍스트 범례를 함께 그린다. 대출은 파이 슬라이스(같은 부호끼리의
 * 부분-전체 비교)에 넣지 않는다 — 자산(+)과 부채를 같은 도넛에 양수 조각으로 섞으면 대출도
 * 자산의 일부처럼 읽히는 오독이 생긴다(실제로 겪은 문제). 대출은 AssetCompositionDonut 범례에도
 * 넣지 않고, AccountsSnapshotCard가 순자산 아래 "총자산 − 대출 = 순자산" 계산식 텍스트로 별도
 * 표시한다. savings/investment 저축상품 배지 색(SAVINGS_PRODUCT_TYPE_*)과는 다른 축(자산
 * "대분류" vs 저축상품 "세부 유형")이라 의도적으로 별개 팔레트를 쓴다. */
const ASSET_CATEGORY_CHART_COLOR: Record<AssetCategory, { light: string; dark: string }> = {
  accounts: { light: "#2a78d6", dark: "#3987e5" },
  savings_investment: { light: "#eb6834", dark: "#d95926" },
  real_estate: { light: "#1baf7a", dark: "#199e70" },
};

export function assetCategoryChartColor(category: AssetCategory, isDark: boolean): string {
  return ASSET_CATEGORY_CHART_COLOR[category][isDark ? "dark" : "light"];
}

/** recharts Tooltip 테마 — 기본 툴팁은 다크모드에서 흰 박스라 대비가 깨진다. `<Tooltip {...chartTooltipStyle(isDark)} />`. */
export function chartTooltipStyle(isDark: boolean) {
  const color = isDark ? "#f9fafb" : "#111827";
  return {
    contentStyle: {
      fontSize: 12,
      borderRadius: 8,
      border: `1px solid ${isDark ? "#374151" : "#E5E7EB"}`,
      backgroundColor: isDark ? "#1f2937" : "#ffffff",
      color,
    },
    labelStyle: { color },
    itemStyle: { color },
  };
}

const NET_WORTH_TREND_CHART_COLOR = { light: "#2563EB", dark: "#60a5fa" };

/** 순자산 추이 차트(NetWorthTrendChart) 전용 단색 라인/그라디언트 색상. 어두운 배경에서
 * 대비가 낮아지는 라이트용 블루 대신 dark 모드에서는 더 밝은 톤(blue-400)을 쓴다. */
export function netWorthTrendChartColor(isDark: boolean): string {
  return NET_WORTH_TREND_CHART_COLOR[isDark ? "dark" : "light"];
}

/** 저축 추이 스파크라인(대시보드) 라인 색상. 앱 accent(primary=emerald)와 통일하고,
 * dark 모드에서는 대비를 위해 primary-400 톤을 쓴다. */
const SAVINGS_TREND_CHART_COLOR = { light: "#059669", dark: "#34D399" };

export function savingsTrendChartColor(isDark: boolean): string {
  return SAVINGS_TREND_CHART_COLOR[isDark ? "dark" : "light"];
}

/** 수입/지출 2계열 막대·라인 차트(연간 리포트 등) 색상. 수입은 앱 accent(primary), 지출은
 * red. 둘 다 dark 모드에서는 한 단계 밝은 톤으로 대비를 확보한다. */
const INCOME_EXPENSE_CHART_COLOR: Record<"income" | "expense", { light: string; dark: string }> = {
  income: { light: "#059669", dark: "#34D399" },
  expense: { light: "#DC2626", dark: "#F87171" },
};

export function incomeExpenseChartColor(kind: "income" | "expense", isDark: boolean): string {
  return INCOME_EXPENSE_CHART_COLOR[kind][isDark ? "dark" : "light"];
}

/** 카테고리 색상이 지정되지 않은 항목(계획 화면 스와치 등)의 폴백. gray-400은 라이트/다크
 * 배경 모두에서 충분히 보이므로 단일 값으로 둔다. */
export const CATEGORY_SWATCH_FALLBACK_COLOR = "#9CA3AF";

/** 새 카테고리 폼의 기본 색상 (사용자가 색상 선택기로 바꾸기 전 초기값). */
export const DEFAULT_CATEGORY_COLOR = "#888888";

export function growlioLinkedBadgeStyle(): string {
  return "bg-blue-50 dark:bg-blue-950 text-blue-700 dark:text-blue-300";
}

export function linkedGoalBadgeStyle(): string {
  return "bg-primary-50 dark:bg-primary-950 text-primary-700 dark:text-primary-300";
}

/** 대시보드 상단 목표 카드의 D-day(목표일까지 남은 일수) 배지. */
export function goalDeadlineBadgeStyle(): string {
  return "bg-primary-50 dark:bg-primary-950 text-primary-700 dark:text-primary-300";
}

/** 대시보드 목표 카드의 "N개월 연속" 저축 페이스 유지 배지. */
export function savingsStreakBadgeStyle(): string {
  return "bg-amber-50 dark:bg-amber-950 text-amber-700 dark:text-amber-300";
}

const RECURRING_LINK_BADGE_STYLE: Record<"active" | "inactive", string> = {
  active: "bg-indigo-50 dark:bg-indigo-950 text-indigo-600 dark:text-indigo-400",
  inactive: "bg-gray-100 dark:bg-gray-800 text-gray-400 dark:text-gray-500",
};

const RECURRING_LINK_BADGE_LABEL: Record<"active" | "inactive", string> = {
  active: "자동 반영 중",
  inactive: "반복내역 비활성",
};

export function recurringLinkBadgeStyle(active: boolean): string {
  return RECURRING_LINK_BADGE_STYLE[active ? "active" : "inactive"];
}

export function recurringLinkBadgeLabel(active: boolean): string {
  return RECURRING_LINK_BADGE_LABEL[active ? "active" : "inactive"];
}

/** FormInput의 에러 상태 테두리(에러 시 input에 덧씌우는 border+focus ring). */
export function formErrorBorderClass(): string {
  return "border-red-400 dark:border-red-500 focus:ring-red-400";
}

/** FormInput의 에러 메시지 텍스트 색상. */
export function formErrorTextClass(): string {
  return "text-red-500";
}

/** 폼 바깥에 단독으로 뜨는 에러 문구(로그인·초대 수락·가져오기 실패 등) — 다크모드 대비까지 맞춘 버전. */
export function errorMessageTextClass(): string {
  return "text-red-600 dark:text-red-400";
}

/** 성공 콜아웃 박스(배경+테두리)와 본문 — 이메일 인증 완료 등. */
export function successCalloutClass(): string {
  return "bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-700";
}

export function successCalloutTextClass(): string {
  return "text-green-700 dark:text-green-300";
}

/** 가계부 달력 칸의 무지출 날 표시 — sm 이상은 작은 글자 배지, 모바일은 점 하나(일정 점은 primary라 색을 달리한다). */
export function noSpendBadgeClass(): string {
  return "bg-green-50 text-green-700 dark:bg-green-900/30 dark:text-green-300";
}

export function noSpendDotClass(): string {
  return "bg-green-500 dark:bg-green-400";
}

/** 에러 콜아웃 박스(배경+테두리)와 본문 — 페이지 단독 실패 안내. */
export function errorCalloutClass(): string {
  return "bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-700";
}

export function errorCalloutTextClass(): string {
  return "text-red-700 dark:text-red-300";
}

/** 삭제·제거 같은 파괴적 동작의 색. 컴포넌트마다 red-*를 따로 적던 것을 한곳에서.
 * outline=테두리 버튼, solid=확인 모달 주 버튼, hover=평소엔 중립이다가 hover에만 빨강(아이콘 버튼·로그아웃),
 * menu=드롭다운 메뉴 항목, icon=경고 아이콘. */
const DANGER_CLASS = {
  outline:
    "border border-red-300 dark:border-red-700 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950",
  solid: "bg-red-600 text-white hover:bg-red-700",
  hover:
    "hover:text-red-600 dark:hover:text-red-400 hover:bg-red-50 dark:hover:bg-red-950 hover:border-red-300 dark:hover:border-red-700",
  menu: "text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950",
  icon: "text-red-500",
} as const;

export function dangerActionClass(kind: keyof typeof DANGER_CLASS): string {
  return DANGER_CLASS[kind];
}

/** 주의·제안 문구(amber) — "최근 평균 제안값", 반복거래 연동 안내, 벤치마크 초과 등. PlanStatus "warn"과 같은 톤. */
export function cautionTextClass(): string {
  return PLAN_STATUS_TEXT.warn;
}

export type TodoUrgency = "overdue" | "today" | "soon";

const TODO_URGENCY_BADGE: Record<TodoUrgency, string> = {
  overdue: "bg-red-50 dark:bg-red-950 text-red-700 dark:text-red-300",
  today: "bg-amber-50 dark:bg-amber-950 text-amber-700 dark:text-amber-300",
  soon: "bg-primary-50 dark:bg-primary-950 text-primary-600 dark:text-primary-400",
};

/** 할일 긴급도 배지(기한 지남·오늘까지·D-n). */
export function todoUrgencyBadgeClass(urgency: TodoUrgency): string {
  return TODO_URGENCY_BADGE[urgency];
}

const TODO_PRIORITY_BADGE: Record<"urgent" | "high" | "low", string> = {
  urgent: "bg-red-600 dark:bg-red-500 text-white",
  high: "bg-amber-50 dark:bg-amber-950 text-amber-700 dark:text-amber-300",
  low: "bg-gray-100 dark:bg-gray-800 text-gray-500 dark:text-gray-400",
};

/** 할일 우선순위 배지(보통은 배지 없음). 긴급은 채운 빨강이라 연한 빨강 "기한 지남" 배지와 구분된다. */
export function todoPriorityBadgeClass(priority: "urgent" | "high" | "low"): string {
  return TODO_PRIORITY_BADGE[priority];
}

/** 할일·일정의 "담당 X" 배지 — 홈 카드와 목록이 같은 톤을 쓴다. */
export function assigneeBadgeClass(): string {
  return TRANSACTION_TYPE_STYLE.income;
}

/** 반복 주기·"각자" 같은 중립 보조 배지. */
export function neutralBadgeClass(): string {
  return TRANSACTION_TYPE_STYLE.expense;
}

/** 오류 화면(ErrorState)의 큰 경고 아이콘 — 본문보다 옅게. */
export function errorIllustrationClass(): string {
  return "text-red-300 dark:text-red-800";
}

/** 폼 필수 표시(*). */
export function requiredMarkClass(): string {
  return "text-red-500";
}

/** 에러 토스트 배경. */
export function errorToastBgClass(): string {
  return "bg-red-600";
}

/** 헤더 알림 벨의 안 읽은 개수 배지 배경(흰 글자와 함께). */
export function unreadCountBadgeClass(): string {
  return "bg-red-500 text-white";
}

/** "내 차례" 배지 — 각자 완료 할일에서 내 몫이 남았을 때. */
export function todoMyTurnBadgeClass(): string {
  return TRANSACTION_TYPE_STYLE.income;
}

/** 주의·제안 콜아웃 박스(amber 배경 + 진한 본문) — SuggestionHint, 비상금 보충 안내. */
export function cautionCalloutClass(): string {
  return "bg-amber-50 dark:bg-amber-950";
}

export function cautionCalloutTextClass(): string {
  return "text-amber-700 dark:text-amber-300";
}

/** FormInput의 실시간 프리뷰(정보성) 텍스트 색상. */
export function formPreviewTextClass(): string {
  return "text-blue-600 dark:text-blue-400";
}

/** 금액 증감 등 방향성 값의 텍스트 색상 (InlineStatsBar 등).
 * positive는 앱 accent(primary)와 같은 emerald 계열이지만 의미가 "긍정적 방향"이라 별도 함수. */
const AMOUNT_TONE_TEXT: Record<"default" | "positive" | "negative", string> = {
  default: "text-gray-900 dark:text-gray-50",
  positive: "text-primary-600 dark:text-primary-400",
  negative: "text-red-600 dark:text-red-400",
};

export function amountToneClass(tone: "default" | "positive" | "negative"): string {
  return AMOUNT_TONE_TEXT[tone];
}

/** "반복" 개념 액센트(indigo) — 일정 화면의 반복 일정 아이콘/배지. colors.ts의
 * recurringLinkBadgeStyle(자동 반영 배지)과 색은 같지만 문구/용도가 달라 별도 함수로 둔다. */
export function recurringAccentIconClass(): string {
  return "text-indigo-500";
}

const COVERAGE_STATUS_BADGE: Record<CoverageStatus, string> = {
  over: "bg-amber-50 dark:bg-amber-950 text-amber-700 dark:text-amber-300",
  ok: "bg-primary-50 dark:bg-primary-950 text-primary-700 dark:text-primary-300",
  gap: "bg-blue-50 dark:bg-blue-950 text-blue-700 dark:text-blue-300",
  no_target: "bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-400",
};

/** 보험 보장 현황표 상태 배지 — 과다(줄일 후보, amber)·적정(primary)·부족(줄이지 말 곳, blue)·기준 없음(gray). */
export function coverageStatusBadgeClass(status: CoverageStatus): string {
  return COVERAGE_STATUS_BADGE[status];
}

/** 다중 선택 칩(선택/미선택) — 보험 보장 태그 등. 반복 규칙 칩(indigo)과 달리 앱 accent(primary)를 쓴다. */
export function selectableChipClass(selected: boolean): string {
  return selected
    ? "bg-primary text-white"
    : "bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-300 hover:bg-gray-200 dark:hover:bg-gray-700";
}

/** 반복 규칙 선택 칩(활성 상태) — RecurringForm의 요일/주기 토글. */
export function recurringSelectedChipClass(): string {
  return "bg-indigo-600 text-white";
}

/** 고른 칩(둥근 선택 칩의 활성 상태) — 카테고리 칩, 가계부 '누가 썼나 합계' 칩. 모양·크기는 호출부가 붙인다. */
export function selectedChipClass(): string {
  return "border-primary-500 bg-primary-50 dark:bg-primary-950 text-primary-700 dark:text-primary-300 font-semibold";
}

/** 켜진 상태의 accent 테두리 버튼(옅은 배경) — 필터 적용 중 버튼, 목표 폼의 현재 단계. */
export function activeOutlineClass(): string {
  return "border-primary-300 dark:border-primary-700 bg-primary-50 dark:bg-primary-950 text-primary-600 dark:text-primary-400";
}

/** accent 테두리 버튼·칩(배경 없이 테두리와 글자만) — "다음 목표 만들기" 링크, 카테고리 제안 칩. 모양·크기는 호출부가 붙인다. */
export function accentOutlineClass(): string {
  return "border border-primary-300 dark:border-primary-700 text-primary-700 dark:text-primary-300 hover:bg-primary-50 dark:hover:bg-primary-950";
}

export type AccountSlotStatus = "ok" | "missing" | "optional" | "duplicate";

const ACCOUNT_SLOT_STATUS_BADGE: Record<AccountSlotStatus, string> = {
  ok: "bg-primary-50 dark:bg-primary-950 text-primary-700 dark:text-primary-300",
  missing: "bg-amber-50 dark:bg-amber-950 text-amber-700 dark:text-amber-300",
  duplicate: "bg-amber-50 dark:bg-amber-950 text-amber-700 dark:text-amber-300",
  optional: "bg-gray-100 dark:bg-gray-800 text-gray-500 dark:text-gray-400",
};

/** 통장 구성 칸 상태 배지(지정됨·없음·여러 개·선택). */
export function accountSlotStatusBadgeClass(status: AccountSlotStatus): string {
  return ACCOUNT_SLOT_STATUS_BADGE[status];
}

const WISH_VOTE_BADGE: Record<"like" | "rethink", string> = {
  like: "bg-primary-50 dark:bg-primary-950 text-primary-700 dark:text-primary-300",
  rethink: "bg-amber-50 dark:bg-amber-950 text-amber-700 dark:text-amber-300",
};

/** 함께 사기 목록의 배우자 의견 배지 — 좋아요는 accent, 다시 생각해요는 amber. */
export function wishVoteBadgeClass(vote: "like" | "rethink"): string {
  return WISH_VOTE_BADGE[vote];
}
