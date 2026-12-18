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

  it("금액이 정해진 내역은 미리 적기 창에 고치라는 안내가 없다", async () => {
    mockApi({ "GET /events": { items: [], recurring_due: [RENT], recurring_occurrences: [] } });
    renderPage(<TodayScheduleCard day="2026-08-13" users={[ME]} />);

    fireEvent.click(await screen.findByRole("button", { name: "월세 미리 적기" }));
    expect(screen.queryByText(/예상 금액이 채워져 있어요/)).not.toBeInTheDocument();
  });
});
