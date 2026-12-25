import { describe, expect, it } from "vitest";
import { openQuestionTxIds, questionTxLine } from "@/utils/transactionQuestions";
import type { TransactionQuestionOut } from "@/types";

const tx = { id: 7, transaction_date: "2026-07-03", type: "expense", amount: "52000", description: "마트", category_name: "식비" };

describe("questionTxLine", () => {
  it("날짜·메모(없으면 카테고리)·금액, 환불은 양수로 표시한다", () => {
    expect(questionTxLine(tx)).toBe("7/3 마트 52,000원");
    expect(questionTxLine({ ...tx, description: null })).toBe("7/3 식비 52,000원");
    expect(questionTxLine({ ...tx, amount: "-3000" })).toBe("7/3 마트 환불 3,000원");
  });
});

describe("openQuestionTxIds", () => {
  it("해결 안 된 질문의 거래만 모은다", () => {
    const base = { transaction: null } as unknown as TransactionQuestionOut;
    const ids = openQuestionTxIds([
      { ...base, transaction_id: 1, resolved_at: null },
      { ...base, transaction_id: 2, resolved_at: "2026-07-04T00:00:00" },
    ]);
    expect([...ids]).toEqual([1]);
    expect(openQuestionTxIds(undefined).size).toBe(0);
  });
});
