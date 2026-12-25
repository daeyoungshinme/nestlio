import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { SETTINGS } from "@/test/fixtures";
import type { HomeCardId } from "@/types";

const useDashboardBootstrap = vi.fn();
const loadedList = { data: [], error: null, isError: false, isLoading: false, refetch: vi.fn() };

vi.mock("@/api/dashboard", () => ({
  fetchDashboard: () =>
    Promise.resolve({
      insights: [],
      trend: [],
      owner_totals: [],
      owner_overspend_highlights: [],
      investable_surplus: "0",
      surplus_allocation: null,
      savings_streak_months: 0,
    }),
}));
vi.mock("@/hooks/useReferenceData", () => ({
  useCards: () => ({ data: undefined }),
  useDashboardBootstrap: (...args: unknown[]) => useDashboardBootstrap(...args),
  useCategories: () => loadedList,
  useAccounts: () => loadedList,
  useMe: () => ({ data: undefined }),
}));
vi.mock("@/hooks/usePlanQueries", () => ({
  useCashflowPlan: () => ({ data: undefined }),
  useSavingsProductsPlan: () => ({ data: undefined }),
}));
vi.mock("@/hooks/useNotifications", () => ({ useNotifications: () => ({ data: [] }) }));
vi.mock("@/hooks/useInvalidateTransactionRelated", () => ({
  useCreateTransaction: () => ({ isPending: false, mutate: vi.fn() }),
}));
vi.mock("@/stores/authStore", () => ({
  useAuthStore: (select: (state: { userId: string }) => unknown) => select({ userId: "me" }),
}));

// 카드마다 이름만 그려 숨김 목록대로 빠지는지 본다(카드 자체의 쿼리는 이 테스트의 관심사가 아니다).
const stub = (name: string) => ({ default: () => <p>{name}</p> });
vi.mock("@/components/home/CoachingInsights", () => stub("코칭"));
vi.mock("@/components/review/SavingsReviewLinkCard", () => stub("바로가기"));
vi.mock("@/components/home/HomeGoalHero", () => stub("대표 목표"));
vi.mock("@/components/home/HomeLowBalanceCard", () => stub("잔액 부족"));
vi.mock("@/components/home/HomeSettlementCard", () => stub("정산"));
vi.mock("@/components/home/HomeMaturityCard", () => stub("만기"));
vi.mock("@/components/home/HomeCardTargetCard", () => stub("카드 실적"));
vi.mock("@/components/home/HomeUpcomingExpenseCard", () => stub("큰 지출"));
vi.mock("@/components/home/HomeMonthCloseCard", () => stub("월말 정리"));
vi.mock("@/components/home/MonthFlowCard", () => stub("이번 달 흐름"));
vi.mock("@/components/home/AllowanceCard", () => stub("용돈"));
vi.mock("@/components/dashboard/MonthlyRetrospectiveCard", () => stub("회고"));
vi.mock("@/components/dashboard/TodayScheduleCard", () => stub("오늘 일정"));
vi.mock("@/components/dashboard/TodoCard", () => stub("할일"));
vi.mock("@/components/common/QuickAddFab", () => ({ default: () => null }));

const { default: DashboardPage } = await import("@/pages/DashboardPage");

function renderHome(hidden: HomeCardId[]) {
  useDashboardBootstrap.mockReturnValue({
    ...loadedList,
    data: { settings: { ...SETTINGS, home_hidden_cards: hidden }, goals: [], savings_products: [], users: [] },
  });
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("DashboardPage 숨긴 홈 카드", () => {
  it("숨긴 카드는 그리지 않고, 대표 목표·이번 달 흐름은 늘 그린다", async () => {
    renderHome(["coaching", "todos", "settlement", "allowance", "month_close"]);

    expect(await screen.findByText("대표 목표")).toBeInTheDocument();
    expect(screen.getByText("이번 달 흐름")).toBeInTheDocument();
    expect(screen.getByText("오늘 일정")).toBeInTheDocument();
    expect(screen.getByText("잔액 부족")).toBeInTheDocument();
    for (const name of ["코칭", "할일", "정산", "용돈", "월말 정리"]) {
      expect(screen.queryByText(name)).not.toBeInTheDocument();
    }
  });

  it("숨김 칸이 없는 구 캐시면 모두 그린다", async () => {
    const { home_hidden_cards: _omit, ...legacy } = SETTINGS;
    useDashboardBootstrap.mockReturnValue({
      ...loadedList,
      data: { settings: legacy, goals: [], savings_products: [], users: [] },
    });
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter>
          <DashboardPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByText("코칭")).toBeInTheDocument();
    expect(screen.getByText("할일")).toBeInTheDocument();
  });
});
