import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import MonthOutlook from "@/components/home/MonthOutlook";
import { fetchMonthOutlook } from "@/api/dashboard";
import type { MonthOutlookOut } from "@/types";

vi.mock("@/api/dashboard", () => ({ fetchMonthOutlook: vi.fn() }));

const outlook: MonthOutlookOut = {
  year_month: "2026-12", expected_income: "5000000", spent: "1000000", saved: "500000", remaining_fixed: "700000",
  remaining_flexible: "0", remaining_irregular: "0", remaining_savings: "0", available: "2800000", days_left: 28, daily: "100000",
};

function renderOutlook(over: Partial<MonthOutlookOut> = {}) {
  vi.mocked(fetchMonthOutlook).mockClear().mockResolvedValue({ ...outlook, ...over });
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MonthOutlook today="2026-12-04" />
    </QueryClientProvider>,
  );
}

describe("MonthOutlook", () => {
  it("shows the amount per day and opens the breakdown", async () => {
    renderOutlook();
    await screen.findByText("2,800,000원");
    expect(screen.getByText("하루 100,000원 · 오늘 포함 28일")).toBeInTheDocument();
    expect(screen.getByText("남은 고정비")).not.toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: /앞으로 쓸 수 있는 돈/ }));
    expect(screen.getByText("남은 고정비")).toBeVisible();
    expect(screen.getByText("−700,000원")).toBeInTheDocument();
  });

  it("shows refunds larger than spending as money back, not a double minus", async () => {
    renderOutlook({ spent: "-5000" });
    await screen.findByText("2,800,000원");
    expect(screen.getByText("+5,000원")).toBeInTheDocument();
    expect(screen.queryByText(/−-/)).toBeNull();
  });

  it("shows the shortfall instead of a daily amount", async () => {
    renderOutlook({ available: "-300000", daily: null });
    await screen.findByText("이번 달 이대로면 부족한 돈");
    expect(screen.getByText("300,000원")).toBeInTheDocument();
    expect(screen.queryByText(/^하루/)).toBeNull();
  });

  it("renders nothing without any income plan or record", async () => {
    const { container } = renderOutlook({ expected_income: "0", available: "0" });
    await waitFor(() => expect(fetchMonthOutlook).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });
});
