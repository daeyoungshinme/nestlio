import { apiDelete, apiGet, apiPost, apiPut } from "@/api/client";
import type { SettlementOut, SettlementSettleIn, SettlementShareIn } from "@/types";

/** 그 달 부부 정산 — 누가 누구에게 얼마를 보내면 되는지와 근거 거래. */
export const fetchSettlement = (yearMonth: string) =>
  apiGet<SettlementOut>("/settlement", { params: { year_month: yearMonth } });

/** "정산했어요" — 화면이 본 금액이 지금 계산과 다르면 409(그 사이 거래가 바뀌었다). */
export const settleMonth = (payload: SettlementSettleIn) => apiPost<SettlementOut>("/settlement/settle", payload);

/** 공통 지출 부담 비율을 그 달부터 바꾼다(다음에 정한 달 전까지) — 그 달 정산을 돌려준다. */
export const setSettlementShare = (payload: SettlementShareIn) => apiPut<SettlementOut>("/settlement/share", payload);

/** 정산 기록 지우기(잘못 누른 경우). */
export const unsettleMonth = (yearMonth: string) =>
  apiDelete<SettlementOut>("/settlement/settle", { params: { year_month: yearMonth } });
