import { apiGet, apiPost } from "@/api/client";
import type { TransactionQuestionOut } from "@/types";

/** 물어본 내역 목록 — 기본은 해결 안 된 것만(서버가 최근 100개까지). */
export const fetchTransactionQuestions = (openOnly = true) =>
  apiGet<TransactionQuestionOut[]>("/transactions/questions", { params: { open: openOnly } });

export const fetchTransactionQuestion = (questionId: number) =>
  apiGet<TransactionQuestionOut>(`/transactions/questions/${questionId}`);

/** 거래의 열린 질문, 없으면 가장 최근 질문, 하나도 없으면 null. */
export const fetchQuestionForTransaction = (txId: number) =>
  apiGet<TransactionQuestionOut | null>(`/transactions/${txId}/question`);

export const askTransactionQuestion = (txId: number, body: string) =>
  apiPost<TransactionQuestionOut>(`/transactions/${txId}/question`, { body });

export const answerTransactionQuestion = (questionId: number, answer: string) =>
  apiPost<TransactionQuestionOut>(`/transactions/questions/${questionId}/answer`, { answer });

export const resolveTransactionQuestion = (questionId: number) =>
  apiPost<TransactionQuestionOut>(`/transactions/questions/${questionId}/resolve`);
