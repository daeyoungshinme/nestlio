import { apiDelete, apiGet, apiPost, apiPut } from "@/api/client";
import type { TagAssignIn, TagAssignOut, TagListItemOut, TagOut, TagSummaryOut } from "@/types";

/** 태그 목록(이름순, 붙은 거래 수). 태그는 거래를 저장할 때 이름으로 만든다 — 만들기 API는 없다. */
export const fetchTags = () => apiGet<TagListItemOut[]>("/tags");

/** 기간(비우면 전체 기간) 안 태그별 지출·저축·수입·건수 — 거래가 없는 태그는 빠진다. */
export const fetchTagSummary = (params: { date_from?: string; date_to?: string }) =>
  apiGet<TagSummaryOut[]>("/tags/summary", { params });

/** 고른 거래들에 태그를 붙이거나(없으면 만든다) 뗀다. 연결된 환불은 원 거래를 따라간다. */
export const assignTag = (payload: TagAssignIn) => apiPost<TagAssignOut>("/tags/assign", payload);

/** 다른 태그와 같은 이름이면 409 — 합치기를 쓴다. */
export const renameTag = (id: number, name: string) => apiPut<TagOut>(`/tags/${id}`, { name });

/** `id` 태그를 `targetId` 태그로 합친다(원래 태그는 지워진다). */
export const mergeTag = (id: number, targetId: number) => apiPost<TagOut>(`/tags/${id}/merge`, { target_id: targetId });

/** 태그를 지운다 — 거래는 그대로 두고 연결만 사라진다. */
export const deleteTag = (id: number) => apiDelete(`/tags/${id}`);
