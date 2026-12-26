import { apiDelete, apiGet, apiPost, apiPut } from "@/api/client";
import type {
  GiftBulkIn,
  GiftBulkOut,
  GiftCreateIn,
  GiftDirection,
  GiftHistoryOut,
  GiftOut,
  GiftPendingEventOut,
  GiftPersonOut,
  GiftUpdateIn,
} from "@/types";

export const fetchGifts = (filters: { direction?: GiftDirection; q?: string; year?: number } = {}) =>
  apiGet<GiftOut[]>("/gifts", { params: filters });

export const fetchGiftPeople = (q?: string) => apiGet<GiftPersonOut[]>("/gifts/people", { params: q ? { q } : {} });

export const fetchGiftHistory = (name: string) => apiGet<GiftHistoryOut>("/gifts/history", { params: { name } });

export const fetchGiftPendingEvents = () => apiGet<GiftPendingEventOut[]>("/gifts/pending-events");

/** 홈 "장부에 적기"의 "괜찮아요" — 이 경조사 일정을 다시 권하지 않는다(부부 함께). */
export const dismissGiftPendingEvent = (eventId: number) => apiPost(`/gifts/pending-events/${eventId}/dismiss`);

export const undismissGiftPendingEvent = (eventId: number) => apiDelete(`/gifts/pending-events/${eventId}/dismiss`);

export const createGift = (payload: GiftCreateIn) => apiPost<GiftOut>("/gifts", payload);

export const updateGift = (id: number, payload: GiftUpdateIn) => apiPut<GiftOut>(`/gifts/${id}`, payload);

export const deleteGift = (id: number) => apiDelete(`/gifts/${id}`);

export const createReceivedGiftsBulk = (payload: GiftBulkIn) => apiPost<GiftBulkOut>("/gifts/bulk", payload);
