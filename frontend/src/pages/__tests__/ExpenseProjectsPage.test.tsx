import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { httpError, mockApi, resetApiMock } from "@/test/apiMock";
import { REFERENCE_ROUTES } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import type { ExpenseProjectOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const { default: ExpenseProjectsPage } = await import("@/pages/ExpenseProjectsPage");

function project(overrides: Partial<ExpenseProjectOut>): ExpenseProjectOut {
  return {
    id: 1,
    name: "결혼 준비",
    is_active: true,
    total_budget: "30000000",
    total_spent: "12000000",
    transaction_count: 4,
    has_transactions: true,
    items: [{ id: 1, name: "예식장", budget_amount: "20000000", spent: "12000000", transaction_count: 4, has_transactions: true }],
    ...overrides,
  };
}

describe("ExpenseProjectsPage", () => {
  beforeEach(() => {
    resetApiMock();
    mockApi({ ...REFERENCE_ROUTES });
  });

  it("진행 중인 묶음을 보여 주고 보관한 묶음은 보관함에 접는다", async () => {
    mockApi({ "GET /expense-projects": [project({}), project({ id: 2, name: "신혼여행", is_active: false })] });
    renderPage(<ExpenseProjectsPage />, { route: "/expense-projects" });

    const card = await screen.findByRole("link", { name: /결혼 준비/ });
    expect(card).toHaveAttribute("href", "/expense-projects/1");
    expect(within(card).getByText("항목 1개 · 거래 4건")).toBeInTheDocument();
    expect(screen.getByText("보관함 1개")).toBeInTheDocument();
    expect(screen.queryByText("신혼여행")).not.toBeInTheDocument();
  });

  it("묶음이 없으면 빈 상태를 보이고 새 묶음 폼을 연다", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /expense-projects": [] });
    renderPage(<ExpenseProjectsPage />, { route: "/expense-projects" });

    expect(await screen.findByText("진행 중인 지출 묶음이 없어요")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "새 묶음" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("묶음을 못 불러오면 에러 상태를 보인다", async () => {
    mockApi({ "GET /expense-projects": httpError(500, "묶음 서버 오류") });
    renderPage(<ExpenseProjectsPage />, { route: "/expense-projects" });

    expect(await screen.findByText("묶음 서버 오류")).toBeInTheDocument();
    expect(screen.queryByText("진행 중인 지출 묶음이 없어요")).not.toBeInTheDocument();
  });
});
