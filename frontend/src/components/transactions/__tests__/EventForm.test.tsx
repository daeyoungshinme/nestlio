import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import EventForm, { emptyEventFormValues } from "@/components/transactions/EventForm";

// 종료일만 고르고 시간을 비우면 "00:00"이 가서, 같은 날 오후 일정은 종료가 시작보다 앞섰다(백엔드가 422로 거부).
describe("EventForm end time", () => {
  it("uses the start time when the end time is left blank", () => {
    const onSubmit = vi.fn();
    render(
      <EventForm
        initialValues={{ ...emptyEventFormValues("2026-07-01"), title: "병원", start_time: "14:00", end_date: "2026-07-01" }}
        submitLabel="저장"
        onSubmit={onSubmit}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "저장" }));

    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ start_at: "2026-07-01T14:00:00", end_at: "2026-07-01T14:00:00" }),
    );
  });

  it("시작일을 옮기면 끝나는 날도 같은 만큼 옮긴다", () => {
    const onSubmit = vi.fn();
    render(
      <EventForm
        initialValues={{ ...emptyEventFormValues("2026-07-30"), title: "여행", all_day: true, end_date: "2026-08-01" }}
        submitLabel="저장"
        onSubmit={onSubmit}
      />,
    );

    fireEvent.change(screen.getByLabelText(/^시작일/), { target: { value: "2026-08-05" } });
    fireEvent.click(screen.getByRole("button", { name: "저장" }));

    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ start_at: "2026-08-05T00:00:00", end_at: "2026-08-07T00:00:00" }),
    );
  });

  it("끝나는 때가 시작보다 앞서면 알리고 저장을 막는다", () => {
    const onSubmit = vi.fn();
    render(
      <EventForm
        initialValues={{ ...emptyEventFormValues("2026-07-01"), title: "회의", start_time: "15:00", end_time: "11:00" }}
        submitLabel="저장"
        onSubmit={onSubmit}
      />,
    );

    expect(screen.getByText("끝나는 때가 시작보다 앞서요.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "저장" })).toBeDisabled();
  });

  it("keeps an end time entered without an end date on the start date", () => {
    const onSubmit = vi.fn();
    render(
      <EventForm
        initialValues={{ ...emptyEventFormValues("2026-07-01"), title: "회의", start_time: "10:00", end_time: "11:00" }}
        submitLabel="저장"
        onSubmit={onSubmit}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "저장" }));

    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ start_at: "2026-07-01T10:00:00", end_at: "2026-07-01T11:00:00" }),
    );
  });
});
