import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

const loadedWithError = { data: { items: [] }, error: new Error("boom"), isError: true, isLoading: false, refetch: vi.fn() };
vi.mock("@/hooks/usePlanQueries", () => ({
  useCashflowPlan: () => loadedWithError,
  useSavingsProductsPlan: () => loadedWithError,
}));
vi.mock("@/components/common/MonthPicker", () => ({ default: () => <p>월 선택기</p> }));
vi.mock("@/components/financialPlan/CashflowPlanMonthView", () => ({ default: () => <p>이번 달 본문</p> }));

const { default: CashflowPlanTab } = await import("@/components/financialPlan/CashflowPlanTab");

// 데이터가 있는 채로 백그라운드 재조회만 실패했으면 본문을 그대로 두고, 본문 밖 월 선택기를 하나 더 띄우지 않는다.
describe("CashflowPlanTab — 재조회 실패", () => {
  it("keeps the month view and does not add a second month picker", () => {
    render(
      <MemoryRouter>
        <CashflowPlanTab view="monthly" />
      </MemoryRouter>,
    );
    expect(screen.getByText("이번 달 본문")).toBeInTheDocument();
    expect(screen.queryByText("월 선택기")).not.toBeInTheDocument();
  });
});
