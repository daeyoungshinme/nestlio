import type { AccountWithBalanceOut, CardWithUsageOut, RecurringOut } from "@/types";

/** 어느 통장에서 드나드는지 정해지지 않은 반복 내역인지 — 이러면 자동 기록이 통장 잔액을 움직이지 않고 잔액 부족 예고에서도
 * 빠진다. 비활성이 된 계좌·카드는 자동 기록 때 서버가 빼므로(`_payment_for_generation`) 없는 것으로 본다. 현금으로 내는 것,
 * 중지됐거나 기간이 끝난 것은 묻지 않는다. `accounts`·`cards`는 활성 목록. */
export function needsAccount(
  item: RecurringOut,
  accounts: readonly AccountWithBalanceOut[],
  cards: readonly CardWithUsageOut[],
): boolean {
  if (!item.is_active || item.payment_method === "cash") return false;
  if (item.end_date && item.next_due_date > item.end_date) return false;
  const hasCard = cards.some(({ card }) => card.id === item.card_id);
  const hasAccount = accounts.some(({ account }) => account.id === item.account_id);
  return !hasCard && !hasAccount;
}
