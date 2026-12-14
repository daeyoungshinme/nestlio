import { screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { apiClientMock, mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import type { UpcomingExpensesOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const { default: UpcomingExpensesCard } = await import("@/components/plan/UpcomingExpensesCard");
const { default: HomeUpcomingExpenseCard } = await import("@/components/home/HomeUpcomingExpenseCard");

const DATA: UpcomingExpensesOut = {
  total: "1500000",
  monthly_reserve: "800000",
  months: [
    {
      year_month: "2027-01",
      total: "800000",
      items: [
        { source: "recurring", name: "자동차보험", amount: "700000", due_date: "2027-01-05", memo: null },
        { source: "plan", name: "돌잔치", amount: "100000", due_date: null, memo: null },
      ],
    },
    {
      year_month: "2027-02",
      total: "700000",
      items: [{ source: "last_year", name: "명절비", amount: "700000", due_date: null, memo: "설 선물" }],
    },
  ],
};
const ROUTE = "GET /dashboard/upcoming-expenses";

beforeEach(() => {
  resetApiMock();
  apiClientMock.apiGet.mockClear();
});

it("달마다 큰 지출과 매달 떼어 둘 금액을 보이고, 계획에 없는 것은 그해 연간 계획으로 잇는다", async () => {
  mockApi({ [ROUTE]: DATA });
  renderPage(<UpcomingExpensesCard yearMonth="2026-12" />, { route: "/plan" });

  expect(await screen.findByText("800,000원", { selector: "strong" })).toBeInTheDocument();
  expect(screen.getByText("매년 반복 · 5일")).toBeInTheDocument();
  expect(screen.getByText('작년 이맘때 "설 선물" · 계획에 없음')).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "연간 계획에 넣기" })).toHaveAttribute("href", "/plan?view=연간&year=2027");
});

it("다가오는 큰 지출이 없으면 그리지 않는다", async () => {
  mockApi({ [ROUTE]: { total: "0", monthly_reserve: "0", months: [] } });
  renderPage(<UpcomingExpensesCard yearMonth="2026-12" />, { route: "/plan" });
  await waitFor(() => expect(apiClientMock.apiGet).toHaveBeenCalled());
  expect(screen.queryByText("다가오는 큰 지출")).toBeNull();
});

it("홈은 월말에 다음 달 것만 한 줄로 알리고, 그 전에는 묻지 않는다", async () => {
  mockApi({ [ROUTE]: DATA });
  renderPage(<HomeUpcomingExpenseCard today="2026-12-21" />, { route: "/" });
  expect(apiClientMock.apiGet).not.toHaveBeenCalled();

  renderPage(<HomeUpcomingExpenseCard today="2026-12-22" />, { route: "/" });
  expect(await screen.findByText("다음 달 큰 지출 · 800,000원")).toBeInTheDocument();
  expect(screen.getByText("자동차보험 700,000원 외 1건")).toBeInTheDocument();
});
