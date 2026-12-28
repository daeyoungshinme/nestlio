import { afterEach, describe, expect, it, vi } from "vitest";
import {
  challengePeriodDays,
  emptyChallengeDraft,
  emptyCombinedDraft,
  emptyNetWorthDraft,
  toPayload,
} from "@/components/financialPlan/goalDraft";

describe("emptyChallengeDraft", () => {
  afterEach(() => vi.useRealTimers());

  it("defaults start/target to today at call time, not at module load", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 8, 25, 23, 59));
    expect(emptyChallengeDraft()).toMatchObject({ kind: "challenge", start_date: "2026-09-25", target_date: "2026-09-25" });

    vi.setSystemTime(new Date(2026, 8, 26, 0, 1));
    expect(emptyChallengeDraft()).toMatchObject({ start_date: "2026-09-26", target_date: "2026-09-26" });
  });
});

describe("toPayload for net_worth goals", () => {
  it("never sends funding sources, monthly targets, manual progress or monthly amount", () => {
    const payload = toPayload({
      ...emptyNetWorthDraft(),
      required_amount: "500000000",
      current_amount: "123",
      monthly_saving_amount: "999",
      savings_product_ids: ["1"],
      monthly_targets: [{ year_month: "2026-10", target_amount: "1" }],
    });
    expect(payload).toMatchObject({
      kind: "net_worth",
      required_amount: "500000000",
      current_amount: "0",
      monthly_saving_amount: "0",
      funding_sources: [],
      monthly_targets: null,
    });
  });
});

describe("combined goal drafts", () => {
  it("defaults to every household member's growlio goal and sends only members", () => {
    const draft = { ...emptyCombinedDraft(["u1", "u2"]), member_goal_ids: ["7"], savings_product_ids: ["1"] };
    expect(toPayload(draft)).toMatchObject({
      kind: "combined",
      member_goal_ids: [7],
      growlio_user_ids: ["u1", "u2"],
      funding_sources: [],
      monthly_targets: null,
      current_amount: "0",
      monthly_saving_amount: "0",
    });
  });

  it("does not send member fields for other kinds", () => {
    expect(toPayload(emptyNetWorthDraft())).toMatchObject({ member_goal_ids: null, growlio_user_ids: null });
  });
});

describe("exclude_real_estate", () => {
  it("is sent only for the net worth goal", () => {
    expect(toPayload({ ...emptyNetWorthDraft(), exclude_real_estate: true })).toMatchObject({ exclude_real_estate: true });
    expect(toPayload({ ...emptyCombinedDraft([]), exclude_real_estate: true })).toMatchObject({ exclude_real_estate: false });
  });
});

describe("no-spend challenge drafts", () => {
  it("sends the metric and target days and zeroes the amount fields", () => {
    const payload = toPayload({
      ...emptyChallengeDraft(),
      name: "무지출 10일",
      challenge_metric: "no_spend_days",
      target_days: "10",
      required_amount: "50000",
      current_amount: "300",
    });
    expect(payload).toMatchObject({
      kind: "challenge",
      challenge_metric: "no_spend_days",
      target_days: 10,
      required_amount: "0",
      current_amount: "0",
    });
  });

  it("keeps amount challenges as they were, without target days", () => {
    const payload = toPayload({ ...emptyChallengeDraft(), required_amount: "50000", target_days: "10" });
    expect(payload).toMatchObject({ challenge_metric: "amount", target_days: null, required_amount: "50000" });
  });

  it("does not send a metric for other kinds", () => {
    expect(toPayload(emptyNetWorthDraft())).not.toHaveProperty("challenge_metric");
  });

  it("counts both ends of the period", () => {
    expect(challengePeriodDays("2026-12-01", "2026-12-31")).toBe(31);
    expect(challengePeriodDays("2026-12-01", "2026-12-01")).toBe(1);
    expect(challengePeriodDays("2026-12-02", "2026-12-01")).toBeNull();
    expect(challengePeriodDays("", "2026-12-01")).toBeNull();
  });
});
