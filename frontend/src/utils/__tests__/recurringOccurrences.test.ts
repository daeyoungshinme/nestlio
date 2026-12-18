import { describe, expect, it } from "vitest";
import { pastOccurrences } from "@/utils/recurringOccurrences";

describe("pastOccurrences", () => {
  it("매달 — 지난 회차 수와 오늘부터 처음 적힐 날", () => {
    expect(pastOccurrences("monthly", "2026-03-25", [], "2026-07-15")).toEqual({ count: 4, firstFromToday: "2026-07-25" });
    // 31일은 짧은 달에 말일로, 다음 달엔 다시 31일
    expect(pastOccurrences("monthly", "2026-01-31", [], "2026-03-15")).toEqual({ count: 2, firstFromToday: "2026-03-31" });
  });

  it("한 달 여러 날·매주·매년", () => {
    expect(pastOccurrences("monthly", "2026-07-01", [5, 25], "2026-07-15")).toEqual({
      count: 1,
      firstFromToday: "2026-07-25",
    });
    expect(pastOccurrences("weekly", "2026-07-03", [], "2026-07-15")).toEqual({ count: 2, firstFromToday: "2026-07-17" });
    expect(pastOccurrences("yearly", "2024-02-29", [], "2026-07-15")).toEqual({ count: 3, firstFromToday: "2027-02-28" });
  });

  it("오늘이 회차면 오늘부터 적힌다 — 지난 회차가 아니다", () => {
    expect(pastOccurrences("weekly", "2026-07-01", [], "2026-07-15")).toEqual({ count: 2, firstFromToday: "2026-07-15" });
  });

  it("시작일이 오늘이거나 뒤면, 또는 지난 회차가 없으면 null", () => {
    expect(pastOccurrences("monthly", "2026-07-15", [], "2026-07-15")).toBeNull();
    expect(pastOccurrences("monthly", "2026-08-01", [], "2026-07-15")).toBeNull();
    expect(pastOccurrences("monthly", "2026-07-10", [20], "2026-07-15")).toBeNull(); // 첫 지정일이 7/20
    expect(pastOccurrences("monthly", "", [], "2026-07-15")).toBeNull();
  });
});
