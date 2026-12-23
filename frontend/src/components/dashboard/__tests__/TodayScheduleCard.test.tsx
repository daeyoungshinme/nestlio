import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import TodayScheduleCard from "@/components/dashboard/TodayScheduleCard";
import { apiWrites, mockApi, resetApiMock } from "@/test/apiMock";
import { ME } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import type { RecurringOut } from "@/types";
import { currentDateIso } from "@/utils/date";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const RENT = {
  id: 5,
  name: "월세",
  amount: "800000.00",
  type: "expense",
  next_due_date: "2026-08-15",
  is_active: true,
} as RecurringOut;

afterEach(() => resetApiMock());

describe("TodayScheduleCard 예정 고정 지출", () => {
  it("이미 낸 예정 내역을 홈에서 바로 적는다", async () => {
    mockApi({
      "GET /events": { items: [], recurring_due: [RENT], recurring_occurrences: [] },
      "POST /recurring/5/record": { id: 90, description: "월세", amount: "800000.00" },
    });
    renderPage(<TodayScheduleCard day="2026-08-13" users={[ME]} />);

    fireEvent.click(await screen.findByRole("button", { name: "월세 미리 적기" }));
    fireEvent.click(screen.getByRole("button", { name: "적기" }));

    await waitFor(() =>
      expect(apiWrites).toContainEqual({
        method: "POST",
        url: "/recurring/5/record",
        data: { due_date: "2026-08-15", amount: "800000", transaction_date: currentDateIso() },
      }),
    );
  });

  it("금액이 매번 다른 내역은 예상 금액이라고 알리고, 미리 적을 때 실제 금액으로 고치라고 한다", async () => {
    const fee = { ...RENT, id: 6, name: "관리비", amount: "230000.00", amount_varies: true } as RecurringOut;
    mockApi({ "GET /events": { items: [], recurring_due: [RENT, fee], recurring_occurrences: [] } });
    renderPage(<TodayScheduleCard day="2026-08-13" users={[ME]} />);

    await screen.findByText("관리비");
    expect(screen.getAllByText("예상")).toHaveLength(1);

    fireEvent.click(screen.getByRole("button", { name: "관리비 미리 적기" }));
    expect(screen.getByText(/예상 금액이 채워져 있어요. 실제로 낸 금액으로 고쳐 주세요./)).toBeInTheDocument();
  });

  it("주말·공휴일로 옮겨 적는 내역은 옮긴 날로 보이고 그 순서로 놓인다", async () => {
    const card = { ...RENT, id: 7, name: "카드값", next_due_date: "2026-08-15", next_post_date: "2026-08-18" } as RecurringOut;
    const phone = { ...RENT, id: 8, name: "통신비", next_due_date: "2026-08-17" } as RecurringOut;
    // 8-21이 예정일이지만 전 평일로 옮겨 7일 안(8-19)에 든다
    const salary = { ...RENT, id: 9, name: "월급", next_due_date: "2026-08-22", next_post_date: "2026-08-19" } as RecurringOut;
    mockApi({ "GET /events": { items: [], recurring_due: [card, phone, salary], recurring_occurrences: [] } });
    renderPage(<TodayScheduleCard day="2026-08-13" users={[ME]} />);

    await screen.findByText("통신비");
    const names = screen.getAllByText(/^(카드값|통신비|월급)$/).map((el) => el.textContent);
    expect(names).toEqual(["2026.08.17통신비", "2026.08.18카드값", "2026.08.19월급"]);
  });

  it("어제 시작한 여러 날 일정도 끝나는 날까지 오늘 일정에 남는다", async () => {
    const trip = {
      id: 3,
      title: "제주 여행",
      all_day: true,
      creator: ME,
      assignee: null,
      completed_at: null,
      occurrence_start: "2026-08-12T00:00:00",
      occurrence_end: "2026-08-14T00:00:00",
    };
    const past = { ...trip, id: 4, title: "지난 회의", occurrence_start: "2026-08-12T10:00:00", occurrence_end: null };
    mockApi({ "GET /events": { items: [trip, past], recurring_due: [], recurring_occurrences: [] } });
    renderPage(<TodayScheduleCard day="2026-08-13" users={[ME]} />);

    expect(await screen.findByText("제주 여행")).toBeInTheDocument();
    expect(screen.queryByText("지난 회의")).not.toBeInTheDocument();
  });

  it("금액이 정해진 내역은 미리 적기 창에 고치라는 안내가 없다", async () => {
    mockApi({ "GET /events": { items: [], recurring_due: [RENT], recurring_occurrences: [] } });
    renderPage(<TodayScheduleCard day="2026-08-13" users={[ME]} />);

    fireEvent.click(await screen.findByRole("button", { name: "월세 미리 적기" }));
    expect(screen.queryByText(/예상 금액이 채워져 있어요/)).not.toBeInTheDocument();
  });
});
