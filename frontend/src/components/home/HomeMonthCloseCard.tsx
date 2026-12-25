import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { fetchMonthClose } from "@/api/dashboard";
import { NOTICE_ROW_CLASS } from "@/components/home/HomeNoticeList";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { monthCloseLink } from "@/constants/routes";
import { formatMonthOnly } from "@/utils/format";
import { isMonthCloseWindow, monthCloseDefaultMonth } from "@/utils/monthEnd";

/** 홈 "월말 정리" — 말일 사흘 전부터 다음 달 7일까지, 그 달을 닫으며 볼 단계가 남았을 때만 한 줄로 보이고 월말 정리 화면으로
 * 잇는다. 그 밖의 날에는 묻지 않는다. */
export default function HomeMonthCloseCard({ today }: { today: string }) {
  const inWindow = isMonthCloseWindow(today);
  const yearMonth = monthCloseDefaultMonth(today);
  const { data } = useQuery({
    queryKey: QUERY_KEYS.monthClose(yearMonth),
    queryFn: () => fetchMonthClose(yearMonth),
    enabled: inWindow,
  });
  if (!inWindow || !data || data.remaining === 0) return null;

  return (
    <Link to={monthCloseLink(data.year_month)} className={NOTICE_ROW_CLASS}>
      <div className="min-w-0">
        <p className="text-sm font-semibold text-gray-700 dark:text-gray-300">{formatMonthOnly(data.year_month)} 정리하기</p>
        <p className="mt-0.5 truncate text-xs text-gray-500 dark:text-gray-400">달을 닫기 전에 {data.remaining}가지가 남았어요</p>
      </div>
      <span className="shrink-0 text-xs font-medium text-primary-600 dark:text-primary-400">확인하기</span>
    </Link>
  );
}
