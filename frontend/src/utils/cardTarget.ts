import { diffAmounts } from "@/utils/amount";
import { monthBounds, parseDateIso } from "@/utils/date";
import type { CardWithUsageOut } from "@/types";

/** 홈이 덜 채운 카드를 알리기 시작하는 때 — 말일까지 이만큼 남았을 때부터(오늘 포함). */
const NOTICE_DAYS = 10;

/** 오늘을 포함해 이번 달이 며칠 남았나(말일이면 1). */
export function daysLeftInMonth(today: string): number {
  const lastDay = parseDateIso(monthBounds(today.slice(0, 7)).date_to).getDate();
  return lastDay - parseDateIso(today).getDate() + 1;
}

export function isCardTargetSeason(today: string): boolean {
  return daysLeftInMonth(today) <= NOTICE_DAYS;
}

/** 이번 달 실적까지 남은 금액 — 실적을 안 챙기는 카드는 null, 채웠으면 0. */
export function cardTargetRemaining(row: CardWithUsageOut): number | null {
  if (!row.card.monthly_target) return null;
  return Math.max(0, Number(diffAmounts(row.card.monthly_target, row.spent_this_month)));
}
