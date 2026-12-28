import type { WishItemOut, WishPriority, WishVote } from "@/types";

export const WISH_PRIORITY_LABEL: Record<WishPriority, string> = {
  high: "먼저 사요",
  normal: "보통",
  low: "언젠가",
};

export const WISH_PRIORITIES: readonly WishPriority[] = ["high", "normal", "low"];

export const WISH_VOTE_LABEL: Record<WishVote, string> = {
  like: "좋아요",
  rethink: "다시 생각해요",
};

/** 열린 물건을 우선순위 묶음으로 — 서버가 이미 우선순위 → 올린 순으로 주므로 순서는 그대로, 빈 묶음은 뺀다. */
export function groupWishItemsByPriority(items: readonly WishItemOut[]): { priority: WishPriority; items: WishItemOut[] }[] {
  return WISH_PRIORITIES.map((priority) => ({ priority, items: items.filter((i) => i.priority === priority) })).filter(
    (group) => group.items.length > 0,
  );
}

/** 올린 사람이 아닌 사람(배우자)의 의견 — 올린 사람은 의견을 남기지 않는다(서버 400). */
export function otherVotes(item: WishItemOut): WishItemOut["votes"] {
  return item.votes.filter((v) => v.user_id !== item.created_by_id);
}

export function myVote(item: WishItemOut, meId: string | null | undefined): WishVote | null {
  if (!meId) return null;
  return item.votes.find((v) => v.user_id === meId)?.vote ?? null;
}
