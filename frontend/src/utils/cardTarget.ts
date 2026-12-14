import { diffAmounts } from "@/utils/amount";
import type { CardWithUsageOut } from "@/types";

/** 이번 달 실적까지 남은 금액 — 실적을 안 챙기는 카드는 null, 채웠으면 0. */
export function cardTargetRemaining(row: CardWithUsageOut): number | null {
  if (!row.card.monthly_target) return null;
  return Math.max(0, Number(diffAmounts(row.card.monthly_target, row.spent_this_month)));
}
