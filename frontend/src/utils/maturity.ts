import { parseDateIso } from "@/utils/date";

/** 홈과 자산 화면이 만기를 강조하기 시작하는 시점 — 백엔드 `settings.savings_maturity_alert_days`와 같은 값. */
export const MATURITY_NOTICE_DAYS = 30;

const DAY_MS = 24 * 60 * 60 * 1000;

/** `today`부터 만기일까지 남은 날(지났으면 음수). */
export function daysUntil(dateIso: string, today: string): number {
  return Math.round((parseDateIso(dateIso).getTime() - parseDateIso(today).getTime()) / DAY_MS);
}

export function isMaturityNear(daysLeft: number): boolean {
  return daysLeft <= MATURITY_NOTICE_DAYS;
}

export function maturityLabel(daysLeft: number): string {
  if (daysLeft > 0) return `만기 ${daysLeft}일 남음`;
  return daysLeft === 0 ? "오늘 만기" : `만기 ${-daysLeft}일 지남`;
}
