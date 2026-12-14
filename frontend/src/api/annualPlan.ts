import { apiDelete, apiGet, apiPost, apiPut } from "@/api/client";
import type {
  AnnualPlanIrregularMonthIn,
  AnnualPlanItemUpsertIn,
  AnnualPlanListOut,
  AnnualPlanSeedIn,
  AnnualPlanSeedPreviewOut,
  AnnualPlanSeedSource,
} from "@/types";

export const fetchAnnualPlan = (year: number) => apiGet<AnnualPlanListOut>("/annual-plan", { params: { year } });

export const upsertAnnualPlanItem = (payload: AnnualPlanItemUpsertIn) =>
  apiPut<AnnualPlanListOut>("/annual-plan/items", payload);

/** 다가오는 큰 지출을 그 달 비정기 계획에 넣는다(그해 계획이 비었거나 이미 들어 있으면 409). */
export const addAnnualPlanIrregularMonth = (payload: AnnualPlanIrregularMonthIn) =>
  apiPost<AnnualPlanListOut>("/annual-plan/irregular-month", payload);

export const deleteAnnualPlanItem = (id: number) => apiDelete(`/annual-plan/items/${id}`);

/** 새해 계획 마법사 미리보기 — 그 출처로 만들 항목(저장하지 않음). */
export const fetchAnnualPlanSeedPreview = (year: number, source: AnnualPlanSeedSource) =>
  apiGet<AnnualPlanSeedPreviewOut>("/annual-plan/seed-preview", { params: { year, source } });

/** 빈 해의 연간계획을 작년 계획/반복 거래/최근 3개월·12개월 평균으로 한 번에 채운다(이미 항목이 있으면 409).
 * `keys`를 주면 미리보기에서 고른 항목만. */
export const seedAnnualPlan = (payload: AnnualPlanSeedIn) => apiPost<AnnualPlanListOut>("/annual-plan/seed", payload);
