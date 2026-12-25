import { createContext, useContext } from "react";

const EMPTY: ReadonlySet<number> = new Set();

/** 해결 안 된 질문이 달린 거래 id — 가계부가 내려 주고 목록 행(`TransactionListItem`)이 "물어봄" 배지를 단다. 다른 화면의
 * 목록 행은 provider가 없어 빈 집합이다(행마다 쿼리하지 않게). */
export const TransactionQuestionsContext = createContext<ReadonlySet<number>>(EMPTY);

export function useHasOpenQuestion(txId: number): boolean {
  return useContext(TransactionQuestionsContext).has(txId);
}
