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
  it("shows when and how much each account falls short", async () => {
    mockApi({
      "GET /dashboard/low-balance": [
        ROW,
        { ...ROW, account_id: 2, account_name: "고정비 통장", short_on: "2026-12-16", outgoing_count: 1 },
      ],
    });
    renderPage(<HomeLowBalanceCard today="2026-12-16" />);
    expect(await screen.findByText("생활비 통장 · 12월 20일에 250,000원 부족")).toBeInTheDocument();
    expect(screen.getByText(/월세 외 1건\) · 앱 잔액 500,000원/)).toBeInTheDocument();
    expect(screen.getByText("고정비 통장 · 오늘 250,000원 부족")).toBeInTheDocument();
    expect(screen.getByRole("link")).toHaveAttribute("href", "/accounts?section=계좌");
  });

  it("stays hidden when nothing falls short", async () => {
    mockApi({ "GET /dashboard/low-balance": [] });
    renderPage(<HomeLowBalanceCard today="2026-12-16" />);
    await waitFor(() => expect(apiClientMock.apiGet).toHaveBeenCalled());
    expect(screen.queryByRole("link")).toBeNull();
  });
});
