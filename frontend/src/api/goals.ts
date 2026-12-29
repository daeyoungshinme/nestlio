import { apiDelete, apiGet, apiPatch, apiPost, apiPut } from "@/api/client";
import type {
  CapSuggestionOut,
  FinancialGoalCreateIn,
  FinancialGoalOut,
  FinancialGoalUpdateIn,
  GoalArchiveIn,
  GoalCheerIn,
  GoalCheerOut,
  GrowlioGoalInsightOut,
  GrowlioGoalSettingsOut,
  GrowlioGoalSnapshotOut,
} from "@/types";

export const fetchGoals = () => apiGet<FinancialGoalOut[]>("/financial-goals");

/** 지출 상한 챌린지 폼의 상한 제안 — 서버는 `category_ids=1&category_ids=2` 반복 쿼리로 받는다(axios 기본 `[]` 표기 대신). */
export const fetchCapSuggestion = (categoryIds: string[], startDate: string, endDate: string) =>
  apiGet<CapSuggestionOut>("/financial-goals/cap-suggestion", {
    params: { category_ids: categoryIds.map(Number), start_date: startDate, end_date: endDate },
    paramsSerializer: { indexes: null },
  });

export const fetchGrowlioGoalSettings = () => apiGet<GrowlioGoalSettingsOut>("/financial-goals/growlio-goal");

/** 본인의 growlio 투자목표를 지금 다시 저장한다(부부 통합 목표). growlio 미설정 501, 접속 실패 502. */
export const refreshGrowlioGoalSnapshot = () =>
  apiPost<GrowlioGoalSnapshotOut>("/financial-goals/growlio-snapshot/refresh", {});

export const createGoal = (payload: FinancialGoalCreateIn) =>
  apiPost<FinancialGoalOut>("/financial-goals", payload);

export const updateGoal = (id: number, payload: FinancialGoalUpdateIn) =>
  apiPut<FinancialGoalOut>(`/financial-goals/${id}`, payload);

export const deleteGoal = (id: number) => apiDelete(`/financial-goals/${id}`);

/** 목표 보관 — release_funding(기본 true)이면 연결한 상품을 풀어 다음 목표에 쓸 수 있게 한다. 순자산·통합 목표는 409. */
export const archiveGoal = (id: number, payload: GoalArchiveIn = {}) =>
  apiPost<FinancialGoalOut>(`/financial-goals/${id}/archive`, payload);

export const unarchiveGoal = (id: number) => apiPost<FinancialGoalOut>(`/financial-goals/${id}/unarchive`, {});

export const updateGoalMonthlyTarget = (goalId: number, yearMonth: string, achievedAmount: string) =>
  apiPatch<FinancialGoalOut>(`/financial-goals/${goalId}/monthly-targets/${yearMonth}`, {
    achieved_amount: achievedAmount,
  });

/** 배우자에게 목표 응원을 보낸다 — 알림함에 남는다(notification_inbox_service.send_goal_cheer). */
export const cheerGoal = (goalId: number, payload: GoalCheerIn) =>
  apiPost<GoalCheerOut>(`/financial-goals/${goalId}/cheer`, payload);

/** 목표 상세의 "투자 수익을 반영하면?" — growlio 실적 수익률 + 이 목표의 필요 수익률·프리셋별 필요 적립액.
 * growlio 미설정이면 501, 접속 실패면 502 — 호출부는 에러 시 카드를 숨긴다. */
export const fetchGoalGrowlioInsight = (goalId: number) =>
  apiGet<GrowlioGoalInsightOut>(`/financial-goals/${goalId}/growlio-insight`);
