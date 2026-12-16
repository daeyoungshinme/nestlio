import type { BalanceCheckOut } from "@/types";
import { daysUntil } from "@/utils/maturity";

/** 실제 잔액과 맞춘 지 이만큼 지나면 다시 맞추라고 알린다. */
export const BALANCE_CHECK_DAYS = 30;

/** 마지막으로 맞춘 지 며칠 — 맞춘 적이 없으면 null. */
export function daysSinceCheck(checkedAt: string | null, today: string): number | null {
  return checkedAt ? -daysUntil(checkedAt.slice(0, 10), today) : null;
}

export function needsBalanceCheck(row: BalanceCheckOut, today: string): boolean {
  const days = daysSinceCheck(row.checked_at, today);
  return days === null || days >= BALANCE_CHECK_DAYS;
}

export function lastCheckLabel(checkedAt: string | null, today: string): string {
  const days = daysSinceCheck(checkedAt, today);
  if (days === null) return "아직 맞춘 적 없음";
  return days <= 0 ? "오늘 맞춤" : `${days}일 전에 맞춤`;
}

/** 적은 실제 잔액 − 앱 잔액. 비었거나 부호만 적었으면 null. */
export function balanceDiff(actual: string, balance: string): number | null {
  return /\d/.test(actual) ? Number(actual) - Number(balance) : null;
}
