import type { HolidayRule, RecurringOut } from "@/types";

/** 주말·공휴일에 옮겨 적으면 좋을 반복 내역과 권할 규칙. 은행을 거치는 돈만 — 통장으로 들어오는 수입(월급)은 전 평일,
 * 통장에서 나가는 이체(자동이체)는 다음 평일. 카드 결제는 주말에도 그날 승인되고, 현금·매주 내는 것은 은행 휴일과
 * 상관없어 권하지 않는다. 이미 규칙을 정했거나(그대로를 고른 것과 구분할 수 없는 옛 응답 포함) 끝난 것도 뺀다. */
export function suggestedHolidayRule(item: RecurringOut): HolidayRule | null {
  if (!item.is_active || item.holiday_rule !== "none" || item.frequency === "weekly") return null;
  if (item.end_date && item.next_due_date > item.end_date) return null;
  if (item.account_id == null || item.payment_method === "cash") return null;
  if (item.type === "income") return "prev";
  const byCard = item.card_id != null || item.payment_method === "credit_card" || item.payment_method === "debit_card";
  return byCard ? null : "next";
}

export interface HolidayRuleSuggestion {
  item: RecurringOut;
  rule: HolidayRule;
}

export function holidayRuleSuggestions(items: readonly RecurringOut[], dismissed: ReadonlySet<number>) {
  return items.flatMap((item): HolidayRuleSuggestion[] => {
    const rule = dismissed.has(item.id) ? null : suggestedHolidayRule(item);
    return rule ? [{ item, rule }] : [];
  });
}

// "괜찮아요"로 넘긴 반복 내역 — 이 기기에서 다시 권하지 않는다(새로 등록한 것은 다시 권한다)
const DISMISSED_KEY = "nestlio:holidayRuleNudgeDismissed";

export function loadDismissedHolidayRule(): Set<number> {
  try {
    const parsed: unknown = JSON.parse(window.localStorage.getItem(DISMISSED_KEY) ?? "[]");
    return new Set(Array.isArray(parsed) ? parsed.filter((id): id is number => typeof id === "number") : []);
  } catch {
    return new Set(); // 손상된 값·localStorage 접근 불가(프라이빗 모드 등)
  }
}

export function saveDismissedHolidayRule(ids: ReadonlySet<number>): void {
  try {
    window.localStorage.setItem(DISMISSED_KEY, JSON.stringify([...ids]));
  } catch {
    // 저장하지 못하면 다음에 다시 권할 뿐이다
  }
}
