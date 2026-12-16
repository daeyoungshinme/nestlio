import { describe, expect, it } from "vitest";
import { categoryBudgetLeft } from "@/utils/categoryBudget";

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
