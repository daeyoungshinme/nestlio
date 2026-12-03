import type { LucideIcon } from "lucide-react";
import { ChevronRight, Receipt, Scissors } from "lucide-react";
import { Link } from "react-router-dom";
import { isDeductionSeason } from "@/components/review/cardDeductionAdvice";
import { savingsReviewLink } from "@/constants/routes";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { currentYearMonth } from "@/utils/date";

/** 절감 점검(`/review`) 진입 카드 — 주 메뉴에 없는 화면이라 홈과 계획 › 실적 분석에 둔다.
 * 계산이 무거워(최근 몇 달 거래·예산·보험 — settings.spending_review_lookback_months) 홈에서 금액을 미리 불러오지 않고 링크만 둔다.
 * 11~2월에는 연말정산 탭으로 바로 가는 줄을 하나 더 보여준다. */
export default function SavingsReviewLinkCard() {
  return (
    <>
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

function ReviewLink({ to, icon: Icon, title, hint }: { to: string; icon: LucideIcon; title: string; hint: string }) {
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
