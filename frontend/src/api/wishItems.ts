import { apiDelete, apiGet, apiPost, apiPut } from "@/api/client";
import type { WishBuyIn, WishItemIn, WishItemOut, WishListOut, WishVote } from "@/types";

export const fetchWishItems = () => apiGet<WishListOut>("/wish-items");

export const createWishItem = (payload: WishItemIn) => apiPost<WishItemOut>("/wish-items", payload);

export const updateWishItem = (id: number, payload: WishItemIn) => apiPut<WishItemOut>(`/wish-items/${id}`, payload);

export const deleteWishItem = (id: number) => apiDelete(`/wish-items/${id}`);

/** 같은 의견을 다시 보내면 서버가 지운다. */
export const voteWishItem = (id: number, vote: WishVote) => apiPost<WishItemOut>(`/wish-items/${id}/vote`, { vote });

export const buyWishItem = (id: number, payload: WishBuyIn) => apiPost<WishItemOut>(`/wish-items/${id}/buy`, payload);

export const dropWishItem = (id: number) => apiPost<WishItemOut>(`/wish-items/${id}/drop`);

export const reopenWishItem = (id: number) => apiPost<WishItemOut>(`/wish-items/${id}/reopen`);

/** 응답의 `goal_id`가 만든 목표. */
export const makeWishItemGoal = (id: number) => apiPost<WishItemOut>(`/wish-items/${id}/goal`);
