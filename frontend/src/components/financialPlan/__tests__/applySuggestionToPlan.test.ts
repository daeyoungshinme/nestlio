import { describe, expect, it } from "vitest";
import { applySuggestionToPlan } from "@/components/financialPlan/applySuggestionToPlan";

const plan = {
  year: 2026,
  start_month: "2026-03",
  end_month: "2026-06",
  monthly_targets: [
    { year_month: "2026-03", target_amount: "100000" },
    { year_month: "2026-04", target_amount: "100000" },
    { year_month: "2026-06", target_amount: "100000" },
  ],
};

describe("applySuggestionToPlan", () => {
  it("저장된 달은 그 달 값만 바꾼다", () => {
    const body = applySuggestionToPlan(plan, "2026-04", "250000");
    expect(body.start_month).toBe("2026-03");
    expect(body.end_month).toBe("2026-06");
    expect(body.monthly_targets).toEqual([
      { year_month: "2026-03", target_amount: "100000" },
      { year_month: "2026-04", target_amount: "250000" },
      { year_month: "2026-06", target_amount: "100000" },
    ]);
  });

  it("기간 안의 빈 달(monthly_saving_amount로 계획되던 달)도 값을 넣는다", () => {
    const body = applySuggestionToPlan(plan, "2026-05", "250000");
    expect(body.monthly_targets.find((t) => t.year_month === "2026-05")?.target_amount).toBe("250000");
    expect(body.monthly_targets).toHaveLength(4);
  });

  it("기간 밖 달이면 기간을 넓히고 새로 들어온 사이 달은 0으로 채운다", () => {
    const body = applySuggestionToPlan(plan, "2026-09", "250000");
    expect(body.start_month).toBe("2026-03");
    expect(body.end_month).toBe("2026-09");
    expect(body.monthly_targets.slice(-3)).toEqual([
      { year_month: "2026-07", target_amount: "0" },
      { year_month: "2026-08", target_amount: "0" },
      { year_month: "2026-09", target_amount: "250000" },
    ]);
    // 기존 기간 안의 빈 달(5월)은 건드리지 않는다 — 계속 monthly_saving_amount
    expect(body.monthly_targets.some((t) => t.year_month === "2026-05")).toBe(false);
  });

  it("기간 앞쪽 달이면 시작월을 당긴다", () => {
    const body = applySuggestionToPlan(plan, "2026-01", "50000");
    expect(body.start_month).toBe("2026-01");
    expect(body.monthly_targets.slice(0, 3)).toEqual([
      { year_month: "2026-01", target_amount: "50000" },
      { year_month: "2026-02", target_amount: "0" },
      { year_month: "2026-03", target_amount: "100000" },
    ]);
  });
});
