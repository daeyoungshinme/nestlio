import { formatKrw } from "@/utils/format";
import { personLabel } from "@/utils/ownerSpending";
import type { SettlementOut, SettlementTransferOut, UserOut } from "@/types";

/** 사람 이름 — 나는 "나", 가구를 떠난 사람은 "떠난 사람". */
export function nameOf(users: readonly UserOut[], id: string, meId?: string): string {
  const user = users.find((u) => u.id === id);
  return user ? personLabel(user, meId) : "떠난 사람";
}

/** "지영 → 나 15,000원" — 가계부 정산 줄·창과 홈 카드가 같은 표기를 쓴다. */
export function transferLabel(t: SettlementTransferOut, users: readonly UserOut[], meId?: string): string {
  return `${nameOf(users, t.from_user_id, meId)} → ${nameOf(users, t.to_user_id, meId)} ${formatKrw(t.amount)}`;
}

/** 아직 남은 정산 — 기록이 없으면 보낼 돈, 있으면 그 뒤 바뀐 차액(서버 `settlement_service.pending_message`와 같은 기준). */
export function pendingTransfer(data: SettlementOut): SettlementTransferOut | null {
  return data.settled ? data.remaining : data.transfer;
}
