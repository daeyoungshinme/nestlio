/** 연간 리포트·카테고리 추이·연말 결산 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */
import type { BenchmarkGroup } from "@/types/categories";
import type { CategoryAmountOut, OwnerTotalsOut, TotalsOut } from "@/types/dashboard";
import type { CashflowSection } from "@/types/plan";
import type { GiftEventKind } from "@/types/gifts";
import type { ChallengeMetric } from "@/types/goals";
import type { TagSummaryOut } from "@/types/tags";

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
  /** 무지출 챌린지만 — 금액 대신 목표 날 수 */
  target_days?: number | null;
  /** 지출 상한 챌린지면 "category_cap" — required_amount는 지킨 상한. 구 캐시엔 없을 수 있다. */
  challenge_metric?: ChallengeMetric;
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
export interface YearReviewGiftKindOut {
  event_kind: GiftEventKind;
  count: number;
  given_total: string;
  received_total: string;
}

/** 그해 경조사 장부(장부 날짜 기준) — 낸 돈·받은 돈 합과 건수, 주고받은 사람 수, 행사 종류별(건수 많은 순). */
export interface YearReviewGiftsOut {
  given_total: string;
  given_count: number;
  received_total: string;
  received_count: number;
  people_count: number;
  by_kind: YearReviewGiftKindOut[];
}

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
  /** 그해 경조사 장부 — 기록이 없으면 null(칸이 없던 옛 응답은 undefined) */
  gifts?: YearReviewGiftsOut | null;
  /** 그해 연간계획 대비 실적 — 계획이 없으면 null */
  plan: YearReviewPlanOut | null;
  /** 지난해 같은 기간 — 그 기간 기록이 없으면 null */
  previous_year: YearReviewPreviousOut | null;
}
