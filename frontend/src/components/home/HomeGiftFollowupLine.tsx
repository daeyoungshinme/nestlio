import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { dismissGiftPendingEvent, fetchGiftPendingEvents, undismissGiftPendingEvent } from "@/api/gifts";
import { NOTICE_ROW_CLASS } from "@/components/home/HomeNoticeList";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { giftFromEventLink } from "@/constants/routes";
import { TOUCH_TARGET_MIN } from "@/constants/uiSizes";
import type { GiftPendingEventOut } from "@/types";
import { giftEventWhen, giftTotalsLine } from "@/utils/gifts";
import { toast } from "@/utils/toast";

/** 홈 "경조사 장부에 적기" — 지난 2주의 경조사 일정 중 장부에 낸 돈이 없는 것(가장 최근 하나, 나머지는 건수).
 * 누르면 장부가 그 일정 값으로 채운 낸 돈 폼을 연다. 돈을 내지 않은 행사는 "괜찮아요"로 넘긴다(부부 함께, 토스트로 되돌리기).
 * 보조 위젯이라 로딩 중·실패·없으면 그리지 않는다. */
export default function HomeGiftFollowupLine({ today }: { today: string }) {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: QUERY_KEYS.giftPendingEvents, queryFn: fetchGiftPendingEvents });
  const undo = useMutation({
    mutationFn: undismissGiftPendingEvent,
    onSettled: () => qc.invalidateQueries({ queryKey: QUERY_KEYS.giftPendingEvents }),
  });
  const dismiss = useMutation({
    mutationFn: (event: GiftPendingEventOut) => dismissGiftPendingEvent(event.event_id),
    onSuccess: (_, event) => {
      qc.setQueryData<GiftPendingEventOut[]>(QUERY_KEYS.giftPendingEvents, (rows) =>
        rows?.filter((r) => r.event_id !== event.event_id),
      );
      toast(`${event.title} — 장부에 적지 않고 넘겼어요.`, "success", {
        label: "되돌리기",
        onClick: () => undo.mutate(event.event_id),
      });
    },
    onSettled: () => qc.invalidateQueries({ queryKey: QUERY_KEYS.giftPendingEvents }),
  });

  const latest = data?.[0];
  if (!latest) return null;
  const more = data.length - 1;

  return (
    <div className="flex items-stretch">
      <Link to={giftFromEventLink(latest.event_id)} className={`${NOTICE_ROW_CLASS} min-w-0 flex-1`}>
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
      <button
        type="button"
        onClick={() => dismiss.mutate(latest)}
        disabled={dismiss.isPending}
        aria-label={`${latest.title} 장부에 적지 않고 넘기기`}
        className={`${TOUCH_TARGET_MIN} shrink-0 px-3 text-xs text-gray-500 hover:bg-gray-50 disabled:opacity-50 dark:text-gray-400 dark:hover:bg-gray-800`}
      >
        괜찮아요
      </button>
    </div>
  );
}
