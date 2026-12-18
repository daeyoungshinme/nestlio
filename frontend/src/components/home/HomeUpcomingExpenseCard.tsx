import { Link } from "react-router-dom";
import { NOTICE_ROW_CLASS } from "@/components/home/HomeNoticeList";
import { planViewLink } from "@/constants/routes";
import { useUpcomingExpenses } from "@/hooks/useUpcomingExpenses";
import { shiftYearMonth } from "@/utils/date";
import { formatKrw } from "@/utils/format";
import { isMonthEnd } from "@/utils/monthEnd";

/** 홈 "다음 달 큰 지출" — 월말 열흘 동안, 다음 달에 큰 비정기 지출이 있을 때만 한 줄로 보이고 이번 달 계획의 "다가오는 큰
 * 지출"로 잇는다. 그 밖의 날에는 묻지 않는다. */
export default function HomeUpcomingExpenseCard({ today }: { today: string }) {
  const yearMonth = today.slice(0, 7);
  const { data } = useUpcomingExpenses(yearMonth, isMonthEnd(today));
  const next = data?.months.find((m) => m.year_month === shiftYearMonth(yearMonth, 1));
  if (!isMonthEnd(today) || !next) return null;

  return (
    <Link
      to={planViewLink("이번 달")}
      className={NOTICE_ROW_CLASS}
    >
      <div className="min-w-0">
        <p className="text-sm font-semibold text-gray-700 dark:text-gray-300">다음 달 큰 지출 · {formatKrw(next.total)}</p>
        <p className="mt-0.5 truncate text-xs text-gray-500 dark:text-gray-400">
          {next.items[0].name} {formatKrw(next.items[0].amount)}
          {next.items.length > 1 ? ` 외 ${next.items.length - 1}건` : ""}
        </p>
      </div>
      <span className="shrink-0 text-xs font-medium text-primary-600 dark:text-primary-400">확인하기</span>
    </Link>
  );
}
