import { describe, expect, it, afterEach, vi } from "vitest";
import {
  capSpendStatus,
  capSpendSummary,
  computeCardStatus,
  computeGoalStatus,
  daysUntil,
  formatDday,
  isGoalAchieved,
  isGoalDone,
} from "@/utils/goalStatus";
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

describe("daysUntil", () => {
  it("is negative for a past date", () => {
    expect(daysUntil(isoDaysFromNow(-5))).toBeLessThan(0);
  });

  it("is positive for a future date", () => {
    expect(daysUntil(isoDaysFromNow(5))).toBeGreaterThan(0);
  });
});

describe("formatDday", () => {
  afterEach(() => vi.useRealTimers());

  it("counts down, shows D-day today, and counts up once passed", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 6, 15, 9, 0));
    expect(formatDday("2026-07-20")).toBe("D-5");
    expect(formatDday("2026-07-15")).toBe("D-day");
    expect(formatDday("2026-07-12")).toBe("D+3");
  });
});

describe("computeGoalStatus", () => {
  it("returns achieved once progress reaches 100%", () => {
    expect(computeGoalStatus(makeGoal({ progress_pct: "100" }))).toBe("achieved");
    expect(computeGoalStatus(makeGoal({ progress_pct: "120" }))).toBe("achieved");
  });

  it("returns behind when the target date has already passed without completion", () => {
    expect(computeGoalStatus(makeGoal({ progress_pct: "50", target_date: isoDaysFromNow(-1) }))).toBe("behind");
  });

  it("returns neutral when there is no target date/age to judge pace against", () => {
    expect(
      computeGoalStatus(makeGoal({ progress_pct: "10", target_date: null, suggested_monthly_amount: null })),
    ).toBe("neutral");
  });

  it("returns on_track when monthly saving meets the suggested pace", () => {
    expect(
      computeGoalStatus(
        makeGoal({
          progress_pct: "10",
          target_date: isoDaysFromNow(90),
          suggested_monthly_amount: "100000",
          monthly_saving_amount: "100000",
          planned_monthly_amount: "100000",
        }),
      ),
    ).toBe("on_track");
  });

  it("returns behind when monthly saving falls meaningfully short of the suggested pace", () => {
    expect(
      computeGoalStatus(
        makeGoal({
          progress_pct: "10",
          target_date: isoDaysFromNow(90),
          suggested_monthly_amount: "100000",
          monthly_saving_amount: "50000",
          planned_monthly_amount: "50000",
        }),
      ),
    ).toBe("behind");
  });

  it("tolerates a small rounding shortfall within the 90% slack", () => {
    expect(
      computeGoalStatus(
        makeGoal({
          progress_pct: "10",
          target_date: isoDaysFromNow(90),
          suggested_monthly_amount: "100000",
          monthly_saving_amount: "95000",
          planned_monthly_amount: "95000",
        }),
      ),
    ).toBe("on_track");
  });
});

describe("computeCardStatus", () => {
  it("delegates to computeGoalStatus for kind=goal", () => {
    const goal = makeGoal({ kind: "goal", progress_pct: "100" });
    expect(computeCardStatus(goal)).toBe("achieved");
  });

  it("maps a challenge's effective_status instead of using pace-based logic", () => {
    const active = makeGoal({ kind: "challenge", effective_status: "active", suggested_monthly_amount: "999999" });
    const succeeded = makeGoal({ kind: "challenge", effective_status: "succeeded" });
    const expired = makeGoal({ kind: "challenge", effective_status: "expired" });
    expect(computeCardStatus(active)).toBe("on_track");
    expect(computeCardStatus(succeeded)).toBe("achieved");
    expect(computeCardStatus(expired)).toBe("expired");
  });
});

describe("지출 상한 챌린지", () => {
  const cap = (overrides: Partial<FinancialGoalOut>) =>
    makeGoal({
      kind: "challenge",
      challenge_metric: "category_cap",
      required_amount: "300000",
      current_amount: "240000",
      remaining_amount: "60000",
      progress_pct: "80",
      effective_status: "active",
      ...overrides,
    });

  it("넘으면 넘었어요 상태이고 달성 묶음으로 옮기지 않는다", () => {
    const exceeded = cap({ effective_status: "exceeded", progress_pct: "100", current_amount: "320000" });
    expect(computeCardStatus(exceeded)).toBe("exceeded");
    expect(isGoalAchieved(exceeded)).toBe(false);
    expect(isGoalDone(exceeded)).toBe(false);
  });

  it("상한에 닿아도(진행률 100%) 기간을 마치기 전엔 달성이 아니다", () => {
    expect(isGoalDone(cap({ progress_pct: "100", current_amount: "300000", remaining_amount: "0" }))).toBe(false);
  });

  it("막대 색은 80%부터 주의, 넘으면 위험", () => {
    expect(capSpendStatus(cap({ progress_pct: "79.9" }))).toBe("ok");
    expect(capSpendStatus(cap({ progress_pct: "80" }))).toBe("warn");
    expect(capSpendStatus(cap({ effective_status: "exceeded", progress_pct: "100" }))).toBe("critical");
  });

  it("쓴 돈·상한·남은 여유 한 줄, 넘었으면 넘은 금액", () => {
    expect(capSpendSummary(cap({}))).toBe("쓴 돈 24만원 / 상한 30만원 · 남은 여유 6만원");
    expect(capSpendSummary(cap({ effective_status: "exceeded", current_amount: "320000", remaining_amount: "0" }))).toBe(
      "쓴 돈 32만원 / 상한 30만원 · 2만원 넘음",
    );
  });
});

describe("isGoalAchieved", () => {
  it("uses progress_pct for kind=goal", () => {
    expect(isGoalAchieved(makeGoal({ kind: "goal", progress_pct: "100" }))).toBe(true);
    expect(isGoalAchieved(makeGoal({ kind: "goal", progress_pct: "50" }))).toBe(false);
  });

  it("uses effective_status for kind=challenge, keeping expired-but-unmet challenges active", () => {
    expect(isGoalAchieved(makeGoal({ kind: "challenge", effective_status: "succeeded" }))).toBe(true);
    expect(isGoalAchieved(makeGoal({ kind: "challenge", effective_status: "expired" }))).toBe(false);
    expect(isGoalAchieved(makeGoal({ kind: "challenge", effective_status: "active" }))).toBe(false);
  });
});

describe("isGoalDone", () => {
  it("저장된 달성일은 장기 목표·챌린지만 인정하고, 순자산·통합은 지금 진행률로 본다", () => {
    expect(isGoalDone(makeGoal({ kind: "goal", progress_pct: "40", achieved_on: "2026-08-02" }))).toBe(true);
    expect(isGoalDone(makeGoal({ kind: "net_worth", progress_pct: "40", achieved_on: "2026-08-02" }))).toBe(false);
    expect(isGoalDone(makeGoal({ kind: "net_worth", progress_pct: "100", achieved_on: null }))).toBe(true);
    expect(isGoalDone(makeGoal({ kind: "goal", progress_pct: "40", achieved_on: null }))).toBe(false);
  });
});
