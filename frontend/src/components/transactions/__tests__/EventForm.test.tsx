import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import EventForm, { emptyEventFormValues, eventToFormValues } from "@/components/transactions/EventForm";
import type { EventOut } from "@/types";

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

  it("매년 반복을 고르면 반복 종료일과 함께 보낸다", () => {
    const onSubmit = vi.fn();
    render(
      <EventForm
        initialValues={{ ...emptyEventFormValues("2026-10-03"), title: "결혼기념일" }}
        submitLabel="저장"
        onSubmit={onSubmit}
      />,
    );

    fireEvent.change(screen.getByLabelText("반복"), { target: { value: "yearly" } });
    fireEvent.change(screen.getByLabelText("반복 종료일 (선택)"), { target: { value: "2036-12-31" } });
    fireEvent.click(screen.getByRole("button", { name: "저장" }));

    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ frequency: "yearly", recurrence_end_date: "2036-12-31" }),
    );
  });
});

vi.mock("@/api/gifts", () => ({
  fetchGiftHistory: vi.fn(async (name: string) => ({
    name,
    given_total: "0",
    received_total: "100000",
    records: [
      {
        id: 1,
        direction: "received",
        person_name: name,
        event_kind: "wedding",
        event_date: "2025-05-10",
        amount: "100000",
      },
    ],
  })),
}));

function renderWithQuery(ui: React.ReactElement) {
  render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);
}

const SAVED_EVENT = {
  id: 1,
  title: "민준 결혼식",
  description: null,
  location: null,
  all_day: false,
  start_at: "2026-07-18T12:00:00",
  end_at: null,
  frequency: "once",
  recurrence_end_date: null,
  reminder_minutes_before: null,
  creator: { id: "u-1", display_name: "나" },
  assignee: null,
  completed_at: null,
  occurrence_start: "2026-07-18T12:00:00",
} as unknown as EventOut;

describe("EventForm 경조사 일정", () => {
  it("제목으로 권한 칩을 누르면 행사 종류를 채우고, 이름을 적으면 장부 기록을 보이고 함께 보낸다", async () => {
    const onSubmit = vi.fn();
    renderWithQuery(
      <EventForm initialValues={{ ...emptyEventFormValues("2026-07-18"), title: "민준이 돌잔치" }} submitLabel="저장" onSubmit={onSubmit} />,
    );

    fireEvent.click(screen.getByRole("button", { name: "돌잔치 같아요 — 장부와 이어 두기" }));
    expect(screen.getByLabelText("경조사 일정이에요")).toBeChecked();
    expect(screen.getByLabelText("행사")).toHaveValue("first_birthday");

    // 이름 없이 저장하면 막고 알린다
    fireEvent.click(screen.getByRole("button", { name: "저장" }));
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByText("누구의 행사인지 적어 주세요.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/누구의 행사인가요/), { target: { value: " 김민준 " } });
    expect(await screen.findByText("받은 돈 100,000원 · 최근: 2025.05.10 결혼식 · 받음 100,000원")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "저장" }));
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ gift_person_name: "김민준", gift_event_kind: "first_birthday" }),
    );
  });

  it("반복 일정이면 경조사 칸을 숨기고 비워 보낸다", () => {
    const onSubmit = vi.fn();
    renderWithQuery(
      <EventForm
        initialValues={{
          ...emptyEventFormValues("2026-07-18"),
          title: "모임",
          frequency: "weekly",
          gift: true,
          gift_person_name: "김민준",
        }}
        submitLabel="저장"
        onSubmit={onSubmit}
      />,
    );

    expect(screen.queryByLabelText("경조사 일정이에요")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "저장" }));
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ gift_person_name: null, gift_event_kind: null }));
  });

  it("경조사 칸이 없던 옛 응답으로 연 수정 폼은 칸을 숨기고 보내지 않는다", () => {
    const onSubmit = vi.fn();
    renderWithQuery(<EventForm initialValues={eventToFormValues(SAVED_EVENT)} submitLabel="저장" onSubmit={onSubmit} />);

    expect(screen.queryByLabelText("경조사 일정이에요")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "저장" }));
    expect(onSubmit.mock.calls[0][0]).not.toHaveProperty("gift_person_name");
  });

  it("저장된 경조사 일정은 그 값으로 연다", () => {
    renderWithQuery(
      <EventForm
        initialValues={eventToFormValues({ ...SAVED_EVENT, gift_person_name: "김민준", gift_event_kind: "wedding" })}
        submitLabel="저장"
        onSubmit={vi.fn()}
      />,
    );
    expect(screen.getByLabelText("경조사 일정이에요")).toBeChecked();
    expect(screen.getByLabelText(/누구의 행사인가요/)).toHaveValue("김민준");
  });
});
