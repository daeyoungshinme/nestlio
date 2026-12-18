import type { RecurringOut } from "@/types";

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
