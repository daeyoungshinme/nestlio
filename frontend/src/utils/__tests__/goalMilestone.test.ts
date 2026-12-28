import { describe, expect, it, vi } from "vitest";
import { celebrateIfCrossed, crossedMilestone } from "@/utils/goalMilestone";
import type { FinancialGoalOut } from "@/types";

const { toast } = vi.hoisted(() => ({ toast: vi.fn() }));
vi.mock("@/utils/toast", () => ({ toast }));

describe("crossedMilestone", () => {
  it("returns the highest milestone newly crossed by a goal", () => {
    expect(crossedMilestone(20, 55, "goal")).toBe(50);
    expect(crossedMilestone(10, 100, "goal")).toBe(100);
  });

  it("returns null when nothing new was crossed (including staying on a milestone)", () => {
    expect(crossedMilestone(50, 60, "goal")).toBeNull();
    expect(crossedMilestone(60, 40, "goal")).toBeNull();
  });

  it("celebrates challenges only at 100%", () => {
    expect(crossedMilestone(10, 80, "challenge")).toBeNull();
    expect(crossedMilestone(90, 100, "challenge")).toBe(100);
  });
});

describe("celebrateIfCrossed", () => {
  const challenge = (metric: FinancialGoalOut["challenge_metric"]) =>
    ({ kind: "challenge", name: "외식 줄이기", progress_pct: "100", challenge_metric: metric }) as FinancialGoalOut;

  it("지출 상한 챌린지는 상한에 닿아도(쓴 비율 100%) 축하하지 않는다", () => {
    toast.mockClear();
    celebrateIfCrossed(50, challenge("category_cap"));
    expect(toast).not.toHaveBeenCalled();
    celebrateIfCrossed(50, challenge("amount"));
    expect(toast).toHaveBeenCalledOnce();
  });
});
