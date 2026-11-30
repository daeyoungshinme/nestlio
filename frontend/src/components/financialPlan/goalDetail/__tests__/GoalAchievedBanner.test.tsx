import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import GoalAchievedBanner from "@/components/financialPlan/goalDetail/GoalAchievedBanner";
import { archiveGoal } from "@/api/goals";
import type { FinancialGoalOut } from "@/types";

vi.mock("@/api/goals", () => ({ archiveGoal: vi.fn().mockResolvedValue({}), unarchiveGoal: vi.fn().mockResolvedValue({}) }));

const goal = (g: Partial<FinancialGoalOut>) =>
  ({
    id: 3,
    kind: "goal",
    name: "여행",
    required_amount: "1000000",
    current_amount: "1000000",
    progress_pct: "100",
    funding_sources: [{ type: "savings_product", id: 1 }],
    achieved_on: "2026-08-02",
    archived_at: null,
    effective_status: null,
    target_date: null,
    suggested_monthly_amount: null,
    ...g,
  }) as FinancialGoalOut;

function renderBanner(g: FinancialGoalOut) {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <GoalAchievedBanner goal={g} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("GoalAchievedBanner", () => {
  it("달성한 목표는 축하하고, 연결이 있으면 확인 모달에서 연결 풀기 여부를 고른 뒤 보관한다", async () => {
    renderBanner(goal({}));
    expect(screen.getByText(/목표를 이뤘어요/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "다음 목표 만들기" })).toHaveAttribute("href", "/goals?new=goal");

    fireEvent.click(screen.getByRole("button", { name: "보관하기" }));
    expect(archiveGoal).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("보관을 해제해도 연결은 되살아나지 않아요");
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(within(dialog).getByRole("button", { name: "보관하기" }));
    await waitFor(() => expect(archiveGoal).toHaveBeenCalledWith(3, { release_funding: false }));
  });

  it("연결이 없으면 확인 없이 바로 보관한다", async () => {
    vi.mocked(archiveGoal).mockClear();
    renderBanner(goal({ funding_sources: [] }));
    fireEvent.click(screen.getByRole("button", { name: "보관하기" }));
    await waitFor(() => expect(archiveGoal).toHaveBeenCalledWith(3, { release_funding: false }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("순자산 목표는 한 번 닿았던 달성일이 있어도 지금 진행률이 모자라면 축하하지 않는다", () => {
    const { container } = renderBanner(goal({ kind: "net_worth", progress_pct: "80", current_amount: "800000" }));
    expect(container).toBeEmptyDOMElement();
  });

  it("순자산 목표는 보관 대신 금액 올리기 안내, 보관한 목표는 해제 버튼, 진행 중이면 안 그린다", () => {
    const { unmount } = renderBanner(goal({ kind: "net_worth" }));
    expect(screen.queryByRole("button", { name: /보관/ })).toBeNull();
    expect(screen.getByRole("link", { name: "목표 목록에서 금액 올리기" })).toBeInTheDocument();
    unmount();

    const second = renderBanner(goal({ archived_at: "2026-08-05T09:00:00" }));
    expect(screen.getByRole("button", { name: "보관 해제" })).toBeInTheDocument();
    second.unmount();

    const { container } = renderBanner(goal({ achieved_on: null, current_amount: "10", progress_pct: "1" }));
    expect(container).toBeEmptyDOMElement();
  });
});
