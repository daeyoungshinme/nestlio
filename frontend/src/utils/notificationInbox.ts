import { shiftDateIso } from "@/utils/date";
import type { NotificationOut } from "@/types";

/** 읽은 알림은 이 날수까지만 알림함에 펼쳐 둔다 — 하루 2~5건이 쌓여 서버가 주는 50건이 2~3주치라 다 펼치면 창 안 스크롤이 길다. */
export const INBOX_RECENT_DAYS = 7;

/** 알림함 목록을 보일 것(안 읽은 알림 + 최근 읽은 알림)과 "지난 알림"으로 접을 것(오래된 읽은 알림)으로 나눈다. 순서는 그대로
 * (서버가 최신순). `sent_at`은 KST 벽시계 문자열이라 앞 10자가 보낸 날이다. */
export function splitInbox(
  items: readonly NotificationOut[],
  todayIso: string,
): { recent: NotificationOut[]; older: NotificationOut[] } {
  const cutoff = shiftDateIso(todayIso, -INBOX_RECENT_DAYS);
  const recent: NotificationOut[] = [];
  const older: NotificationOut[] = [];
  for (const n of items) {
    (!n.is_read || n.sent_at.slice(0, 10) >= cutoff ? recent : older).push(n);
  }
  return { recent, older };
}
