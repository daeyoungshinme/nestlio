import { describe, expect, it } from "vitest";
import { isMonthCloseWindow, monthCloseDefaultMonth } from "@/utils/monthEnd";

describe("월말 정리 기간", () => {
  it("1~7일엔 지난달, 그 뒤엔 이번 달을 연다", () => {
    expect(monthCloseDefaultMonth("2027-01-07")).toBe("2026-12");
    expect(monthCloseDefaultMonth("2026-12-08")).toBe("2026-12");
  });

  it("말일 사흘 전부터 다음 달 7일까지만 권한다", () => {
    expect(isMonthCloseWindow("2026-12-28")).toBe(false);
    expect(isMonthCloseWindow("2026-12-29")).toBe(true);
    expect(isMonthCloseWindow("2027-01-07")).toBe(true);
    expect(isMonthCloseWindow("2027-01-08")).toBe(false);
  });
});
