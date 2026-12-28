import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { currentYearMonth, shiftYearMonth } from "@/utils/date";
import { formatYearMonth } from "@/utils/format";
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

  it("지난달이 아직 남은 자동계산 목표는 그 달을 '이번 달'이 아니라 연월로 밝힌다", () => {
    const lastMonth = shiftYearMonth(currentYearMonth(), -1);
    renderCard(
      goal({
        monthly_targets: [
          { year_month: lastMonth, target_amount: "100000", achieved_amount: "40000", is_achieved: false, is_auto_computed: true },
        ],
      } as Partial<FinancialGoalOut>),
    );
    const label = formatYearMonth(lastMonth);
    expect(screen.getByText(`${label} 자동계산`)).toBeInTheDocument();
    expect(screen.getByText(new RegExp(`^${label} 자동계산: `))).toBeInTheDocument();
    expect(screen.queryByText(/이번 달 자동계산/)).toBeNull();
  });

  it("무지출 챌린지는 금액 대신 날 수를 보이고 진행 금액 입력이 없다", () => {
    renderCard(
      goal({
        kind: "challenge",
        challenge_metric: "no_spend_days",
        target_days: 10,
        current_days: 7,
        required_amount: "0",
        current_amount: "0",
        progress_pct: "70",
        monthly_targets: [],
        effective_status: "active",
        start_date: "2026-12-01",
      } as Partial<FinancialGoalOut>),
    );
    expect(screen.getByText("무지출 7일 / 목표 10일")).toBeInTheDocument();
    expect(screen.getByText("무지출 챌린지")).toBeInTheDocument();
    expect(screen.queryByText(/진행 금액/)).toBeNull();
    expect(screen.queryByText(/저축 0원/)).toBeNull();
  });

  it("보관한 목표는 수정·빠른 입력을 숨긴다(백엔드가 409로 막는다)", () => {
    renderCard(goal({ archived_at: "2026-10-01T09:00:00" }));
    expect(screen.queryByRole("button", { name: "수정" })).toBeNull();
    expect(screen.queryByText(/저축액 기록/)).toBeNull();
    expect(screen.getByRole("button", { name: "삭제" })).toBeInTheDocument();
  });
});
