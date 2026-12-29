import { describe, expect, it } from "vitest";
import { inWeek, weekBudgetOver, weekBudgetSentence, weekSpentSentence } from "@/utils/weekBudget";

const week = { budget: "210000", spent: "60000", left: "150000", daily_left: "30000" };

describe("weekBudgetSentence", () => {
  it("남은 돈과 하루 금액, 넘었으면 넘은 금액, 달 예산을 다 썼으면 그렇게 말한다", () => {
    expect(weekBudgetSentence(week)).toBe("이번 주 생활비 15만원 남음 · 하루 3만원");
    expect(weekBudgetSentence({ ...week, daily_left: null, left: "0" })).toBe("이번 주 생활비 0원 남음");
    expect(weekBudgetSentence({ ...week, left: "-40000", daily_left: null })).toBe("이번 주 생활비 4만원 넘음");
    expect(weekBudgetSentence({ budget: "0", spent: "0", left: "0", daily_left: null })).toBe("이번 달 생활비 예산을 다 썼어요");
  });
});

describe("weekSpentSentence·weekBudgetOver·inWeek", () => {
  it("이번 주 쓴 돈과 몫, 넘었는지, 날짜가 이번 주인지", () => {
    expect(weekSpentSentence(week)).toBe("이번 주 6만원 썼어요 / 이번 주 몫 21만원");
    expect(weekBudgetOver({ left: "-1" })).toBe(true);
    expect(weekBudgetOver({ left: "0" })).toBe(false);
    const span = { week_start: "2026-12-28", week_end: "2026-12-31" };
    expect([inWeek(span, "2026-12-27"), inWeek(span, "2026-12-28"), inWeek(span, "2026-12-31")]).toEqual([false, true, true]);
  });
});
