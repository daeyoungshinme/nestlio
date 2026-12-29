import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import TransactionForm from "@/components/transactions/TransactionForm";
import type { TransactionFormValues } from "@/components/transactions/useTransactionForm";
import { loadLastCurrency, loadLastRate, saveLastCurrency, saveLastRate } from "@/utils/foreignCurrency";
import type { CategoryOut, TransactionCreateIn } from "@/types";

vi.mock("@/api/transactions", () => ({
  fetchRecentTransactions: vi.fn().mockResolvedValue([]),
  fetchCategorySuggestion: vi.fn().mockResolvedValue(null),
  fetchMemoSuggestions: vi.fn().mockResolvedValue([]),
}));
vi.mock("@/api/cashflowPlan", () => ({ fetchCashflowPlan: vi.fn().mockResolvedValue({ items: [], category_budgets: [] }) }));
vi.mock("@/api/dashboard", () => ({
  fetchAllowanceStatus: vi.fn().mockResolvedValue([]),
  fetchWeekBudget: vi.fn().mockResolvedValue(null),
}));
vi.mock("@/api/expenseProjects", () => ({ fetchExpenseProjects: vi.fn().mockResolvedValue([]) }));
vi.mock("@/api/loans", () => ({ fetchLoans: vi.fn().mockResolvedValue([]) }));
vi.mock("@/api/cards", () => ({ fetchCards: vi.fn().mockResolvedValue([]) }));

const categories = [
  { id: 1, name: "식비", kind: "expense", type: "variable", color: "#000", is_active: true, sort_order: 0 },
  { id: 3, name: "급여", kind: "income", type: "fixed", color: "#000", is_active: true, sort_order: 2 },
] as CategoryOut[];

function renderForm({
  onSubmit = vi.fn<(payload: TransactionCreateIn) => unknown>(),
  initialValues,
  isNew = true,
}: {
  onSubmit?: Mock<(payload: TransactionCreateIn) => unknown>;
  initialValues?: Partial<TransactionFormValues>;
  isNew?: boolean;
} = {}) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <TransactionForm
        categories={categories}
        accounts={[]}
        savingsProducts={[]}
        users={[]}
        submitLabel="저장"
        onSubmit={onSubmit}
        initialValues={initialValues}
        isNew={isNew}
      />
    </QueryClientProvider>,
  );
  return onSubmit;
}

function openForeign() {
  fireEvent.click(screen.getByRole("button", { name: /상세 입력/ }));
  fireEvent.click(screen.getByRole("checkbox", { name: "외화로 냈어요" }));
}

beforeEach(() => window.localStorage.clear());

describe("TransactionForm foreign currency", () => {
  it("fills the won amount from foreign amount × rate and sends both foreign fields", async () => {
    const onSubmit = renderForm({ onSubmit: vi.fn<(payload: TransactionCreateIn) => unknown>().mockResolvedValue({}) });
    fireEvent.click(screen.getByRole("button", { name: "식비" }));
    openForeign();
    fireEvent.change(screen.getByLabelText("통화"), { target: { value: "JPY" } });
    fireEvent.change(screen.getByLabelText("외화 금액"), { target: { value: "3,000" } });
    fireEvent.change(screen.getByLabelText("환율(원)"), { target: { value: "9.153" } });

    // 3000 × 9.153 = 27459원(원 단위 반올림)
    expect(screen.getByLabelText(/^금액/)).toHaveValue("27,459");
    fireEvent.click(screen.getByRole("button", { name: "저장" }));
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ amount: "27459", foreign_currency: "JPY", foreign_amount: "3000" }),
    );
    // 저장이 성공하면 통화와 그 환율을 기억한다
    await waitFor(() => expect(loadLastRate("JPY")).toBe("9.153"));
    expect(loadLastCurrency()).toBe("JPY");
  });

  it("starts with the last currency and its remembered rate", () => {
    saveLastCurrency("USD");
    saveLastRate("USD", "1400");
    renderForm();
    openForeign();
    expect(screen.getByLabelText("통화")).toHaveValue("USD");
    expect(screen.getByLabelText("환율(원)")).toHaveValue("1400");
    fireEvent.change(screen.getByLabelText("외화 금액"), { target: { value: "12.5" } });
    expect(screen.getByLabelText(/^금액/)).toHaveValue("17,500");
  });

  it("does not remember the rate when saving fails", async () => {
    renderForm({ onSubmit: vi.fn<(payload: TransactionCreateIn) => unknown>().mockRejectedValue(new Error("x")) });
    fireEvent.click(screen.getByRole("button", { name: "식비" }));
    openForeign();
    fireEvent.change(screen.getByLabelText("외화 금액"), { target: { value: "10" } });
    fireEvent.change(screen.getByLabelText("환율(원)"), { target: { value: "1390" } });
    fireEvent.click(screen.getByRole("button", { name: "저장" }));
    await Promise.resolve();
    expect(loadLastRate("USD")).toBe("");
  });

  it("sends both foreign fields as null when the box is off or the foreign amount is empty", () => {
    const onSubmit = renderForm();
    fireEvent.change(screen.getByLabelText(/^금액/), { target: { value: "5000" } });
    fireEvent.click(screen.getByRole("button", { name: "식비" }));
    openForeign(); // 켰지만 외화 금액은 비움
    fireEvent.click(screen.getByRole("button", { name: "저장" }));
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ amount: "5000", foreign_currency: null, foreign_amount: null }),
    );
  });

  it("keeps the stored foreign amount when only the won amount is edited", () => {
    const onSubmit = renderForm({
      isNew: false,
      initialValues: {
        amount: "27000",
        type: "expense",
        category_id: "1",
        foreign_currency: "JPY",
        foreign_amount: "3000",
        foreign_rate: "9",
      },
    });
    expect(screen.getByRole("checkbox", { name: "외화로 냈어요" })).toBeChecked();
    expect(screen.getByLabelText("외화 금액")).toHaveValue("3000");

    // 카드 명세서 금액으로 원화만 고친다 — 외화는 그대로
    fireEvent.change(screen.getByLabelText(/^금액/), { target: { value: "27310" } });
    expect(screen.getByText(/금액은 27,310원으로 두고 외화 ¥3,000을 함께 남겨요/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "저장" }));
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ amount: "27310", foreign_currency: "JPY", foreign_amount: "3000" }),
    );
  });

  it("hides the fields and omits them when the stored value is unknown (old cached response)", () => {
    const onSubmit = renderForm({
      isNew: false,
      initialValues: { amount: "5000", type: "expense", category_id: "1", foreign_currency: null },
    });
    expect(screen.queryByRole("checkbox", { name: "외화로 냈어요" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "저장" }));
    const payload = onSubmit.mock.calls[0][0];
    expect(payload).not.toHaveProperty("foreign_currency");
    expect(payload).not.toHaveProperty("foreign_amount");
  });

  it("clears the foreign fields when switching to income", () => {
    const onSubmit = renderForm({
      isNew: false,
      initialValues: { amount: "27000", type: "expense", category_id: "1", foreign_currency: "JPY", foreign_amount: "3000" },
    });
    fireEvent.click(screen.getByRole("button", { name: "수입" }));
    expect(screen.queryByRole("checkbox", { name: "외화로 냈어요" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "급여" }));
    fireEvent.click(screen.getByRole("button", { name: "저장" }));
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ foreign_currency: null, foreign_amount: null }));
  });
});
