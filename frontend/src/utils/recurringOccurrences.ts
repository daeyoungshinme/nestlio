import type { RecurringFrequency } from "@/types";

type Ymd = [number, number, number];

const toYmd = (iso: string): Ymd => iso.split("-").map(Number) as Ymd;
const toIso = ([y, m, d]: Ymd) => `${y}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
const daysIn = (y: number, m: number) => new Date(y, m, 0).getDate();

/** 그 달의 `day`(짧은 달이면 말일)로 `months`달 옮긴다 — 서버 `add_months_with_day`와 같다. */
function addMonths([y, m]: Ymd, months: number, day: number): Ymd {
  const total = m - 1 + months;
  const year = y + Math.floor(total / 12);
  const month = (total % 12) + 1;
  return [year, month, Math.min(day, daysIn(year, month))];
}

/** 서버 `first_monthly_date_on_or_after` — 그날 포함 그 뒤 첫 지정일 */
function firstOnOrAfter([y, m, d]: Ymd, days: number[]): Ymd {
  const length = daysIn(y, m);
  const candidate = [...new Set(days.map((x) => Math.min(x, length)))].sort((a, b) => a - b).find((x) => x >= d);
  return candidate !== undefined ? [y, m, candidate] : addMonths([y, m, 1], 1, Math.min(...days));
}

/** 서버 `advance_recurring_date` — 다음 회차 */
function advance(current: Ymd, frequency: RecurringFrequency, dayOfMonth: number, days: number[]): Ymd {
  if (frequency === "weekly") {
    const next = new Date(current[0], current[1] - 1, current[2] + 7);
    return [next.getFullYear(), next.getMonth() + 1, next.getDate()];
  }
  if (frequency === "yearly") return addMonths(current, 12, dayOfMonth);
  if (days.length === 0) return addMonths(current, 1, dayOfMonth);
  return firstOnOrAfter([current[0], current[1], current[2] + 1], days);
}

// 오래된 시작일이라도 화면이 멈추지 않게 — 넘으면 "많이"로 센다
const MAX_COUNT = 3000;

export interface PastOccurrences {
  /** 오늘 전의 회차 수 — 지난 회차도 적으면 이만큼 한꺼번에 적힌다 */
  count: number;
  /** 지난 회차를 적지 않으면 처음 적힐 날(오늘 포함 그 뒤 첫 회차) */
  firstFromToday: string;
}

/** 새 반복 내역의 시작일이 지났을 때 지난 회차 수와, 오늘부터 적으면 처음 적힐 날. 시작일이 안 지났으면 null.
 * 서버(`recurring_service.create_recurring`의 `first_due_from`)와 같은 일정 규칙이다. */
export function pastOccurrences(
  frequency: RecurringFrequency,
  startDate: string,
  daysOfMonth: number[],
  today: string,
): PastOccurrences | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(startDate) || startDate >= today) return null;
  const days = frequency === "monthly" ? daysOfMonth : [];
  const start = toYmd(startDate);
  const dayOfMonth = days.length > 0 ? Math.min(...days) : start[2];
  let due = days.length > 0 ? firstOnOrAfter(start, days) : start;
  let count = 0;
  while (toIso(due) < today && count < MAX_COUNT) {
    count += 1;
    due = advance(due, frequency, dayOfMonth, days);
  }
  return count === 0 ? null : { count, firstFromToday: toIso(due) };
}
