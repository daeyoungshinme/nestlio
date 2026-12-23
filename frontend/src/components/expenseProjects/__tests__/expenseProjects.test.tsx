import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ExpenseProjectDetailOut, TransactionOut } from "@/types";
import { itemCountLabel, projectBudgetView, projectOwnerRows } from "@/utils/expenseProjects";

const api = vi.hoisted(() => ({
  fetchExpenseProject: vi.fn(),
  fetchExpenseProjects: vi.fn(),
  assignExpenseProject: vi.fn(),
  updateExpenseProject: vi.fn(),
  createExpenseProject: vi.fn(),
  archiveExpenseProject: vi.fn(),
  unarchiveExpenseProject: vi.fn(),
  deleteExpenseProject: vi.fn(),
}));
const fetchTransactions = vi.hoisted(() => vi.fn());
vi.mock("@/api/expenseProjects", () => api);
vi.mock("@/api/transactions", () => ({
  fetchTransactions,
  createTransaction: vi.fn(),
  updateTransaction: vi.fn(),
  deleteTransaction: vi.fn(),
  restoreDeletedTransaction: vi.fn(),
}));
vi.mock("@/api/categories", () => ({ fetchCategories: vi.fn(async () => []) }));
vi.mock("@/api/accounts", () => ({ fetchAccounts: vi.fn(async () => []) }));
vi.mock("@/api/savingsProducts", () => ({ fetchSavingsProducts: vi.fn(async () => []) }));
vi.mock("@/api/users", () => ({ fetchUsers: vi.fn(async () => []), fetchMe: vi.fn() }));

const { default: ExpenseProjectDetailPage } = await import("@/pages/ExpenseProjectDetailPage");
const { default: ExpenseProjectsPage } = await import("@/pages/ExpenseProjectsPage");
const { default: ProjectAssignModal } = await import("@/components/expenseProjects/ProjectAssignModal");
const { default: ProjectFormModal } = await import("@/components/expenseProjects/ProjectFormModal");

const tx = (id: number, extra: Partial<TransactionOut> = {}) =>
  ({
    id,
    type: "expense",
    amount: "1000",
    transaction_date: "2026-07-05",
    description: `거래${id}`,
    category: { id: 1, name: "경조사", is_savings: false },
    owner_user_id: null,
    ...extra,
  }) as TransactionOut;

const hallRef = { id: 10, name: "예식장", project_id: 1, project_name: "결혼 준비" };
const project: ExpenseProjectDetailOut = {
  id: 1,
  name: "결혼 준비",
  is_active: true,
  total_budget: "3000",
  total_spent: "5000",
  transaction_count: 1,
  has_transactions: true,
  items: [
    { id: 10, name: "예식장", budget_amount: "3000", spent: "5000", transaction_count: 1, has_transactions: true },
    { id: 11, name: "신혼여행", budget_amount: "0", spent: "0", transaction_count: 0, has_transactions: false },
  ],
  owners: [{ owner_user_id: null, display_name: "공통", amount: "5000" }],
  transactions: [tx(1, { amount: "5000", expense_project_item: hallRef })],
};

const client = () => new QueryClient({ defaultOptions: { queries: { retry: false } } });

beforeEach(() => {
  vi.clearAllMocks();
});

describe("지출 묶음 계산", () => {
  it("예산이 없으면 막대를 그리지 않고, 넘으면 초과로 본다", () => {
    expect(projectBudgetView("100", "0")).toBeNull();
    expect(projectBudgetView("100", "100")).toMatchObject({ over: false, remaining: 0, pct: 100 });
    expect(projectBudgetView("150", "100")).toMatchObject({ over: true, remaining: -50, status: "critical" });
    expect(projectBudgetView("-20", "100")).toMatchObject({ over: false, pct: 0 }); // 환불만 있으면 0%
  });

  it("사람별 합계는 나 → 배우자 → 공통 순", () => {
    const rows = projectOwnerRows(
      [
        { owner_user_id: "spouse", display_name: "지은", amount: "1" },
        { owner_user_id: "me", display_name: "대영", amount: "2" },
        { owner_user_id: null, display_name: "공통", amount: "3" },
      ],
      "me",
    );
    expect(rows.map((r) => r.label)).toEqual(["나", "지은", "공통"]);
  });
});

const renderRoute = (path: string) =>
  render(
    <QueryClientProvider client={client()}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/expense-projects" element={<ExpenseProjectsPage />} />
          <Route path="/expense-projects/:id" element={<ExpenseProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

describe("ExpenseProjectsPage", () => {
  it("묶음이 없으면 빈 상태를 보여준다", async () => {
    api.fetchExpenseProjects.mockResolvedValue([]);
    renderRoute("/expense-projects");
    expect(await screen.findByText("진행 중인 지출 묶음이 없어요")).toBeInTheDocument();
    expect(screen.queryByText(/보관함/)).not.toBeInTheDocument();
  });

  it("보관한 묶음은 접힌 보관함에 둔다", async () => {
    api.fetchExpenseProjects.mockResolvedValue([project, { ...project, id: 2, name: "지난 이사", is_active: false }]);
    renderRoute("/expense-projects");
    expect(await screen.findByRole("link", { name: /결혼 준비/ })).toHaveAttribute("href", "/expense-projects/1");
    expect(screen.queryByText("지난 이사")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /보관함 1개/ }));
    expect(screen.getByRole("link", { name: /지난 이사/ })).toBeInTheDocument();
  });
});

describe("ExpenseProjectDetailPage", () => {
  it("없는 묶음이면 오류 대신 목록으로 가는 안내를 보여준다", async () => {
    api.fetchExpenseProject.mockRejectedValue({ isAxiosError: true, response: { status: 404, data: {} } });
    renderRoute("/expense-projects/99");
    expect(await screen.findByText("지출 묶음을 찾을 수 없어요")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "지출 묶음 목록으로" })).toHaveAttribute("href", "/expense-projects");
  });

  it("숫자가 아닌 주소는 조회하지 않고, 404가 아닌 실패는 오류로 남긴다", async () => {
    const { unmount } = renderRoute("/expense-projects/abc");
    expect(screen.getByText("지출 묶음을 찾을 수 없어요")).toBeInTheDocument();
    expect(api.fetchExpenseProject).not.toHaveBeenCalled();
    unmount();

    api.fetchExpenseProject.mockRejectedValue({ isAxiosError: true, response: { status: 500, data: {} } });
    renderRoute("/expense-projects/1");
    expect(await screen.findByText("지출 묶음을 불러오지 못했어요.")).toBeInTheDocument();
  });

  it("총액·초과 금액과 항목별 거래를 보여준다", async () => {
    api.fetchExpenseProject.mockResolvedValue(project);
    renderRoute("/expense-projects/1");
    const hall = await screen.findByRole("region", { name: "예식장" });
    expect(within(hall).getByText("2,000원 초과")).toBeInTheDocument();
    expect(screen.queryByText("거래1")).not.toBeInTheDocument();
    fireEvent.click(within(hall).getByRole("button", { name: /예식장/ }));
    expect(within(hall).getByText("거래1")).toBeInTheDocument();
    // 거래가 있어도 누를 수 있다 — 누르면 막힌 이유를 알린다(ExpenseProjectDetailPage.test).
    expect(screen.getByRole("button", { name: "묶음 삭제" })).toBeEnabled();
  });
});

describe("ProjectAssignModal", () => {
  const renderModal = () =>
    render(
      <QueryClientProvider client={client()}>
        <ProjectAssignModal project={project} onClose={vi.fn()} />
      </QueryClientProvider>,
    );

  it("저축·이미 묶은 거래를 빼고 보이며, 고른 거래를 항목에 묶는다", async () => {
    fetchTransactions.mockResolvedValue({
      items: [
        tx(1),
        tx(2),
        tx(3, { expense_project_item: hallRef }),
        tx(4, { category: { id: 2, name: "저축", is_savings: true } as TransactionOut["category"] }),
      ],
    });
    api.assignExpenseProject.mockResolvedValue({ updated: 1 });
    renderModal();

    fireEvent.click(await screen.findByRole("checkbox", { name: /거래1/ }));
    expect(screen.queryByText("거래3")).not.toBeInTheDocument();
    expect(screen.queryByText("거래4")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "적용" })).toBeDisabled();
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "11" } });
    fireEvent.click(screen.getByRole("button", { name: "적용" }));
    await waitFor(() =>
      expect(api.assignExpenseProject.mock.calls[0]?.[0]).toEqual({ transaction_ids: [1], item_id: 11 }),
    );
  });

  it("이미 묶은 거래를 골라 풀고, 다시 숨긴 선택은 적용하지 않는다", async () => {
    fetchTransactions.mockResolvedValue({ items: [tx(3, { expense_project_item: hallRef }), tx(5)] });
    api.assignExpenseProject.mockResolvedValue({ updated: 1 });
    renderModal();
    await screen.findByText("거래5");
    const showLinked = screen.getByRole("checkbox", { name: "이미 묶은 거래도 보기" });
    fireEvent.click(showLinked);
    fireEvent.click(screen.getByRole("checkbox", { name: /거래3/ }));
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "release" } });
    fireEvent.click(showLinked);
    expect(screen.getByRole("button", { name: "적용" })).toBeDisabled();
    fireEvent.click(showLinked);
    fireEvent.click(screen.getByRole("button", { name: "적용" }));
    await waitFor(() =>
      expect(api.assignExpenseProject.mock.calls[0]?.[0]).toEqual({ transaction_ids: [3], item_id: null }),
    );
  });
});

describe("ProjectFormModal", () => {
  it("결혼 준비 프리셋을 채워 저장한다", () => {
    const onSubmit = vi.fn();
    render(<ProjectFormModal submitting={false} onSubmit={onSubmit} onClose={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "결혼 준비 항목으로 채우기" }));
    fireEvent.change(screen.getByLabelText("항목 1 예산"), { target: { value: "5,000,000" } });
    fireEvent.click(screen.getByRole("button", { name: "저장" }));
    const payload = onSubmit.mock.calls[0][0];
    expect(payload.name).toBe("결혼 준비");
    expect(payload.items).toHaveLength(6);
    expect(payload.items[0]).toEqual({ id: null, name: "예식장", budget_amount: "5000000" });
  });

  it("거래가 묶인 항목은 지울 수 없고, 이름이 겹치면 저장하지 않는다", () => {
    const onSubmit = vi.fn();
    render(<ProjectFormModal project={project} submitting={false} onSubmit={onSubmit} onClose={vi.fn()} />);
    expect(screen.getByRole("button", { name: "항목 1 삭제" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "항목 2 삭제" })).toBeEnabled();
    fireEvent.change(screen.getByLabelText("항목 2 이름"), { target: { value: "예식장" } });
    fireEvent.click(screen.getByRole("button", { name: "저장" }));
    expect(screen.getByRole("alert")).toHaveTextContent("같은 이름");
    expect(onSubmit).not.toHaveBeenCalled();
  });
});

describe("itemCountLabel", () => {
  it("환불만 묶인 항목은 0건 대신 환불만", () => {
    expect(itemCountLabel({ transaction_count: 0, has_transactions: true })).toBe("환불만");
    expect(itemCountLabel({ transaction_count: 0, has_transactions: false })).toBe("0건");
    expect(itemCountLabel({ transaction_count: 2, has_transactions: true })).toBe("2건");
  });
});
