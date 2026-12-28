import { describe, expect, it } from "vitest";
import { pinHouseholdGoalsFirst, sortGoals } from "@/utils/goalSort";
import type { FinancialGoalOut } from "@/types";
import { currentDateIso, shiftDateIso } from "@/utils/date";

function makeGoal(overrides: Partial<FinancialGoalOut>): FinancialGoalOut {
  return {
    id: 1,
    kind: "goal",
    priority: 1,
    name: "테스트 목표",
    description: null,
    target_age: null,
    target_date: null,
    required_amount: "1000000",
    monthly_saving_amount: "100000",
    planned_monthly_amount: "100000",
    expected_annual_return_pct: null,
    eta_with_return_year_month: null,
    current_amount: "0",
    progress_pct: "0",
    sort_order: 0,
    funding_sources: [],
    months_remaining: 10,
    suggested_monthly_amount: "100000",
    eta_year_month: null,
    ahead_behind_months: null,
    start_date: null,
    status: "active",
    effective_status: null,
    created_by_id: null,
    completed_at: null,
    achieved_on: null,
    archived_at: null,
    monthly_targets: [],
    combined_members: [],
    overlap_amount: null,
    exclude_real_estate: false,
    challenge_metric: "amount",
    target_days: null,
    current_days: null,
    category_ids: [],
    remaining_amount: null,
    ...overrides,
  };
}

// 로컬 날짜로 만든다 — toISOString()은 UTC라 KST 자정~09시엔 하루 전 날짜가 됐다(여유 있는 비교라 우연히 통과).
function isoDaysFromNow(days: number): string {
  return shiftDateIso(currentDateIso(), days);
}

describe("sortGoals", () => {
  it("sorts by priority ascending for 우선순위순", () => {
    const goals = [makeGoal({ id: 1, priority: 3 }), makeGoal({ id: 2, priority: 1 }), makeGoal({ id: 3, priority: 2 })];
    expect(sortGoals(goals, "우선순위순").map((g) => g.id)).toEqual([2, 3, 1]);
  });

  it("sorts by progress_pct ascending for 진행률순", () => {
    const goals = [
      makeGoal({ id: 1, progress_pct: "80" }),
      makeGoal({ id: 2, progress_pct: "10" }),
      makeGoal({ id: 3, progress_pct: "50" }),
    ];
    expect(sortGoals(goals, "진행률순").map((g) => g.id)).toEqual([2, 3, 1]);
  });

  it("sorts by nearest target_date first for 마감임박순", () => {
    const goals = [
      makeGoal({ id: 1, target_date: isoDaysFromNow(90) }),
      makeGoal({ id: 2, target_date: isoDaysFromNow(10) }),
      makeGoal({ id: 3, target_date: isoDaysFromNow(30) }),
    ];
    expect(sortGoals(goals, "마감임박순").map((g) => g.id)).toEqual([2, 3, 1]);
  });

  it("puts target_age-only goals after dated goals, and goals with neither at the end", () => {
    const goals = [
      makeGoal({ id: 1, target_date: null, target_age: null }),
      makeGoal({ id: 2, target_date: isoDaysFromNow(30) }),
      makeGoal({ id: 3, target_date: null, target_age: 40 }),
    ];
    expect(sortGoals(goals, "마감임박순").map((g) => g.id)).toEqual([2, 3, 1]);
  });

  it("does not mutate the input array", () => {
    const goals = [makeGoal({ id: 1, priority: 2 }), makeGoal({ id: 2, priority: 1 })];
    const original = goals.slice();
    sortGoals(goals, "우선순위순");
    expect(goals).toEqual(original);
  });
});

describe("pinHouseholdGoalsFirst", () => {
  it("moves the household net-worth goal to the front and keeps the rest in order", () => {
    const a = makeGoal({ id: 1, priority: 1 });
    const nw = makeGoal({ id: 2, kind: "net_worth", priority: 5 });
    const b = makeGoal({ id: 3, priority: 2 });
    expect(pinHouseholdGoalsFirst([a, nw, b]).map((g) => g.id)).toEqual([2, 1, 3]);
  });

  it("puts the combined goal before the net-worth goal", () => {
    const a = makeGoal({ id: 1, priority: 1 });
    const nw = makeGoal({ id: 2, kind: "net_worth" });
    const combined = makeGoal({ id: 3, kind: "combined", priority: 9 });
    expect(pinHouseholdGoalsFirst([a, nw, combined]).map((g) => g.id)).toEqual([3, 2, 1]);
  });
});
