import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import WeekBudgetLine from "@/components/home/WeekBudgetLine";
import { mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import type { WeekBudgetOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const WEEK: WeekBudgetOut = {
  basis: "plan",
  week_start: "2026-12-28",
  week_end: "2026-12-31",
  month_budget: "900000",
  budget: "210000",
  spent: "60000",
  left: "150000",
  days_left: 3,
  daily_left: "50000",
};

afterEach(() => resetApiMock());

describe("WeekBudgetLine", () => {
  it("이번 주 남은 생활비와 하루 금액을 이번 달 가계부 링크로 보인다", async () => {
    mockApi({ "GET /dashboard/week-budget": WEEK });
    renderPage(<WeekBudgetLine today="2026-12-29" />);

    const link = await screen.findByRole("link", { name: "이번 주 생활비 15만원 남음 · 하루 5만원" });
    expect(link).toHaveAttribute("href", "/transactions?month=2026-12");
  });

  it("평균 기준이면 그렇다고 덧붙이고, 넘었으면 넘은 금액을 말한다", async () => {
    mockApi({ "GET /dashboard/week-budget": { ...WEEK, basis: "average", left: "-40000", daily_left: null } });
    renderPage(<WeekBudgetLine today="2026-12-29" />);

    expect(await screen.findByText("이번 주 생활비 4만원 넘음")).toBeInTheDocument();
    expect(screen.getByText("(지난 3개월 평균)")).toBeInTheDocument();
  });

  it("변동비 예산이 없으면(null) 그리지 않는다", async () => {
    mockApi({ "GET /dashboard/week-budget": null });
    const { container } = renderPage(<WeekBudgetLine today="2026-12-29" />);
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(container).toBeEmptyDOMElement();
  });
});
