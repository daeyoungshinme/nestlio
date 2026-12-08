import type { LucideIcon } from "lucide-react";
import { CalendarCheck, ChevronRight, Receipt, Scissors } from "lucide-react";
import { Link } from "react-router-dom";
import { isDeductionSeason } from "@/components/review/cardDeductionAdvice";
import { savingsReviewLink, yearReviewLink } from "@/constants/routes";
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
 * 11~2월에는 연말정산 탭으로, 12~1월에는 연말 부부 결산(`/year-review`)으로 바로 가는 줄을 하나씩 더 보여준다. */
export default function SavingsReviewLinkCard() {
  const reviewYear = yearReviewSeasonYear(currentYearMonth());
  return (
    <>
      {reviewYear !== null && <YearReviewLink year={reviewYear} />}
      <ReviewLink to={savingsReviewLink()} icon={Scissors} title="절감 점검" hint="줄일 수 있는 지출과 보험료를 찾아봐요" />
      {isDeductionSeason(currentYearMonth()) && (
        <ReviewLink
          to={savingsReviewLink("연말정산")}
          icon={Receipt}
          title="연말정산 카드 공제"
          hint="신용카드와 체크카드 중 무엇이 유리한지 확인해요"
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
