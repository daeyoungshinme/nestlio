import type { RecurringOut, TransactionOut } from "@/types";
import { shiftDateIso } from "@/utils/date";
import { isRefund } from "@/utils/refund";

/** 이만큼 지난 내역을 고칠 때는 묻지 않는다 — 지난 기록을 바로잡는 것이지 앞으로의 금액이 바뀐 것이 아니다. */
export const RECENT_DAYS = 45;

/** 반복 내역이 적은 거래의 금액을 고쳤을 때 그 반복 내역의 금액도 바꾸자고 물을지 — 물을 반복 내역, 아니면 null.
 * 금액이 매번 다른 반복 내역(관리비)은 회차마다 실제 금액을 적는 것이 정상이라 묻지 않는다. */
export function recurringAmountOffer(
  before: TransactionOut,
  saved: TransactionOut,
  recurring: RecurringOut[],
  today: string,
): RecurringOut | null {
  if (before.recurring_expense_id == null || isRefund(saved) || Number(before.amount) === Number(saved.amount)) {
    return null;
  }
  if (saved.transaction_date < shiftDateIso(today, -RECENT_DAYS)) return null;
  const item = recurring.find((r) => r.id === before.recurring_expense_id);
  if (!item || !item.is_active || item.amount_varies || item.type !== saved.type) return null;
  return Number(item.amount) === Number(saved.amount) ? null : item;
}
