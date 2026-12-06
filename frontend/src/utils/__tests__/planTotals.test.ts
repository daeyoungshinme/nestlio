import { describe, expect, it } from "vitest";
import type { SavingsProductPlanListOut } from "@/types";
import { monthFlowRows, savingsInvestmentActual, savingsInvestmentPlanned } from "@/utils/planTotals";

const group = (planned: string, actual: string | null) => ({ planned, actual });

describe("savingsInvestmentActual", () => {
  it("sums both groups", () => {
    expect(savingsInvestmentActual({ savings: group("100", "30"), investment: group("50", "20") })).toBe(50);
  });

  it("is null when either group has no actual or the plan is missing", () => {
    expect(savingsInvestmentActual({ savings: group("100", null), investment: group("50", "20") })).toBeNull();
    expect(savingsInvestmentActual(undefined)).toBeNull();
  });
});

describe("savingsInvestmentPlanned", () => {
  it("sums planned and is 0 without a plan", () => {
    expect(savingsInvestmentPlanned({ savings: group("100", null), investment: group("50", null) })).toBe(150);
    expect(savingsInvestmentPlanned(undefined)).toBe(0);
  });
});

describe("monthFlowRows", () => {
  const section = (planned: string, actual: string | null, pct: number | null, status: "ok" | "warn" | null) => ({
    planned,
    actual,
    pct,
    status,
    suggested_amount: null,
  });
  const summary = {
    income: section("5000", "3000", 60, "ok"),
    fixed: section("1000", null, null, null),
    variable: section("500", "-100", -20, "ok"),
    irregular: section("0", "0", 0, "ok"),
    expense_total: "1500",
    available: "3500",
  };
  const savingsPlan = {
    savings: { planned: "300", actual: "100", status: "warn" },
    investment: { planned: "100", actual: "100", status: "ok" },
  } as unknown as SavingsProductPlanListOut;

  it("네 섹션과 저축·투자 줄을 같은 순서로 만든다", () => {
    const rows = monthFlowRows(summary, savingsPlan);
    expect(rows.map((r) => r.key)).toEqual(["income", "fixed", "variable", "irregular", "savings_investment"]);
    expect(rows[0]).toEqual({ key: "income", label: "수입", planned: 5000, actual: 3000, pct: 60, status: "ok" });
    expect(rows[1].actual).toBeNull();
    expect(rows[4]).toEqual({
      key: "savings_investment",
      label: "저축·투자",
      planned: 400,
      actual: 200,
      pct: 50,
      status: "warn",
    });
  });

  it("저축·투자 계획을 아직 못 받았으면 그 줄은 계획 0·상태 없음", () => {
    const last = monthFlowRows(summary, undefined)[4];
    expect(last).toMatchObject({ planned: 0, actual: null, pct: null, status: null });
  });
});
