import { describe, expect, it } from "vitest";
import { allowanceLeft, capChallengeLeft, categoryBudgetLeft, countsAsAllowance } from "@/utils/categoryBudget";
import type { FinancialGoalOut } from "@/types";

const row = (budget: string, actual: string) => ({ name: "식비", budget, actual });

describe("categoryBudgetLeft", () => {
  it("금액을 적기 전에는 지금 남은 예산을 말한다", () => {
    expect(categoryBudgetLeft(row("500000.00", "80000.00"), "2026-12", "")).toEqual({
      text: "12월 식비 예산이 420,000원 남았어요",
      over: false,
    });
    expect(categoryBudgetLeft(row("500000", "530000"), "2026-12", "")).toEqual({
      text: "12월 식비 예산을 이미 30,000원 넘겼어요",
      over: true,
    });
  });

  it("금액을 적으면 저장한 뒤를 말하고, 딱 맞으면 넘긴 게 아니다", () => {
    expect(categoryBudgetLeft(row("500000", "480000"), "2026-12", "20000")).toEqual({
      text: "적으면 12월 식비 예산이 0원 남아요",
      over: false,
    });
    expect(categoryBudgetLeft(row("500000", "480000"), "2026-12", "35000")).toEqual({
      text: "적으면 12월 식비 예산을 15,000원 넘겨요",
      over: true,
    });
  });

  it("환불이 더 많은 달이면 남은 예산이 그만큼 늘고, 예산이 없으면 말하지 않는다", () => {
    expect(categoryBudgetLeft(row("500000", "-10000"), "2026-12", "")?.text).toBe("12월 식비 예산이 510,000원 남았어요");
    expect(categoryBudgetLeft(row("0", "80000"), "2026-12", "")).toBeNull();
    expect(categoryBudgetLeft(undefined, "2026-12", "")).toBeNull();
  });
});

describe("allowanceLeft", () => {
  const status = { user_id: "me", display_name: "대영", allowance: "300000", spent: "250000" };

  it("나는 '내', 배우자는 이름으로 말하고, 안 정했으면 말하지 않는다", () => {
    expect(allowanceLeft(status, "me", "2026-12", "")?.text).toBe("12월 내 용돈이 50,000원 남았어요");
    expect(allowanceLeft(status, "spouse", "2026-12", "70000")).toEqual({
      text: "적으면 12월 대영 용돈을 20,000원 넘겨요",
      over: true,
    });
    expect(allowanceLeft(undefined, "me", "2026-12", "")).toBeNull();
  });

  it("고정비·저축은 용돈에서 빠지지 않는다", () => {
    expect(countsAsAllowance({ type: "variable", is_savings: false })).toBe(true);
    expect(countsAsAllowance({ type: "irregular", is_savings: false })).toBe(true);
    expect(countsAsAllowance({ type: "fixed", is_savings: false })).toBe(false);
    expect(countsAsAllowance({ type: "variable", is_savings: true })).toBe(false);
    expect(countsAsAllowance(undefined)).toBe(false);
  });
});

describe("capChallengeLeft", () => {
  const cap = (overrides: Partial<FinancialGoalOut> = {}) =>
    ({
      kind: "challenge",
      challenge_metric: "category_cap",
      effective_status: "active",
      archived_at: null,
      category_ids: [11, 12],
      start_date: "2026-12-01",
      target_date: "2026-12-31",
      name: "외식 줄이기",
      required_amount: "300000",
      current_amount: "240000",
      ...overrides,
    }) as FinancialGoalOut;

  it("고른 카테고리가 든 진행 중 챌린지의 남은 여유를 말한다", () => {
    expect(capChallengeLeft([cap()], "11", "2026-12-28", "")).toEqual([
      { text: "챌린지 '외식 줄이기' 상한이 60,000원 남았어요", over: false },
    ]);
    expect(capChallengeLeft([cap()], "12", "2026-12-28", "70000")).toEqual([
      { text: "적으면 챌린지 '외식 줄이기' 상한을 10,000원 넘겨요", over: true },
    ]);
  });

  it("다른 카테고리·기간 밖·끝난 챌린지·보관·다른 종류는 뺀다", () => {
    expect(capChallengeLeft([cap()], "13", "2026-12-28", "")).toEqual([]);
    expect(capChallengeLeft([cap()], "11", "2027-01-01", "")).toEqual([]);
    expect(capChallengeLeft([cap()], "11", "2026-11-30", "")).toEqual([]);
    expect(capChallengeLeft([cap({ effective_status: "exceeded" })], "11", "2026-12-28", "")).toEqual([]);
    expect(capChallengeLeft([cap({ archived_at: "2026-12-20T09:00:00" })], "11", "2026-12-28", "")).toEqual([]);
    expect(capChallengeLeft([cap({ challenge_metric: "amount" })], "11", "2026-12-28", "")).toEqual([]);
  });
});
