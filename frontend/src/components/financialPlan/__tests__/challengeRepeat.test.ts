import { describe, expect, it } from "vitest";
import {
  canRepeatChallenge,
  repeatDraft,
  repeatPeriod,
  repeatResultLine,
} from "@/components/financialPlan/challengeRepeat";
import { goal } from "@/test/fixtures";

function challenge(overrides: Parameters<typeof goal>[0] = {}) {
  return goal({
    kind: "challenge",
    name: "배달 줄이기",
    start_date: "2026-11-01",
    target_date: "2026-11-30",
    required_amount: "300000",
    current_amount: "250000",
    status: "succeeded",
    challenge_metric: "category_cap",
    category_ids: [3, 4],
    funding_sources: [{ type: "account", id: 1, name: "생활비 통장" }],
    monthly_targets: [],
    ...overrides,
  } as Parameters<typeof goal>[0]);
}

describe("canRepeatChallenge", () => {
  it("shows for succeeded or ended challenges only", () => {
    const today = "2026-12-29";
    expect(canRepeatChallenge({ kind: "challenge", status: "succeeded", target_date: "2027-01-31" }, today)).toBe(true);
    expect(canRepeatChallenge({ kind: "challenge", status: "active", target_date: "2026-12-28" }, today)).toBe(true);
    expect(canRepeatChallenge({ kind: "challenge", status: "active", target_date: "2026-12-29" }, today)).toBe(false);
    expect(canRepeatChallenge({ kind: "goal", status: "succeeded", target_date: "2026-01-01" }, today)).toBe(false);
  });
});

describe("repeatPeriod", () => {
  it("moves a whole-month period to the month after it ended", () => {
    expect(repeatPeriod("2026-12-01", "2026-12-31", "2026-12-29")).toEqual({
      start_date: "2027-01-01",
      target_date: "2027-01-31",
    });
    expect(repeatPeriod("2026-10-01", "2026-12-31", "2026-12-20")).toEqual({
      start_date: "2027-01-01",
      target_date: "2027-03-31",
    });
  });

  it("starts this month until the 7th when the next month is already here", () => {
    expect(repeatPeriod("2026-11-01", "2026-11-30", "2026-12-07")).toEqual({
      start_date: "2026-12-01",
      target_date: "2026-12-31",
    });
    expect(repeatPeriod("2026-11-01", "2026-11-30", "2026-12-08")).toEqual({
      start_date: "2027-01-01",
      target_date: "2027-01-31",
    });
    expect(repeatPeriod("2026-01-01", "2026-02-28", "2026-12-03")).toEqual({
      start_date: "2026-12-01",
      target_date: "2027-01-31",
    });
  });

  it("starts today with the same number of days when the period is not whole months", () => {
    expect(repeatPeriod("2026-11-10", "2026-11-23", "2026-12-29")).toEqual({
      start_date: "2026-12-29",
      target_date: "2027-01-11",
    });
    // 말일이 아닌 날에 끝나면 달 단위가 아니다.
    expect(repeatPeriod("2026-11-01", "2026-11-29", "2026-12-29")).toEqual({
      start_date: "2026-12-29",
      target_date: "2027-01-26",
    });
  });
});

describe("repeatDraft", () => {
  it("keeps the target, resets progress and funding, and drops inactive categories", () => {
    const { draft, droppedCategories } = repeatDraft(challenge(), "2026-12-29", new Set(["3"]));
    expect(draft).toMatchObject({
      kind: "challenge",
      name: "배달 줄이기",
      challenge_metric: "category_cap",
      required_amount: "300000",
      current_amount: "0",
      start_date: "2027-01-01",
      target_date: "2027-01-31",
      category_ids: ["3"],
      account_ids: [],
      monthly_targets: [],
    });
    expect(droppedCategories).toBe(1);
  });

  it("clamps no-spend target days to the new period", () => {
    const old = challenge({
      challenge_metric: "no_spend_days",
      category_ids: [],
      start_date: "2026-12-01",
      target_date: "2026-12-31",
      target_days: 31,
    } as Parameters<typeof goal>[0]);
    const { draft } = repeatDraft(old, "2027-02-03", new Set());
    expect(draft).toMatchObject({ start_date: "2027-02-01", target_date: "2027-02-28", target_days: "28" });
  });
});

describe("repeatResultLine", () => {
  it("describes the last result per metric", () => {
    expect(
      repeatResultLine({
        challenge_metric: "category_cap",
        current_amount: "250000",
        required_amount: "300000",
        current_days: null,
        target_days: null,
        effective_status: "succeeded",
      }),
    ).toBe("지난번 쓴 돈 250,000원 / 상한 300,000원 · 지켰어요");
    expect(
      repeatResultLine({
        challenge_metric: "category_cap",
        current_amount: "350000",
        required_amount: "300000",
        current_days: null,
        target_days: null,
        effective_status: "exceeded",
      }),
    ).toContain("넘었어요");
    expect(
      repeatResultLine({
        challenge_metric: "no_spend_days",
        current_amount: "0",
        required_amount: "0",
        current_days: 6,
        target_days: 10,
        effective_status: null,
      }),
    ).toBe("지난번 무지출 6일 / 10일 · 못 채웠어요");
  });
});
