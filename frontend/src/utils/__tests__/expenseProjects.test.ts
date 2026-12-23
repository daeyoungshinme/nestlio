import { describe, expect, it } from "vitest";
import { unbudgetedSpent } from "@/utils/expenseProjects";

describe("unbudgetedSpent", () => {
  it("예산을 정한 항목이 있을 때 예산 없는 항목의 사용액을 더한다", () => {
    expect(
      unbudgetedSpent([
        { budget_amount: "3000000", spent: "2000000" },
        { budget_amount: "0", spent: "1500000" },
        { budget_amount: "0", spent: "500000" },
      ]),
    ).toBe(2000000);
  });

  it("예산을 정한 항목이 없거나(막대 없음) 환불이 더 많으면 0", () => {
    expect(unbudgetedSpent([{ budget_amount: "0", spent: "1500000" }])).toBe(0);
    expect(
      unbudgetedSpent([
        { budget_amount: "3000000", spent: "2000000" },
        { budget_amount: "0", spent: "-30000" },
      ]),
    ).toBe(0);
  });
});
