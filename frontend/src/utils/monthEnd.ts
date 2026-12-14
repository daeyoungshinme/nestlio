import { monthBounds, parseDateIso } from "@/utils/date";

/** 홈이 월말 안내(덜 채운 카드 실적, 다음 달 큰 지출)를 시작하는 때 — 말일까지 이만큼 남았을 때부터(오늘 포함). */
const NOTICE_DAYS = 10;

/** 오늘을 포함해 이번 달이 며칠 남았나(말일이면 1). */
export function daysLeftInMonth(today: string): number {
  const lastDay = parseDateIso(monthBounds(today.slice(0, 7)).date_to).getDate();
  return lastDay - parseDateIso(today).getDate() + 1;
}

export function isMonthEnd(today: string): boolean {
  return daysLeftInMonth(today) <= NOTICE_DAYS;
}
