import type { WeekBudgetOut } from "@/types";
import { formatKrwCompact } from "@/utils/format";

type Week = Pick<WeekBudgetOut, "budget" | "spent" | "left" | "daily_left">;

/** 이번 주 몫을 넘었는지. */
export function weekBudgetOver(week: Pick<WeekBudgetOut, "left">): boolean {
  return Number(week.left) < 0;
}

/** 홈 "이번 달 흐름"의 한 줄 — "이번 주 생활비 12만원 남음 · 하루 3만원", 넘었으면 "이번 주 생활비 4만원 넘음",
 * 달 예산을 이미 다 써 이번 주 몫이 없으면 그렇게. */
export function weekBudgetSentence(week: Week): string {
  const left = Number(week.left);
  if (left < 0) return `이번 주 생활비 ${formatKrwCompact(-left)} 넘음`;
  if (Number(week.budget) <= 0 && Number(week.spent) <= 0) return "이번 달 생활비 예산을 다 썼어요";
  const head = `이번 주 생활비 ${formatKrwCompact(left)} 남음`;
  return week.daily_left !== null ? `${head} · 하루 ${formatKrwCompact(Number(week.daily_left))}` : head;
}

/** 가계부 위 한 줄 — "이번 주 12만원 썼어요 / 이번 주 몫 21만원". */
export function weekSpentSentence(week: Week): string {
  return `이번 주 ${formatKrwCompact(Number(week.spent))} 썼어요 / 이번 주 몫 ${formatKrwCompact(Number(week.budget))}`;
}

/** 거래 날짜가 이번 주(이번 달 안으로 자른 월~일) 안인지 — 오늘 뒤 날짜도 이번 주면 들어간다. */
export function inWeek(week: Pick<WeekBudgetOut, "week_start" | "week_end">, dateIso: string): boolean {
  return dateIso >= week.week_start && dateIso <= week.week_end;
}
