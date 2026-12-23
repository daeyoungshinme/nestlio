import type { HolidayRule, RecurringOut } from "@/types";

const WEEKDAYS = ["일", "월", "화", "수", "목", "금", "토"];

/** 반복 내역의 일정 한 마디 — "매월 25일", "매월 5, 25일", "매주 금요일", "매년 10월 31일". 요일·달은 다음 예정일에서 읽고
 * (매주는 7일씩, 매년은 같은 달로 넘어간다), 날은 지정일(`day_of_month` — 짧은 달에 당겨진 날이 아니라 원래 날)을 쓴다. */
export function recurringScheduleLabel(
  item: Pick<RecurringOut, "frequency" | "day_of_month" | "days_of_month" | "next_due_date">,
): string {
  const [year, month, day] = item.next_due_date.split("-").map(Number);
  if (item.frequency === "weekly") {
    return `매주 ${WEEKDAYS[new Date(year, month - 1, day).getDay()]}요일`;
  }
  const anchorDay = item.day_of_month ?? day;
  if (item.frequency === "yearly") return `매년 ${month}월 ${anchorDay}일`;
  if (item.days_of_month && item.days_of_month.length > 0) return `매월 ${item.days_of_month.join(", ")}일`;
  return `매월 ${anchorDay}일`;
}

/** 회차가 주말·공휴일일 때 — 폼 선택지와 관리 시트 표기 */
export const HOLIDAY_RULE_LABEL: Record<HolidayRule, string> = {
  none: "그 날 그대로",
  next: "다음 평일에",
  prev: "전 평일에",
};

/** 다음 회차가 실제로 적히는 날 — 주말·공휴일이면 옮긴 날(서버 `next_post_date`, 옛 응답이면 예정일). 건너뛰기·미리 적기에
 * 보내는 회차는 여전히 `next_due_date`다. */
export function nextPostDate(item: Pick<RecurringOut, "next_due_date" | "next_post_date">): string {
  return item.next_post_date ?? item.next_due_date;
}
