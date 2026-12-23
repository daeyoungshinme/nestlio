import { describe, expect, it } from "vitest";
import { nextPostDate, recurringScheduleLabel } from "@/utils/recurringSchedule";

describe("nextPostDate", () => {
  it("주말·공휴일로 옮긴 날을 쓰고, 옛 응답이면 예정일", () => {
    expect(nextPostDate({ next_due_date: "2026-08-15", next_post_date: "2026-08-18" })).toBe("2026-08-18");
    expect(nextPostDate({ next_due_date: "2026-08-15" })).toBe("2026-08-15");
  });
});

const base = { day_of_month: null, days_of_month: null, next_due_date: "2026-08-14" };

describe("recurringScheduleLabel", () => {
  it("매주는 다음 예정일의 요일", () => {
    expect(recurringScheduleLabel({ ...base, frequency: "weekly" })).toBe("매주 금요일");
  });

  it("매월은 지정일 — 짧은 달에 당겨진 예정일이 아니라 원래 날", () => {
    expect(recurringScheduleLabel({ ...base, frequency: "monthly", day_of_month: 31, next_due_date: "2026-09-30" })).toBe(
      "매월 31일",
    );
    expect(recurringScheduleLabel({ ...base, frequency: "monthly", day_of_month: 5, days_of_month: [5, 25] })).toBe(
      "매월 5, 25일",
    );
    expect(recurringScheduleLabel({ ...base, frequency: "monthly" })).toBe("매월 14일");
  });

  it("매년은 다음 예정일의 달과 지정일", () => {
    expect(recurringScheduleLabel({ ...base, frequency: "yearly", day_of_month: 29, next_due_date: "2027-02-28" })).toBe(
      "매년 2월 29일",
    );
  });
});
