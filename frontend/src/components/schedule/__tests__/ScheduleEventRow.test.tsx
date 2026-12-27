import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import ScheduleEventRow from "@/components/schedule/ScheduleEventRow";
import { ME } from "@/test/fixtures";
import type { EventOut } from "@/types";

const base: EventOut = {
  id: 1,
  title: "병원",
  description: null,
  location: null,
  all_day: false,
  start_at: "2026-07-15T14:00:00",
  end_at: "2026-07-15T15:30:00",
  frequency: "once",
  recurrence_end_date: null,
  reminder_minutes_before: null,
  creator: ME,
  assignee: ME,
  completed_at: null,
  occurrence_start: "2026-07-15T14:00:00",
  occurrence_end: "2026-07-15T15:30:00",
};

describe("ScheduleEventRow", () => {
  it("끝나는 시각과 메모를 보인다", () => {
    render(
      <ScheduleEventRow event={{ ...base, description: "신분증 챙기기\n주차는 지하 2층" }} onToggleComplete={vi.fn()} readOnly />,
    );
    expect(screen.getByText(/^14:00~15:30 · 담당/)).toBeInTheDocument();
    expect(screen.getByText(/신분증 챙기기/)).toBeInTheDocument();
  });

  it("매년 반복 일정에 '매년' 배지를 단다", () => {
    render(
      <ScheduleEventRow
        event={{ ...base, title: "결혼기념일", frequency: "yearly", all_day: true }}
        onToggleComplete={vi.fn()}
        readOnly
      />,
    );
    expect(screen.getByText("매년")).toBeInTheDocument();
  });

  it("여러 날 일정은 그 날이 며칠째인지 보인다", () => {
    const trip = {
      ...base,
      title: "제주 여행",
      all_day: true,
      occurrence_start: "2026-07-30T00:00:00",
      occurrence_end: "2026-08-02T00:00:00",
    };
    render(<ScheduleEventRow event={trip} day="2026-07-31" onToggleComplete={vi.fn()} readOnly />);
    expect(screen.getByText(/^2일째 · 종일 · 8월 2일까지/)).toBeInTheDocument();
  });
});
