import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { fetchGiftPendingEvents } from "@/api/gifts";
import { NOTICE_ROW_CLASS } from "@/components/home/HomeNoticeList";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { giftFromEventLink } from "@/constants/routes";
import { giftEventWhen, giftTotalsLine } from "@/utils/gifts";

/** 홈 "경조사 장부에 적기" — 지난 2주의 경조사 일정 중 장부에 낸 돈이 없는 것(가장 최근 하나, 나머지는 건수).
 * 누르면 장부가 그 일정 값으로 채운 낸 돈 폼을 연다. 보조 위젯이라 로딩 중·실패·없으면 그리지 않는다. */
export default function HomeGiftFollowupLine({ today }: { today: string }) {
  const { data } = useQuery({ queryKey: QUERY_KEYS.giftPendingEvents, queryFn: fetchGiftPendingEvents });
  const latest = data?.[0];
  if (!latest) return null;
  const more = data.length - 1;

  return (
    <Link to={giftFromEventLink(latest.event_id)} className={NOTICE_ROW_CLASS}>
      <div className="min-w-0">
        <p className="truncate text-sm font-semibold text-gray-700 dark:text-gray-300">
          {giftEventWhen(latest.date, today)} {latest.title}
        </p>
        <p className="mt-0.5 truncate text-xs text-gray-500 dark:text-gray-400">
          {latest.person_name} · {giftTotalsLine(latest)}
          {more > 0 && ` · 장부에 안 적은 경조사 ${more}건 더`}
        </p>
      </div>
      <span className="shrink-0 text-xs font-medium text-primary-600 dark:text-primary-400">장부에 적기</span>
    </Link>
  );
}
