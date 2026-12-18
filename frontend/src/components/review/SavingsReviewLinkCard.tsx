import type { LucideIcon } from "lucide-react";
import { CalendarCheck, CalendarPlus, ChevronRight, Receipt, Scissors } from "lucide-react";
import { Link } from "react-router-dom";
import { isDeductionSeason } from "@/components/review/cardDeductionAdvice";
import { annualPlanLink, savingsReviewLink, yearReviewLink } from "@/constants/routes";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { currentYearMonth } from "@/utils/date";

/** 연말 결산 철 — 12월은 올해, 1월은 지난해 결산을 권한다(그 밖의 달은 null). */
export function yearReviewSeasonYear(yearMonth: string): number | null {
  const year = Number(yearMonth.slice(0, 4));
  const month = Number(yearMonth.slice(5, 7));
  if (month === 12) return year;
  if (month === 1) return year - 1;
  return null;
}

/** 절감 점검(`/review`) 진입 카드 — 주 메뉴에 없는 화면이라 홈과 계획 › 실적 분석에 둔다.
 * 계산이 무거워(최근 몇 달 거래·예산·보험 — settings.spending_review_lookback_months) 홈에서 금액을 미리 불러오지 않고 링크만 둔다.
 * 11~2월에는 연말정산 탭으로, 12~1월에는 연말 부부 결산(`/year-review`)으로 바로 가는 줄을 하나씩 더 보여준다.
 * 홈은 새해 연간계획이 아직 비어 있으면(`DashboardOut.plan_year_to_start`) 결산 다음에 "계획 세우기" 줄도 넘긴다. */
export default function SavingsReviewLinkCard({
  planYearToStart = null,
  yearMonth,
}: {
  planYearToStart?: number | null;
  /** 철을 가를 달 — 홈은 자기가 고정한 달을 넘긴다(자정·월말을 넘겨 열어 둔 화면에서 다른 카드와 같은 달을 보게). */
  yearMonth?: string;
}) {
  const month = yearMonth ?? currentYearMonth();
  const reviewYear = yearReviewSeasonYear(month);
  return (
    <>
      {reviewYear !== null && <YearReviewLink year={reviewYear} />}
      {planYearToStart !== null && (
        <ReviewLink
          to={annualPlanLink(planYearToStart)}
          icon={CalendarPlus}
          title={`${planYearToStart}년 계획 세우기`}
          hint="아직 계획이 비어 있어요 — 지난해 계획·반복거래·평균으로 한 번에 채워요"
        />
      )}
      <ReviewLink to={savingsReviewLink()} icon={Scissors} title="절감 점검" hint="줄일 수 있는 지출과 보험료를 찾아봐요" />
      {isDeductionSeason(month) && (
        <ReviewLink
          to={savingsReviewLink("연말정산")}
          icon={Receipt}
          title="연말정산 미리 보기"
          hint="연금·주택·의료비·카드 공제를 확인해요"
        />
      )}
    </>
  );
}

/** 연말 부부 결산 진입 줄 — 홈·실적 분석(그해)이 쓴다. */
export function YearReviewLink({ year }: { year: number }) {
  return (
    <ReviewLink
      to={yearReviewLink(year)}
      icon={CalendarCheck}
      title={`${year}년 부부 결산`}
      hint="한 해 동안 쓰고 모은 돈, 이룬 목표를 함께 돌아봐요"
    />
  );
}

/** 화면으로 가는 카드형 한 줄 — 절감 점검·연말정산·연말 결산·새해 계획 진입이 같은 모양을 쓴다. */
export function ReviewLink({ to, icon: Icon, title, hint }: { to: string; icon: LucideIcon; title: string; hint: string }) {
  return (
    <Link
      to={to}
      className={`card flex items-center gap-3 ${TOUCH_TARGET_MIN_HEIGHT} hover:bg-gray-50 dark:hover:bg-gray-900 transition-colors`}
    >
      <Icon size={18} className="shrink-0 text-primary" aria-hidden="true" />
      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold text-gray-900 dark:text-gray-50">{title}</p>
        <p className="text-xs text-gray-500 dark:text-gray-400">{hint}</p>
      </div>
      <ChevronRight size={16} className="shrink-0 text-gray-400" aria-hidden="true" />
    </Link>
  );
}
