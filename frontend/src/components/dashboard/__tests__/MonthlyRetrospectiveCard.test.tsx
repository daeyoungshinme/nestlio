import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import MonthlyRetrospectiveCard from "@/components/dashboard/MonthlyRetrospectiveCard";
import { fetchMonthlyRetrospective } from "@/api/dashboard";
import type { MonthlyRetrospectiveOut } from "@/types";

vi.mock("@/api/dashboard", () => ({ fetchMonthlyRetrospective: vi.fn() }));

const section = (planned: string, actual: string, pct: number | null) => ({
  planned,
  actual,
  pct,
  status: null,
  suggested_amount: null,
});

const base: MonthlyRetrospectiveOut = {
  year_month: "2026-09",
  start: "2026-09-01",
  end: "2026-09-30",
  totals: { income: "3000000", expense: "1300000", savings: "500000", fixed: "800000", variable: "500000", irregular: "0" },
  owner_totals: [],
  top_categories: [],
  insights: [],
  plan_summary: {
    income: section("3000000", "3000000", 100),
    fixed: section("800000", "800000", 100),
    variable: section("400000", "500000", 125),
    irregular: section("0", "0", null),
    expense_total: "1200000",
    available: "1800000",
  },
  overspent_categories: [
    {
      category_id: 7,
      name: "식비",
      type: "variable",
      color: "#000000",
      budget: "300000",
      actual: "420000",
      pct: 140,
      status: "critical",
      suggested_amount: null,
      planned_budget: "300000",
      carried: null,
    },
  ],
} as MonthlyRetrospectiveOut;

function renderCard(data: MonthlyRetrospectiveOut) {
  vi.mocked(fetchMonthlyRetrospective).mockResolvedValue(data);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <MonthlyRetrospectiveCard yearMonth="2026-11" />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("MonthlyRetrospectiveCard", () => {
  it("펼치면 계획 대비 실적과 다음 행동 링크(계획·넘친 카테고리·절감 점검)를 보여준다", async () => {
    renderCard(base);
    fireEvent.click(await screen.findByRole("button", { name: /회고/ }));

    expect(screen.getByText("계획 대비 실적")).toBeInTheDocument();
    expect(screen.getByText(/\(125%\)/)).toBeInTheDocument();
    expect(screen.queryByText("비정기")).toBeNull(); // 계획이 없던 섹션은 생략
    expect(screen.getByText(/식비 예산보다 120,000원 더 썼어요/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "식비 지출 보기" })).toHaveAttribute(
      "href",
      "/transactions?category=7&month=2026-09",
    );
    expect(screen.getByRole("link", { name: "이번 달 계획 다듬기" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "절감 점검 보기" })).toHaveAttribute("href", "/review");
  });

  it("옛 캐시처럼 계획 필드가 없어도 깨지지 않는다", async () => {
    const { plan_summary: _p, overspent_categories: _o, ...old } = base;
    renderCard(old as MonthlyRetrospectiveOut);
    fireEvent.click(await screen.findByRole("button", { name: /회고/ }));

    expect(screen.queryByText("계획 대비 실적")).toBeNull();
    expect(screen.getByRole("link", { name: "절감 점검 보기" })).toBeInTheDocument();
  });
});
