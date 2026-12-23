import { describe, expect, it } from "vitest";
import { eventCoversDay, eventDays, eventEndDate, eventTimeLabel } from "@/utils/eventSpan";

const ev = (occurrence_start: string, occurrence_end: string | null | undefined, all_day = false) => ({
  occurrence_start,
  occurrence_end,
  all_day,
});

describe("eventEndDate", () => {
  it("끝이 없거나 옛 응답이면 시작일", () => {
    expect(eventEndDate(ev("2026-07-15T10:00:00", null))).toBe("2026-07-15");
    expect(eventEndDate(ev("2026-07-15T10:00:00", undefined))).toBe("2026-07-15");
  });

  it("종일 일정은 끝나는 날을 포함한다", () => {
    expect(eventEndDate(ev("2026-07-30T00:00:00", "2026-08-02T00:00:00", true))).toBe("2026-08-02");
  });

  it("시각 일정이 자정에 끝나면 그 전날까지", () => {
    expect(eventEndDate(ev("2026-07-15T22:00:00", "2026-07-16T00:00:00"))).toBe("2026-07-15");
    expect(eventEndDate(ev("2026-07-15T22:00:00", "2026-07-16T01:00:00"))).toBe("2026-07-16");
  });
});

describe("eventDays", () => {
  it("걸친 날 중 범위 안만", () => {
    const trip = ev("2026-07-30T00:00:00", "2026-08-02T00:00:00", true);
    expect(eventDays(trip, "2026-08-01", "2026-08-31")).toEqual(["2026-08-01", "2026-08-02"]);
    expect(eventDays(trip, "2026-07-01", "2026-07-31")).toEqual(["2026-07-30", "2026-07-31"]);
    expect(eventCoversDay(trip, "2026-08-02")).toBe(true);
    expect(eventCoversDay(trip, "2026-08-03")).toBe(false);
  });
});

describe("eventTimeLabel", () => {
  it("하루 일정", () => {
    expect(eventTimeLabel(ev("2026-07-15T14:00:00", "2026-07-15T16:00:00"))).toBe("14:00~16:00");
    expect(eventTimeLabel(ev("2026-07-15T14:00:00", null))).toBe("14:00");
    expect(eventTimeLabel(ev("2026-07-15T00:00:00", null, true))).toBe("종일");
  });

  it("여러 날 일정은 끝나는 날을, 둘째 날부터는 며칠째를", () => {
    const trip = ev("2026-07-30T00:00:00", "2026-08-02T00:00:00", true);
    expect(eventTimeLabel(trip)).toBe("종일 · 8월 2일까지");
    expect(eventTimeLabel(trip, "2026-07-30")).toBe("종일 · 8월 2일까지");
    expect(eventTimeLabel(trip, "2026-08-01")).toBe("3일째 · 종일 · 8월 2일까지");
    expect(eventTimeLabel(ev("2026-07-03T18:00:00", "2026-07-05T12:00:00"))).toBe("18:00 ~ 7월 5일 12:00");
  });
});
