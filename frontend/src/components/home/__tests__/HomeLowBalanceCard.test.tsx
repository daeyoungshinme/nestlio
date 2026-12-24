import { screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import HomeLowBalanceCard from "@/components/home/HomeLowBalanceCard";
import { apiClientMock, mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import type { LowBalanceOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const ROW: LowBalanceOut = {
  account_id: 1,
  account_name: "생활비 통장",
  balance: "500000",
  short_on: "2026-12-20",
  short_by: "250000",
  outgoing_total: "750000",
  outgoing_count: 2,
  largest_outgoing_name: "월세",
};

beforeEach(() => {
  resetApiMock();
  apiClientMock.apiGet.mockClear();
});

describe("HomeLowBalanceCard", () => {
  it("shows when and how much the account falls short", async () => {
    mockApi({ "GET /dashboard/low-balance": [ROW] });
    renderPage(<HomeLowBalanceCard today="2026-12-16" />);
    expect(await screen.findByText("생활비 통장 · 12월 20일에 250,000원 부족")).toBeInTheDocument();
    expect(screen.getByText(/월세 외 1건\) · 앱 잔액 500,000원/)).toBeInTheDocument();
    expect(screen.getByRole("link")).toHaveAttribute("href", "/accounts?section=계좌");
  });

  it("details only the first account (server sorts by date) and counts the rest", async () => {
    mockApi({
      "GET /dashboard/low-balance": [
        { ...ROW, account_id: 2, account_name: "고정비 통장", short_on: "2026-12-16", outgoing_count: 1 },
        ROW,
        { ...ROW, account_id: 3, account_name: "용돈 통장", short_on: "2026-12-21" },
      ],
    });
    renderPage(<HomeLowBalanceCard today="2026-12-16" />);
    expect(await screen.findByText("고정비 통장 · 오늘 250,000원 부족 외 2곳")).toBeInTheDocument();
    expect(screen.getByText(/나갈 돈 750,000원\(월세\) · 앱 잔액 500,000원/)).toBeInTheDocument();
    expect(screen.queryByText(/생활비 통장/)).toBeNull();
    expect(screen.queryByText(/용돈 통장/)).toBeNull();
  });

  it("stays hidden when nothing falls short", async () => {
    mockApi({ "GET /dashboard/low-balance": [] });
    renderPage(<HomeLowBalanceCard today="2026-12-16" />);
    await waitFor(() => expect(apiClientMock.apiGet).toHaveBeenCalled());
    expect(screen.queryByRole("link")).toBeNull();
  });
});
