import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import GoalListCard from "@/components/financialPlan/GoalListCard";
import type { FinancialGoalOut } from "@/types";

vi.mock("@/api/goals", () => ({ updateGoal: vi.fn(), updateGoalMonthlyTarget: vi.fn() }));

const goal = (g: Partial<FinancialGoalOut>) =>
  ({
    id: 7,
    kind: "goal",
    name: "여행",
    priority: 1,
    required_amount: "1000000",
    current_amount: "300000",
    progress_pct: "30",
    planned_monthly_amount: "100000",
    funding_sources: [],
    monthly_targets: [
      {
        year_month: "2026-09",
        target_amount: "100000",
        achieved_amount: "0",
        is_achieved: false,
        is_auto_computed: false,
      },
    ],
    achieved_on: null,
    archived_at: null,
    effective_status: null,
    target_date: "2026-12-31",
    suggested_monthly_amount: null,
    combined_members: [],
    ...g,
  }) as unknown as FinancialGoalOut;

function renderCard(g: FinancialGoalOut) {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <GoalListCard goal={g} meId={null} openedAt={new Date(2026, 8, 1)} onEdit={vi.fn()} onDelete={vi.fn()} onSaved={vi.fn()} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("GoalListCard", () => {
  it("진행 중인 목표는 수정 버튼과 이번 달 저축액 기록이 있다", () => {
    renderCard(goal({}));
    expect(screen.getByRole("button", { name: "수정" })).toBeInTheDocument();
    expect(screen.getAllByText(/저축액 기록|2026-09|9월/).length).toBeGreaterThan(0);
  });

  it("보관한 목표는 수정·빠른 입력을 숨긴다(백엔드가 409로 막는다)", () => {
    renderCard(goal({ archived_at: "2026-10-01T09:00:00" }));
    expect(screen.queryByRole("button", { name: "수정" })).toBeNull();
    expect(screen.queryByText(/저축액 기록/)).toBeNull();
    expect(screen.getByRole("button", { name: "삭제" })).toBeInTheDocument();
  });
});
