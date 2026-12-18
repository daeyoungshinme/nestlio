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
});
