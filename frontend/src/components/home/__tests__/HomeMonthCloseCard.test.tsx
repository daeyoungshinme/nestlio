import { screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClientMock, mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import type { MonthCloseOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const { default: HomeMonthCloseCard } = await import("@/components/home/HomeMonthCloseCard");

const close = (yearMonth: string, remaining: number): MonthCloseOut => ({
  year_month: yearMonth,
  next_year_month: "2027-01",
  steps: [],
  remaining,
});

beforeEach(() => {
  resetApiMock();
  apiClientMock.apiGet.mockClear();
});

describe("HomeMonthCloseCard", () => {
  it("다음 달 7일까지는 지난달 정리가 남았으면 한 줄로 잇는다", async () => {
    mockApi({ "GET /dashboard/month-close": ({ year_month }: { year_month: string }) => close(year_month, 2) });
    renderPage(<HomeMonthCloseCard today="2027-01-07" />, { route: "/" });

    expect(await screen.findByText("12월 정리하기")).toBeInTheDocument();
    expect(screen.getByText("달을 닫기 전에 2가지가 남았어요")).toBeInTheDocument();
    expect(screen.getByRole("link")).toHaveAttribute("href", "/month-close?month=2026-12");
  });

  it("말일 사흘 전부터는 이번 달을 본다", async () => {
    mockApi({ "GET /dashboard/month-close": ({ year_month }: { year_month: string }) => close(year_month, 1) });
    renderPage(<HomeMonthCloseCard today="2026-12-29" />, { route: "/" });

    expect(await screen.findByText("12월 정리하기")).toBeInTheDocument();
    expect(screen.getByRole("link")).toHaveAttribute("href", "/month-close?month=2026-12");
  });

  it("그 밖의 날에는 묻지 않고, 다 끝냈으면 그리지 않는다", async () => {
    mockApi({ "GET /dashboard/month-close": close("2026-12", 0) });
    const { container, unmount } = renderPage(<HomeMonthCloseCard today="2026-12-15" />, { route: "/" });
    expect(container).toBeEmptyDOMElement();
    expect(apiClientMock.apiGet).not.toHaveBeenCalled();
    unmount();

    renderPage(<HomeMonthCloseCard today="2026-12-31" />, { route: "/" });
    await waitFor(() => expect(apiClientMock.apiGet).toHaveBeenCalled());
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
});
