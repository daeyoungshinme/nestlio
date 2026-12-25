import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiWrites, mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import type { MonthCloseOut, MonthCloseStepOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);
const toast = vi.hoisted(() => vi.fn());
vi.mock("@/utils/toast", () => ({ toast: (...args: unknown[]) => toast(...args) }));

const { default: MonthClosePage } = await import("@/pages/MonthClosePage");

const step = (key: MonthCloseStepOut["key"], overrides: Partial<MonthCloseStepOut> = {}): MonthCloseStepOut => ({
  key,
  status: "done",
  count: 0,
  amount: null,
  action: null,
  ...overrides,
});

function close(steps: MonthCloseStepOut[], yearMonth = "2026-11"): MonthCloseOut {
  return {
    year_month: yearMonth,
    next_year_month: "2026-12",
    steps,
    remaining: steps.filter((s) => s.status === "todo").length,
  };
}

describe("MonthClosePage", () => {
  beforeEach(() => {
    resetApiMock();
  });

  it("남은 단계마다 할 일과 바로 가는 버튼·링크를 보인다", async () => {
    mockApi({
      "GET /dashboard/month-close": close([
        step("estimated", { status: "todo", count: 2 }),
        step("duplicates", { status: "todo", count: 1 }),
        step("balances", { status: "todo", count: 3 }),
        step("settlement", { status: "todo", count: 1, amount: "125000" }),
        step("next_plan", { status: "todo", action: "copy_previous_month" }),
      ]),
    });
    renderPage(<MonthClosePage />, { route: "/month-close?month=2026-11" });

    expect(await screen.findByText("2026년 11월을 닫기 전에 5가지가 남았어요. 위에서부터 차례로 보면 돼요.")).toBeInTheDocument();
    expect(screen.getByText("2건의 실제 금액을 확인해요.")).toBeInTheDocument();
    expect(screen.getByText("11월 내역 중 1쌍이 겹쳐 보여요.")).toBeInTheDocument();
    expect(screen.getByText("통장 3개를 11월 들어 실제 잔액과 맞추지 않았어요.")).toBeInTheDocument();
    expect(screen.getByText("125,000원 보낼 정산이 남았어요.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "정산 보기" })).toHaveAttribute("href", "/transactions?settlement=2026-11");
    expect(screen.getByRole("button", { name: "확인하기" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "살펴보기" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "잔액 맞추기" })).toBeInTheDocument();
  });

  it("이번 달 계획을 다음 달로 옮긴다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /dashboard/month-close": close([step("next_plan", { status: "todo", action: "copy_previous_month" })]),
      "POST /cashflow-plan/copy-previous-month": { copied: 4 },
    });
    renderPage(<MonthClosePage />, { route: "/month-close?month=2026-11" });

    await user.click(await screen.findByRole("button", { name: "11월 계획 옮기기" }));
    await user.click(screen.getByRole("button", { name: "옮기기" }));

    await waitFor(() => expect(toast).toHaveBeenCalledWith("12월 계획에 4건을 옮겼어요.", "success"));
    expect(apiWrites).toContainEqual(
      expect.objectContaining({ url: "/cashflow-plan/copy-previous-month", data: { year_month: "2026-12" } }),
    );
  });

  it("이듬해가 비었으면 새해 계획으로, 두 사람이 아니면 정산은 해당 없음", async () => {
    mockApi({
      "GET /dashboard/month-close": close([
        step("settlement", { status: "skip" }),
        step("next_plan", { status: "todo", action: "new_year_wizard" }),
      ]),
    });
    renderPage(<MonthClosePage />, { route: "/month-close?month=2026-11" });

    expect(await screen.findByRole("link", { name: "새해 계획 세우기" })).toHaveAttribute("href", "/plan?view=연간&year=2026");
    expect(screen.getByText("두 사람이 함께 쓸 때만 정산해요.")).toBeInTheDocument();
    expect(screen.getByLabelText("해당 없음")).toBeInTheDocument();
  });

  it("모두 끝냈으면 마쳤다고 알린다", async () => {
    mockApi({
      "GET /dashboard/month-close": close([step("estimated"), step("duplicates"), step("balances"), step("next_plan")]),
    });
    renderPage(<MonthClosePage />, { route: "/month-close?month=2026-11" });

    expect(await screen.findByText("2026년 11월 정리를 마쳤어요.")).toBeInTheDocument();
    expect(screen.getByText("모두 실제 금액으로 적혀 있어요.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "계획 보기" })).toHaveAttribute("href", expect.stringContaining("month=2026-12"));
  });
});
