import { render, screen, fireEvent } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import HomeGoalHero from "@/components/home/HomeGoalHero";
import { goal as makeGoal } from "@/test/fixtures";
import type { FinancialGoalOut } from "@/types";

function renderHero(goalsStatus: "loading" | "error" | "ready", onRetryGoals = vi.fn(), goal: FinancialGoalOut | null = null) {
  render(
    <MemoryRouter>
      <HomeGoalHero
        goal={goal}
        goalsStatus={goalsStatus}
        onRetryGoals={onRetryGoals}
        streakMonths={0}
        paceMessage={null}
        netWorth={null}
        couplePhotoUrl={null}
        partnerCheer={null}
        savingsTrend={[]}
        contribution={null}
      />
    </MemoryRouter>,
  );
  return onRetryGoals;
}

// 전에는 목표 목록(bootstrap)을 불러오는 중이거나 실패해도 "아직 목표가 없어요"가 떠서 목표가 사라진 것처럼 보였다.
describe("HomeGoalHero goal list state", () => {
  it("shows a skeleton, not the empty state, while goals are loading", () => {
    renderHero("loading");
    expect(screen.getByRole("status", { name: "로딩 중" })).toBeInTheDocument();
    expect(screen.queryByText("아직 목표가 없어요")).not.toBeInTheDocument();
  });

  it("shows a retryable error, not the empty state, when goals fail", () => {
    const onRetry = renderHero("error");
    expect(screen.queryByText("아직 목표가 없어요")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "다시 시도" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it("shows the empty state only once goals have loaded", () => {
    renderHero("ready");
    expect(screen.getByText("아직 목표가 없어요")).toBeInTheDocument();
  });
});

describe("HomeGoalHero challenge as the top goal", () => {
  it("지출 상한 챌린지는 모은 돈이 아니라 쓴 돈·상한·남은 여유로 보인다", () => {
    renderHero(
      "ready",
      vi.fn(),
      makeGoal({
        kind: "challenge",
        challenge_metric: "category_cap",
        name: "외식 줄이기",
        required_amount: "300000",
        current_amount: "240000",
        remaining_amount: "60000",
        progress_pct: "80",
        effective_status: "active",
      }),
    );
    expect(screen.getByText("쓴 돈 24만원 / 상한 30만원 · 남은 여유 6만원")).toBeInTheDocument();
  });

  it("무지출 챌린지는 날 수로 보인다", () => {
    renderHero(
      "ready",
      vi.fn(),
      makeGoal({ kind: "challenge", challenge_metric: "no_spend_days", current_days: 3, target_days: 10, effective_status: "active" }),
    );
    expect(screen.getByText("무지출 3일 / 목표 10일")).toBeInTheDocument();
  });
});
