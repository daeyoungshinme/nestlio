import { monthBounds, parseDateIso, shiftYearMonth } from "@/utils/date";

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

/** 월말 정리를 권하는 때 — 말일 사흘 전부터 다음 달 7일까지. */
const CLOSE_LAST_DAYS = 3;
const CLOSE_FIRST_DAYS = 7;

/** 월말 정리 화면이 처음 여는 달 — 1~7일엔 지난달, 그 뒤엔 이번 달(백엔드 `month_close_service.default_month`와 같다). */
export function monthCloseDefaultMonth(today: string): string {
  const yearMonth = today.slice(0, 7);
  return parseDateIso(today).getDate() <= CLOSE_FIRST_DAYS ? shiftYearMonth(yearMonth, -1) : yearMonth;
}

export function isMonthCloseWindow(today: string): boolean {
  return parseDateIso(today).getDate() <= CLOSE_FIRST_DAYS || daysLeftInMonth(today) <= CLOSE_LAST_DAYS;
}
