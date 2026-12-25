import { apiDelete, apiGet, apiPost, apiPut } from "@/api/client";
import type { GiftCreateIn, GiftDirection, GiftHistoryOut, GiftOut, GiftPersonOut, GiftUpdateIn } from "@/types";

export const fetchGifts = (filters: { direction?: GiftDirection; q?: string; year?: number } = {}) =>
  apiGet<GiftOut[]>("/gifts", { params: filters });

export const fetchGiftPeople = (q?: string) => apiGet<GiftPersonOut[]>("/gifts/people", { params: q ? { q } : {} });

export const fetchGiftHistory = (name: string) => apiGet<GiftHistoryOut>("/gifts/history", { params: { name } });

export const createGift = (payload: GiftCreateIn) => apiPost<GiftOut>("/gifts", payload);

export const updateGift = (id: number, payload: GiftUpdateIn) => apiPut<GiftOut>(`/gifts/${id}`, payload);

export const deleteGift = (id: number) => apiDelete(`/gifts/${id}`);
