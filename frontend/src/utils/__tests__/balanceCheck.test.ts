import { describe, expect, it } from "vitest";
import { balanceDiff, lastCheckLabel, needsBalanceCheck } from "@/utils/balanceCheck";

const TODAY = "2026-12-16";
const row = (checked_at: string | null) => ({ account_id: 1, account_name: "통장", balance: "0", checked_at });

describe("balanceCheck", () => {
  it("asks again after 30 days or when never checked", () => {
    expect(needsBalanceCheck(row(null), TODAY)).toBe(true);
    expect(needsBalanceCheck(row("2026-11-16T23:59:00"), TODAY)).toBe(true);
    expect(needsBalanceCheck(row("2026-11-17T00:00:00"), TODAY)).toBe(false);
  });

  it("labels the last check", () => {
    expect(lastCheckLabel(null, TODAY)).toBe("아직 맞춘 적 없음");
    expect(lastCheckLabel("2026-12-16T01:00:00", TODAY)).toBe("오늘 맞춤");
    expect(lastCheckLabel("2026-12-10T01:00:00", TODAY)).toBe("6일 전에 맞춤");
  });

  it("ignores empty or sign-only input", () => {
    expect(balanceDiff("", "1000")).toBeNull();
    expect(balanceDiff("-", "1000")).toBeNull();
    expect(balanceDiff("0", "1000.00")).toBe(-1000);
    expect(balanceDiff("1000", "1000.00")).toBe(0);
  });
});
