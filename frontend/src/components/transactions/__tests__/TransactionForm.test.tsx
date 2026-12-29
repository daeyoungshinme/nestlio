import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fetchCards } from "@/api/cards";
import { fetchCategorySuggestion, fetchMemoSuggestions, fetchRecentTransactions } from "@/api/transactions";
import TransactionForm from "@/components/transactions/TransactionForm";
import { currentDateIso, shiftDateIso } from "@/utils/date";
import type { AccountWithBalanceOut, CategoryOut, SavingsProductOut, TransactionOut, UserOut } from "@/types";

vi.mock("@/api/transactions", () => ({
  fetchRecentTransactions: vi.fn().mockResolvedValue([]),
  fetchCategorySuggestion: vi.fn().mockResolvedValue(null),
  fetchMemoSuggestions: vi.fn().mockResolvedValue([]),
}));
const { fetchCashflowPlan } = vi.hoisted(() => ({ fetchCashflowPlan: vi.fn() }));
vi.mock("@/api/cashflowPlan", () => ({ fetchCashflowPlan }));
const { fetchAllowanceStatus, fetchWeekBudget } = vi.hoisted(() => ({
  fetchAllowanceStatus: vi.fn(),
  fetchWeekBudget: vi.fn(),
}));
vi.mock("@/api/dashboard", () => ({ fetchAllowanceStatus, fetchWeekBudget }));
const { fetchExpenseProjects } = vi.hoisted(() => ({ fetchExpenseProjects: vi.fn() }));
vi.mock("@/api/expenseProjects", () => ({ fetchExpenseProjects }));
const { fetchGoals } = vi.hoisted(() => ({ fetchGoals: vi.fn() }));
vi.mock("@/api/goals", () => ({ fetchGoals }));
const { fetchLoans } = vi.hoisted(() => ({ fetchLoans: vi.fn() }));
vi.mock("@/api/loans", () => ({ fetchLoans }));
vi.mock("@/api/cards", () => ({
  fetchCards: vi.fn().mockResolvedValue([
    {
      card: { id: 7, name: "신한카드", card_type: "debit", payment_account_id: 3, is_active: true },
      unlinked_transaction_count: 0,
      spent_this_month: "0",
      spent_last_month: "0",
    },
  ]),
}));

const categories = [
  { id: 1, name: "식비", kind: "expense", type: "variable", color: "#000", is_active: true, sort_order: 0 },
  { id: 2, name: "교통", kind: "expense", type: "variable", color: "#000", is_active: true, sort_order: 1 },
  { id: 3, name: "급여", kind: "income", type: "fixed", color: "#000", is_active: true, sort_order: 2 },
] as CategoryOut[];

const accounts = [
  { account: { id: 3, name: "월급통장" }, balance: "0" },
  { account: { id: 4, name: "비상금통장" }, balance: "0" },
] as AccountWithBalanceOut[];

const users = [
  { id: "me", display_name: "대영" },
  { id: "spouse", display_name: "지은" },
] as UserOut[];

function renderForm(
  onSubmit = vi.fn(),
  formAccounts: AccountWithBalanceOut[] = [],
  extra: { users?: UserOut[]; currentUserId?: string } = {},
) {
  return {
    onSubmit,
    ...render(
      <QueryClientProvider client={new QueryClient()}>
        <TransactionForm
          categories={categories}
          accounts={formAccounts}
          savingsProducts={[]}
          users={extra.users ?? []}
          currentUserId={extra.currentUserId}
          submitLabel="추가"
          onSubmit={onSubmit}
          isNew
        />
      </QueryClientProvider>,
    ),
  };
}

beforeEach(() => {
  window.localStorage.clear();
  fetchExpenseProjects.mockResolvedValue([]);
  fetchLoans.mockResolvedValue([]);
  fetchCashflowPlan.mockResolvedValue({ items: [], category_budgets: [] });
  fetchAllowanceStatus.mockResolvedValue([]);
  fetchWeekBudget.mockResolvedValue(null);
  fetchGoals.mockResolvedValue([]);
});

// 신규 입력에 카테고리를 미리 골라 두면 바꾸지 않고 저장해 오분류된다 — 고르기 전엔 제출되지 않아야 한다.
describe("TransactionForm category", () => {
  it("starts without a category and blocks submit until one is chosen", () => {
    const { onSubmit } = renderForm();
    fireEvent.change(screen.getByLabelText(/금액/), { target: { value: "12000" } });
    expect(screen.getByRole("button", { name: "식비" })).toHaveAttribute("aria-pressed", "false");

    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("카테고리를 골라주세요");

    fireEvent.click(screen.getByRole("button", { name: "교통" }));
    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ category_id: 2, amount: "12000" }));
  });
});

// 카드를 고르면 계좌가 카드의 결제계좌로 잠기고, 카드가 아닌 결제수단으로 바꾸면 다시 고를 수 있다.
describe("TransactionForm card", () => {
  it("links the account to the chosen card's payment account", async () => {
    const { onSubmit } = renderForm(vi.fn(), accounts);
    fireEvent.change(screen.getByLabelText(/금액/), { target: { value: "5000" } });
    fireEvent.click(screen.getByRole("button", { name: "식비" }));
    fireEvent.click(screen.getByRole("button", { name: /상세 입력/ }));

    const payment = screen.getByLabelText("결제");
    await screen.findByRole("option", { name: "신한카드 (체크카드)" });
    fireEvent.change(payment, { target: { value: "card:7" } });

    const account = screen.getByLabelText("계좌");
    expect(account).toBeDisabled();
    expect(account).toHaveValue("3");

    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ card_id: 7, account_id: 3 }));

    fireEvent.change(payment, { target: { value: "method:cash" } });
    expect(account).toBeEnabled();
    fireEvent.change(account, { target: { value: "4" } });
    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    expect(onSubmit).toHaveBeenLastCalledWith(
      expect.objectContaining({ card_id: null, account_id: 4, payment_method: "cash" }),
    );
  });
});

// 결제 선택칸은 지출에만 보인다 — 지출에서 고른 값이 수입으로 바꾼 뒤 숨은 채 저장되면 안 된다.
describe("TransactionForm type toggle", () => {
  it("clears the hidden payment method when switching to income", () => {
    const { onSubmit } = renderForm();
    fireEvent.click(screen.getByRole("button", { name: /상세 입력/ }));
    fireEvent.change(screen.getByLabelText("결제"), { target: { value: "method:cash" } });

    fireEvent.click(screen.getByRole("button", { name: "수입" }));
    expect(screen.queryByLabelText("결제")).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/금액/), { target: { value: "3000000" } });
    fireEvent.click(screen.getByRole("button", { name: "급여" }));
    fireEvent.click(screen.getByRole("button", { name: "추가" }));

    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ type: "income", payment_method: null }));
  });
});

// 홈 "저축 기록"은 카테고리 없이 저축상품·금액만 채워 연다 — 지출로 저장되며 상품이 빠지면 안 된다.
describe("TransactionForm savings prefill", () => {
  it("opens as savings with the savings category when a savings product is prefilled", () => {
    const onSubmit = vi.fn();
    const withSavings = [
      ...categories,
      { id: 9, name: "저축", kind: "expense", type: "fixed", color: "#000", is_active: true, sort_order: 3, is_savings: true },
    ] as CategoryOut[];
    render(
      <QueryClientProvider client={new QueryClient()}>
        <TransactionForm
          categories={withSavings}
          accounts={[]}
          savingsProducts={[{ id: 5, name: "청년적금" }] as SavingsProductOut[]}
          users={[]}
          submitLabel="추가"
          onSubmit={onSubmit}
          isNew
          initialValues={{ transaction_date: "2026-11-19", type: "expense", amount: "300000", savings_product_id: "5" }}
        />
      </QueryClientProvider>,
    );
    expect(screen.getByLabelText("저축상품")).toHaveValue("5");

    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ type: "expense", category_id: 9, savings_product_id: 5, amount: "300000" }),
    );
  });
});

// 새 지출은 이 사람이 마지막에 쓴 결제로 시작한다 — 매번 '상세 입력'을 펼쳐 같은 카드를 고르지 않게.
describe("TransactionForm last payment", () => {
  it("prefills the card used in the previous new expense, per user", async () => {
    const first = renderForm(vi.fn(), accounts, { currentUserId: "me" });
    fireEvent.change(screen.getByLabelText(/금액/), { target: { value: "5000" } });
    fireEvent.click(screen.getByRole("button", { name: "식비" }));
    fireEvent.click(screen.getByRole("button", { name: /상세 입력/ }));
    await screen.findByRole("option", { name: "신한카드 (체크카드)" });
    fireEvent.change(screen.getByLabelText("결제"), { target: { value: "card:7" } });
    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    // 저장(onSubmit이 돌려준 값)이 끝난 뒤에 기억한다
    await waitFor(() => expect(window.localStorage.getItem("nestlio:last-payment:me")).not.toBeNull());
    first.unmount();

    const { onSubmit } = renderForm(vi.fn(), accounts, { currentUserId: "me" });
    // 접힌 버튼에 기억한 카드가 요약으로 보인다
    expect(await screen.findByRole("button", { name: /상세 입력.*신한카드/ })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/금액/), { target: { value: "7000" } });
    fireEvent.click(screen.getByRole("button", { name: "교통" }));
    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ card_id: 7, account_id: 3 }));
  });

  it("does not carry one person's card to the other", () => {
    window.localStorage.setItem("nestlio:last-payment:me", JSON.stringify({ card_id: "7", payment_method: "", account_id: "3" }));
    const { onSubmit } = renderForm(vi.fn(), accounts, { currentUserId: "spouse" });
    fireEvent.change(screen.getByLabelText(/금액/), { target: { value: "7000" } });
    fireEvent.click(screen.getByRole("button", { name: "교통" }));
    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ card_id: null, account_id: null }));
  });
});

describe("TransactionForm last payment — 저장 실패·쓴 사람·비활성 계좌", () => {
  it("does not remember a payment whose save failed", async () => {
    const failing = vi.fn().mockRejectedValue(new Error("400"));
    renderForm(failing, accounts, { currentUserId: "me" });
    fireEvent.change(screen.getByLabelText(/금액/), { target: { value: "5000" } });
    fireEvent.click(screen.getByRole("button", { name: "식비" }));
    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    await waitFor(() => expect(failing).toHaveBeenCalled());
    await Promise.resolve();
    expect(window.localStorage.getItem("nestlio:last-payment:me")).toBeNull();
  });

  it("remembers under the spender, not the recorder", async () => {
    const { onSubmit } = renderForm(vi.fn(), accounts, { users, currentUserId: "me" });
    fireEvent.click(screen.getByRole("button", { name: "지은" }));
    fireEvent.change(screen.getByLabelText(/금액/), { target: { value: "5000" } });
    fireEvent.click(screen.getByRole("button", { name: "식비" }));
    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    expect(onSubmit).toHaveBeenCalled();
    await waitFor(() => expect(window.localStorage.getItem("nestlio:last-payment:spouse")).not.toBeNull());
    expect(window.localStorage.getItem("nestlio:last-payment:me")).toBeNull();
  });

  it("switches the remembered payment to whoever spent it, unless the payment was picked by hand", async () => {
    window.localStorage.setItem("nestlio:last-payment:me", JSON.stringify({ card_id: "7", payment_method: "", account_id: "3" }));
    window.localStorage.setItem("nestlio:last-payment:spouse", JSON.stringify({ card_id: "", payment_method: "cash", account_id: "4" }));
    const { onSubmit } = renderForm(vi.fn(), accounts, { users, currentUserId: "me" });
    fireEvent.change(screen.getByLabelText(/금액/), { target: { value: "5000" } });
    fireEvent.click(screen.getByRole("button", { name: "식비" }));

    fireEvent.click(screen.getByRole("button", { name: "지은" }));
    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    expect(onSubmit).toHaveBeenLastCalledWith(
      expect.objectContaining({ owner_user_id: "spouse", card_id: null, payment_method: "cash", account_id: 4 }),
    );

    // 직접 고른 결제는 사람을 바꿔도 남는다
    fireEvent.click(screen.getByRole("button", { name: /상세 입력/ }));
    fireEvent.change(screen.getByLabelText("결제"), { target: { value: "method:transfer" } });
    fireEvent.click(screen.getByRole("button", { name: "나" }));
    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    expect(onSubmit).toHaveBeenLastCalledWith(expect.objectContaining({ owner_user_id: "me", payment_method: "transfer" }));
  });

  it("quick-add chip drops an account that was deactivated since", async () => {
    // 칩이 뜨면 빠른 입력 탭(Tabs)이 그려지는데 jsdom엔 ResizeObserver가 없다
    vi.stubGlobal(
      "ResizeObserver",
      class {
        observe() {}
        unobserve() {}
        disconnect() {}
      },
    );
    vi.mocked(fetchRecentTransactions).mockResolvedValueOnce([
      {
        id: 1, type: "expense", amount: "4500", description: "커피", payment_method: "cash", card_id: null,
        savings_product_id: null, account: { id: 999, name: "닫은 통장" },
        category: { id: 1, name: "식비", type: "variable" },
      },
    ] as unknown as TransactionOut[]);
    const { onSubmit } = renderForm(vi.fn(), accounts, { currentUserId: "me" });

    fireEvent.click(await screen.findByRole("button", { name: /식비 · 4,500원 · 커피/ }));

    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ amount: "4500", account_id: null }));
    vi.unstubAllGlobals();
  });

  it("quick-add chip keeps its card while the card list is still loading", async () => {
    // 카드 목록이 오기 전 빈 목록을 "비활성"으로 보면 카드 없이 저장된다(카드 사용액·결제계좌가 틀어진다).
    vi.stubGlobal(
      "ResizeObserver",
      class {
        observe() {}
        unobserve() {}
        disconnect() {}
      },
    );
    vi.mocked(fetchCards).mockReturnValueOnce(new Promise(() => {}));
    vi.mocked(fetchRecentTransactions).mockResolvedValueOnce([
      {
        id: 2, type: "expense", amount: "8000", description: "점심", payment_method: "debit_card", card_id: 7,
        savings_product_id: null, account: { id: 3, name: "월급통장" },
        category: { id: 1, name: "식비", type: "variable" },
      },
    ] as unknown as TransactionOut[]);
    const { onSubmit } = renderForm(vi.fn(), accounts, { currentUserId: "me" });

    fireEvent.click(await screen.findByRole("button", { name: /식비 · 8,000원 · 점심/ }));

    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ card_id: 7 }));
    vi.unstubAllGlobals();
  });

  it("drops a remembered account that is no longer active", () => {
    window.localStorage.setItem("nestlio:last-payment:me", JSON.stringify({ card_id: "", payment_method: "", account_id: "999" }));
    const { onSubmit } = renderForm(vi.fn(), accounts, { currentUserId: "me" });
    fireEvent.change(screen.getByLabelText(/금액/), { target: { value: "7000" } });
    fireEvent.click(screen.getByRole("button", { name: "교통" }));
    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ account_id: null }));
  });
});

// "누가 썼나"는 상세 입력 밖의 [나 | 배우자 | 공통] — 부부별·공통 집계가 이 값을 본다.
describe("TransactionForm owner segment", () => {
  it("defaults to me and can mark a shared expense in one tap", () => {
    const { onSubmit } = renderForm(vi.fn(), [], { users, currentUserId: "me" });
    const group = screen.getByRole("group", { name: "누가 썼나요" });
    expect(group).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "나" })).toHaveAttribute("aria-pressed", "true");

    fireEvent.click(screen.getByRole("button", { name: "공통" }));
    fireEvent.change(screen.getByLabelText(/금액/), { target: { value: "30000" } });
    fireEvent.click(screen.getByRole("button", { name: "식비" }));
    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ owner_user_id: null }));
  });
});

// 메모를 먼저 쓰면 카테고리를 제안하되 고르지는 않는다.
describe("TransactionForm category suggestion", () => {
  it("shows a suggestion chip for the memo and picks it on tap", async () => {
    vi.mocked(fetchCategorySuggestion).mockResolvedValue({ category_id: 2, category_name: "교통", source: "history" });
    const { onSubmit } = renderForm();
    fireEvent.change(screen.getByLabelText(/금액/), { target: { value: "1500" } });
    fireEvent.change(screen.getByLabelText("메모"), { target: { value: "지하철" } });

    const chip = await screen.findByRole("button", { name: /카테고리 추천: 교통/ }, { timeout: 2000 });
    expect(screen.getByRole("button", { name: "교통" })).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(chip);
    expect(screen.getByRole("button", { name: "교통" })).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ category_id: 2, description: "지하철" }));
  });
});

// 하루 이틀 늦게 적을 때 날짜 입력기를 열지 않고 고른다.
describe("TransactionForm quick date", () => {
  it("sets yesterday from the chip", () => {
    const { onSubmit } = renderForm();
    const today = currentDateIso();
    expect(screen.getByRole("button", { name: "오늘" })).toHaveAttribute("aria-pressed", "true");

    fireEvent.click(screen.getByRole("button", { name: "어제" }));

    expect(screen.getByLabelText(/^날짜/)).toHaveValue(shiftDateIso(today, -1));
    expect(screen.getByRole("button", { name: "오늘" })).toHaveAttribute("aria-pressed", "false");
    fireEvent.change(screen.getByLabelText(/금액/), { target: { value: "1500" } });
    fireEvent.click(screen.getByRole("button", { name: "식비" }));
    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ transaction_date: shiftDateIso(today, -1) }));
  });
});

// 메모를 적는 중이면 예전 메모를 권하고, 고르면 메모와 (비어 있던) 카테고리를 채운다.
describe("TransactionForm memo suggestions", () => {
  it("fills the memo and its last category from a past memo", async () => {
    vi.mocked(fetchMemoSuggestions).mockResolvedValue([{ description: "스타벅스 강남점", category_id: 2, count: 3 }]);
    const { onSubmit } = renderForm();
    fireEvent.change(screen.getByLabelText(/금액/), { target: { value: "5000" } });
    fireEvent.change(screen.getByLabelText("메모"), { target: { value: "스타" } });

    const chip = await screen.findByRole("button", { name: /스타벅스 강남점/ }, { timeout: 2000 });
    fireEvent.click(chip);

    expect(screen.getByLabelText("메모")).toHaveValue("스타벅스 강남점");
    expect(screen.queryByRole("group", { name: "예전 메모" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ category_id: 2, description: "스타벅스 강남점" }));
  });
});

// 지출 묶음은 진행 중인 묶음이 있을 때만 보이고, 유형을 바꾸면 비운다(수입·저축에는 서버가 400).
describe("TransactionForm expense project", () => {
  const project = (id: number, is_active: boolean) => ({
    id,
    name: `묶음${id}`,
    is_active,
    items: [{ id: id * 10, name: `항목${id}` }],
  });

  it("sends the chosen item and clears it when the type changes", async () => {
    fetchExpenseProjects.mockResolvedValue([project(1, true), project(2, false)]);
    const { onSubmit } = renderForm();
    const select = await screen.findByLabelText("지출 묶음");
    expect(screen.queryByRole("option", { name: "항목2" })).not.toBeInTheDocument();
    fireEvent.change(select, { target: { value: "10" } });
    fireEvent.change(screen.getByLabelText(/금액/), { target: { value: "5000" } });
    fireEvent.click(screen.getByRole("button", { name: "식비" }));
    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    expect(onSubmit).toHaveBeenLastCalledWith(expect.objectContaining({ expense_project_item_id: 10 }));

    fireEvent.click(screen.getByRole("button", { name: "수입" }));
    expect(screen.queryByLabelText("지출 묶음")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "지출" }));
    expect(screen.getByLabelText("지출 묶음")).toHaveValue("");
  });

  it("keeps an archived project's item when editing", async () => {
    fetchExpenseProjects.mockResolvedValue([project(2, false)]);
    const onSubmit = vi.fn();
    render(
      <QueryClientProvider client={new QueryClient()}>
        <TransactionForm
          categories={categories}
          accounts={[]}
          savingsProducts={[]}
          users={[]}
          submitLabel="저장"
          onSubmit={onSubmit}
          isNew={false}
          initialValues={{ amount: "1000", type: "expense", category_id: "1", expense_project_item_id: "20" }}
          editingProjectItem={{ id: 20, name: "항목2", project_id: 2, project_name: "묶음2" }}
        />
      </QueryClientProvider>,
    );
    expect(screen.getByLabelText("지출 묶음")).toHaveValue("20");
    fireEvent.click(screen.getByRole("button", { name: "저장" }));
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ expense_project_item_id: 20 }));
  });
});

// 원 거래가 남아 있는 환불은 카테고리·쓴 사람·결제수단·지출 묶음이 원 거래를 따라간다 — 칸을 숨기고 지금 값을 그대로 보낸다.
describe("TransactionForm refund", () => {
  function renderRefund(editingRefund: "linked" | "unlinked", onSubmit = vi.fn()) {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <TransactionForm
          categories={categories}
          accounts={accounts}
          savingsProducts={[]}
          users={users}
          currentUserId="me"
          submitLabel="저장"
          onSubmit={onSubmit}
          isNew={false}
          editingRefund={editingRefund}
          initialValues={{ amount: "5000", type: "expense", category_id: "1", owner_user_id: "spouse", account_id: "3" }}
        />
      </QueryClientProvider>,
    );
    return onSubmit;
  }

  it("hides the fields that follow the original and keeps their values", () => {
    const onSubmit = renderRefund("linked");
    expect(screen.getByText(/원래 지출을 따라가요/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "식비" })).toBeNull();
    expect(screen.queryByRole("button", { name: "지은" })).toBeNull();
    expect(screen.queryByRole("button", { name: /상세 입력/ })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "저장" }));
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ category_id: 1, owner_user_id: "spouse", account_id: 3, amount: "5000" }),
    );
  });

  it("lets an unlinked refund change its category", () => {
    renderRefund("unlinked");
    expect(screen.queryByText(/원래 지출을 따라가요/)).toBeNull();
    expect(screen.getByRole("button", { name: "식비" })).toBeInTheDocument();
  });
});

describe("TransactionForm loan repayment", () => {
  const loan = { id: 5, name: "전세자금대출", interest_rate: "4", growlio_account_id: null, is_active: true };

  it("sends the chosen loan and blocks loans without a rate", async () => {
    fetchLoans.mockResolvedValue([
      loan,
      { ...loan, id: 6, name: "이율없음", interest_rate: null },
      { ...loan, id: 8, name: "담보대출", growlio_account_id: "g" },
    ]);
    const { onSubmit } = renderForm();
    const select = await screen.findByLabelText("대출 상환");
    expect(screen.getByRole("option", { name: /이율없음/ })).toBeDisabled();
    expect(screen.queryByRole("option", { name: "담보대출" })).toBeNull();

    fireEvent.change(screen.getByLabelText(/금액/), { target: { value: "1000000" } });
    fireEvent.click(screen.getByRole("button", { name: "식비" }));
    fireEvent.change(select, { target: { value: "5" } });
    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ loan_id: 5 }));

    // 수입으로 바꾸면 칸이 사라지고 보내지 않는다
    fireEvent.click(screen.getByRole("button", { name: "수입" }));
    expect(screen.queryByLabelText("대출 상환")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "급여" }));
    fireEvent.click(screen.getByRole("button", { name: "추가" }));
    expect(onSubmit).toHaveBeenLastCalledWith(expect.objectContaining({ loan_id: null }));
  });

  it("hides the field when there is no loan to link", async () => {
    renderForm();
    await waitFor(() => expect(fetchLoans).toHaveBeenCalled());
    expect(screen.queryByLabelText("대출 상환")).toBeNull();
  });
});

describe("TransactionForm 남은 예산", () => {
  it("고른 카테고리가 든 진행 중 지출 상한 챌린지의 남은 여유를 보인다", async () => {
    const today = currentDateIso();
    fetchGoals.mockResolvedValue([
      {
        kind: "challenge",
        challenge_metric: "category_cap",
        effective_status: "active",
        archived_at: null,
        category_ids: [1],
        start_date: shiftDateIso(today, -3),
        target_date: shiftDateIso(today, 3),
        name: "외식 줄이기",
        required_amount: "300000",
        current_amount: "240000",
      },
    ]);
    renderForm();

    fireEvent.click(screen.getByRole("button", { name: "식비" }));
    expect(await screen.findByText("챌린지 '외식 줄이기' 상한이 60,000원 남았어요")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/^금액/), { target: { value: "70000" } });
    expect(screen.getByText("적으면 챌린지 '외식 줄이기' 상한을 10,000원 넘겨요")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "교통" }));
    expect(screen.queryByText(/챌린지 '외식 줄이기'/)).not.toBeInTheDocument();
  });

  it("고른 카테고리의 그 달 예산이 얼마 남는지 보이고, 예산이 없거나 수입이면 보이지 않는다", async () => {
    fetchCashflowPlan.mockResolvedValue({
      items: [],
      category_budgets: [
        { category_id: 1, name: "식비", budget: "500000", actual: "480000" },
        { category_id: 2, name: "교통", budget: "0", actual: "10000" },
      ],
    });
    renderForm();

    fireEvent.click(screen.getByRole("button", { name: "식비" }));
    expect(await screen.findByText(/식비 예산이 20,000원 남았어요/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/^금액/), { target: { value: "35000" } });
    expect(screen.getByText(/적으면 .*식비 예산을 15,000원 넘겨요/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "교통" }));
    expect(screen.queryByText(/예산[이을] /)).not.toBeInTheDocument();
  });
});

describe("TransactionForm 이번 주 생활비", () => {
  it("변동 카테고리를 이번 주 날짜로 적을 때 이번 주 몫이 얼마 남는지 보이고, 이번 주 밖이면 보이지 않는다", async () => {
    const today = currentDateIso();
    // 이번 주가 오늘 하루뿐인 응답 — 어제는 이번 주 밖이다(오늘이 1일이면 어제는 지난달이라 묻지도 않는다)
    fetchWeekBudget.mockResolvedValue({
      basis: "plan",
      week_start: today,
      week_end: today,
      month_budget: "900000",
      budget: "150000",
      spent: "30000",
      left: "120000",
      days_left: 1,
      daily_left: "120000",
    });
    renderForm();

    fireEvent.click(screen.getByRole("button", { name: "식비" }));
    expect(await screen.findByText("이번 주 생활비 몫이 120,000원 남았어요")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/^금액/), { target: { value: "130000" } });
    expect(screen.getByText("적으면 이번 주 생활비 몫을 10,000원 넘겨요")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "어제" }));
    expect(screen.queryByText(/이번 주 생활비/)).not.toBeInTheDocument();
  });
});

describe("TransactionForm 남은 용돈", () => {
  it("쓴 사람의 남은 용돈을 보이고, 공통이면 보이지 않는다", async () => {
    fetchAllowanceStatus.mockResolvedValue([
      { user_id: "me", display_name: "대영", allowance: "300000", spent: "250000" },
      { user_id: "spouse", display_name: "지은", allowance: "300000", spent: "100000" },
    ]);
    renderForm(vi.fn(), [], { users, currentUserId: "me" });
    expect(fetchAllowanceStatus).not.toHaveBeenCalled(); // 카테고리를 고르기 전

    fireEvent.click(screen.getByRole("button", { name: "식비" }));
    expect(await screen.findByText(/내 용돈이 50,000원 남았어요/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "지은" }));
    expect(screen.getByText(/지은 용돈이 200,000원 남았어요/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "공통" }));
    expect(screen.queryByText(/용돈/)).not.toBeInTheDocument();
  });
});
