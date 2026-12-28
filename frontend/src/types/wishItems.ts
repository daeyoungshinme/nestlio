/** 함께 사기 목록(`app/schemas/wish_item.py`). */
import type { PaymentMethod } from "@/types/transactions";

export type WishPriority = "high" | "normal" | "low";
export type WishStatus = "open" | "bought" | "dropped";
export type WishVote = "like" | "rethink";

export interface WishItemIn {
  name: string;
  price: string;
  priority: WishPriority;
  url?: string | null;
  memo?: string | null;
}

export interface WishVoteIn {
  vote: WishVote;
}

export interface WishVoteOut {
  user_id: string;
  vote: WishVote;
  updated_at: string;
}

/** "샀어요" — 가계부에도 적으면(기본) 지출 거래를 만들어 잇는다(카테고리 필수). 적지 않으면 산 날만 남긴다. */
export interface WishBuyIn {
  record_transaction: boolean;
  amount: string;
  bought_at: string;
  category_id?: number | null;
  account_id?: number | null;
  card_id?: number | null;
  payment_method?: PaymentMethod | null;
  owner_user_id?: string | null;
}

export interface WishItemOut {
  id: number;
  name: string;
  price: string;
  priority: WishPriority;
  url: string | null;
  memo: string | null;
  status: WishStatus;
  bought_at: string | null;
  transaction_id: number | null;
  goal_id: number | null;
  created_by_id: string;
  created_at: string;
  votes: WishVoteOut[];
}

/** 열린 것(우선순위 → 올린 순), 산 것·접은 것(최근 순)과 열린 것을 모두 살 때 드는 돈. */
export interface WishListOut {
  open: WishItemOut[];
  bought: WishItemOut[];
  dropped: WishItemOut[];
  open_total: string;
}
