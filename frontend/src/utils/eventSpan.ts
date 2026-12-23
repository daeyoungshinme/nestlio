import type { EventOut } from "@/types";
import { occurrenceDate, shiftDateIso } from "@/utils/date";

type Span = Pick<EventOut, "all_day" | "occurrence_start" | "occurrence_end">;

/** 여러 날 일정이 걸칠 수 있는 최대 날 수 — 끝을 아주 멀리 적어도 달력 한 달을 넘게 돌지 않게. */
const MAX_SPAN_DAYS = 62;

function timeOf(iso: string): string {
  return iso.split("T")[1]?.slice(0, 5) ?? "";
}

/** 그 회차가 끝나는 날("YYYY-MM-DD"). 끝을 안 정했으면 시작일. 시각 일정이 자정(00:00)에 끝나면 그 전날까지다
 * (22:00~00:00이 다음 날 칸에 뜨지 않게) — 종일 일정의 끝은 그 날을 포함한다. */
export function eventEndDate(event: Span): string {
  const start = occurrenceDate(event.occurrence_start);
  if (!event.occurrence_end) return start;
  let end = occurrenceDate(event.occurrence_end);
  if (!event.all_day && end > start && timeOf(event.occurrence_end) === "00:00") end = shiftDateIso(end, -1);
  return end < start ? start : end;
}

/** 그 회차가 걸친 날들 중 [from, to] 안의 날 — 달력 칸·날짜 상세·오늘 일정이 여러 날 일정을 날마다 보이게. */
export function eventDays(event: Span, from: string, to: string): string[] {
  const end = eventEndDate(event);
  const days: string[] = [];
  let day = occurrenceDate(event.occurrence_start);
  for (let i = 0; day <= end && i < MAX_SPAN_DAYS; i += 1, day = shiftDateIso(day, 1)) {
    if (day >= from && day <= to) days.push(day);
  }
  return days;
}

/** 그 회차가 `day`를 지나는지. */
export function eventCoversDay(event: Span, day: string): boolean {
  return occurrenceDate(event.occurrence_start) <= day && day <= eventEndDate(event);
}

function monthDay(dateIso: string): string {
  const [, m, d] = dateIso.split("-").map(Number);
  return `${m}월 ${d}일`;
}

/** 일정 줄의 때 — "종일" · "14:00" · "14:00~16:00" · "종일 · 8월 2일까지" · "18:00 ~ 7월 5일 12:00".
 * `day`를 주면 여러 날 일정의 둘째 날부터 "2일째"를 앞에 붙인다. */
export function eventTimeLabel(event: Span, day?: string): string {
  const start = occurrenceDate(event.occurrence_start);
  const end = eventEndDate(event);
  const startTime = timeOf(event.occurrence_start);
  let label: string;
  if (end > start) {
    label = event.all_day
      ? `종일 · ${monthDay(end)}까지`
      : `${startTime} ~ ${monthDay(end)} ${event.occurrence_end ? timeOf(event.occurrence_end) : ""}`.trim();
  } else if (event.all_day) {
    label = "종일";
  } else {
    const endTime = event.occurrence_end ? timeOf(event.occurrence_end) : "";
    label = endTime && endTime !== startTime ? `${startTime}~${endTime}` : startTime;
  }
  if (day && day > start && end > start) {
    const nth = eventDays(event, start, day).length;
    return `${nth}일째 · ${label}`;
  }
  return label;
}
