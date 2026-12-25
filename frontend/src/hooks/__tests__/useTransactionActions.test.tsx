import { act, fireEvent, render, renderHook, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { CategoryOut, TransactionOut } from "@/types";
import { currentDateIso } from "@/utils/date";

const createTransaction = vi.fn();
const updateTransaction = vi.fn();
const fetchRecurring = vi.fn();
const updateRecurring = vi.fn();
vi.mock("@/api/recurring", () => ({
  fetchRecurring: (...args: unknown[]) => fetchRecurring(...args),
  updateRecurring: (...args: unknown[]) => updateRecurring(...args),
  createRecurring: vi.fn(),
  deactivateRecurring: vi.fn(),
  reactivateRecurring: vi.fn(),
  skipNextRecurring: vi.fn(),
  unskipRecurring: vi.fn(),
  recordRecurringEarly: vi.fn(),
}));
const deleteTransaction = vi.fn();
const restoreDeletedTransaction = vi.fn();
vi.mock("@/api/transactions", () => ({
  createTransaction: (...args: unknown[]) => createTransaction(...args),
  deleteTransaction: (...args: unknown[]) => deleteTransaction(...args),
  restoreDeletedTransaction: (...args: unknown[]) => restoreDeletedTransaction(...args),
  updateTransaction: (...args: unknown[]) => updateTransaction(...args),
}));

const toast = vi.fn();
vi.mock("@/utils/toast", () => ({ toast: (...args: unknown[]) => toast(...args) }));

// 폼 자체는 TransactionForm 테스트가 본다 — 여기선 훅이 넘기는 초기값만 확인한다.
const formProps = vi.fn();
vi.mock("@/components/transactions/TransactionForm", () => ({
  default: (props: {
    initialValues: unknown;
    onSubmit: (payload: unknown) => void;
    onRefund?: () => void;
    onSplit?: () => void;
    onRepeat?: () => void;
    onGift?: () => void;
  }) => {
    formProps(props.initialValues);
    return (
      <>
        <button type="button" onClick={() => props.onSubmit({ amount: "1000" })}>
          제출
        </button>
        {props.onRefund && (
          <button type="button" onClick={props.onRefund}>
            환불 열기
          </button>
        )}
        {props.onSplit && (
          <button type="button" onClick={props.onSplit}>
            나누기 열기
          </button>
        )}
        {props.onRepeat && (
          <button type="button" onClick={props.onRepeat}>
            다시 적기
          </button>
        )}
        {props.onGift && (
          <button type="button" onClick={props.onGift}>
            경조사 열기
          </button>
        )}
      </>
    );
  },
}));

// 경조사 폼 자체는 GiftLedgerPage 테스트가 본다 — 여기선 거래에서 채워 넘기는 값만.
const giftProps = vi.fn();
vi.mock("@/components/gifts/GiftFormModal", () => ({
  default: (props: { prefill: unknown }) => {
    giftProps(props.prefill);
    return <p>경조사 폼</p>;
  },
}));

// 환불 폼 자체는 RefundModal 테스트가 본다 — 여기선 기록한 뒤의 흐름만.
vi.mock("@/components/transactions/RefundModal", () => ({
  default: (props: { onCreated: (refund: { id: number; refund_of_id: number; amount: string }) => void }) => (
    <button type="button" onClick={() => props.onCreated({ id: 99, refund_of_id: 7, amount: "-30000.00" })}>
      환불 저장
    </button>
  ),
}));

vi.mock("@/components/transactions/SplitModal", () => ({
  default: (props: { onSplit: (rows: { id: number }[]) => void }) => (
    <button type="button" onClick={() => props.onSplit([{ id: 7 }, { id: 8 }])}>
      나누기 저장
    </button>
  ),
}));

const { useTransactionActions } = await import("@/hooks/useTransactionActions");

function wrapper({ children }: { children: ReactNode }) {
  return <QueryClientProvider client={new QueryClient()}>{children}</QueryClientProvider>;
}

const args = { categories: [], accounts: [], savingsProducts: [], users: [], currentUserId: "me" };

beforeEach(() => {
  vi.clearAllMocks();
});

describe("useTransactionActions", () => {
  it("수정 폼에서 환불을 기록하면 환불 모달만 닫고(수정 중인 내용 유지) 환불 한도를 갱신하며, 토스트의 '취소'는 그 환불을 지운다", async () => {
    deleteTransaction.mockResolvedValue(undefined);
    const original = {
      id: 7,
      type: "expense",
      amount: "30000.00",
      refunded_amount: "0.00",
      refund_of_id: null,
      transaction_date: "2026-07-10",
      description: "신발",
      savings_product_id: null,
      category: { id: 1, name: "쇼핑", is_savings: false },
    } as unknown as TransactionOut;
    function Harness() {
      const actions = useTransactionActions(args);
      return (
        <>
          <button type="button" onClick={() => actions.openEdit(original)}>
            수정 열기
          </button>
          {actions.modals}
        </>
      );
    }
    render(<Harness />, { wrapper });

    fireEvent.click(screen.getByRole("button", { name: "수정 열기" }));
    fireEvent.click(await screen.findByRole("button", { name: "환불 열기" }));
    fireEvent.click(await screen.findByRole("button", { name: "환불 저장" }));

    await waitFor(() => expect(toast).toHaveBeenCalledWith("환불을 기록했습니다.", "success", expect.anything()));
    expect(screen.queryByRole("button", { name: "환불 저장" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "제출" })).toBeInTheDocument();
    // 3만원을 다 환불했으니 더 기록할 수 없다
    expect(screen.queryByRole("button", { name: "환불 열기" })).not.toBeInTheDocument();
    const action = toast.mock.calls[0][2] as { label: string; onClick: () => void };
    act(() => action.onClick());
    await waitFor(() => expect(deleteTransaction.mock.calls[0]?.[0]).toBe(99));
  });

  it("경조사비 지출의 수정 폼은 경조사 장부 폼을 그 거래 값으로 채워 열고 수정 폼은 남긴다", async () => {
    const gift = {
      id: 8,
      type: "expense",
      amount: "100000.00",
      refunded_amount: "0.00",
      refund_of_id: null,
      transaction_date: "2026-07-10",
      description: "민준 결혼식",
      savings_product_id: null,
      owner_user_id: null,
      category: { id: 4, name: "경조사비", is_savings: false },
    } as unknown as TransactionOut;
    const food = { ...gift, id: 9, category: { id: 1, name: "식비", is_savings: false } } as unknown as TransactionOut;
    function Harness() {
      const actions = useTransactionActions(args);
      return (
        <>
          <button type="button" onClick={() => actions.openEdit(food)}>
            식비 열기
          </button>
          <button type="button" onClick={() => actions.openEdit(gift)}>
            경조사비 열기
          </button>
          {actions.modals}
        </>
      );
    }
    render(<Harness />, { wrapper });

    fireEvent.click(screen.getByRole("button", { name: "식비 열기" }));
    expect(await screen.findByRole("button", { name: "제출" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "경조사 열기" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "경조사비 열기" }));
    fireEvent.click(await screen.findByRole("button", { name: "경조사 열기" }));
    expect(await screen.findByText("경조사 폼")).toBeInTheDocument();
    expect(giftProps).toHaveBeenLastCalledWith({
      transaction_id: 8,
      amount: "100000.00",
      event_date: "2026-07-10",
      memo: "민준 결혼식",
      side_user_id: null,
    });
    expect(screen.getByRole("button", { name: "제출" })).toBeInTheDocument();
  });

  it("나누면 금액이 달라진 수정 폼까지 닫고, 대출 상환은 나눌 수 없다", async () => {
    const tx = {
      id: 7,
      type: "expense",
      amount: "30000.00",
      refunded_amount: "0.00",
      refund_of_id: null,
      transaction_date: "2026-07-10",
      description: "마트",
      savings_product_id: null,
      category: { id: 1, name: "식비", is_savings: false },
    } as unknown as TransactionOut;
    function Harness() {
      const actions = useTransactionActions(args);
      return (
        <>
          <button type="button" onClick={() => actions.openEdit(tx)}>
            수정 열기
          </button>
          <button type="button" onClick={() => actions.openEdit({ ...tx, loan_id: 3 })}>
            상환 열기
          </button>
          {actions.modals}
        </>
      );
    }
    render(<Harness />, { wrapper });

    fireEvent.click(screen.getByRole("button", { name: "상환 열기" }));
    expect(await screen.findByRole("button", { name: "제출" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "나누기 열기" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "수정 열기", hidden: true }));
    fireEvent.click(await screen.findByRole("button", { name: "나누기 열기" }));
    fireEvent.click(await screen.findByRole("button", { name: "나누기 저장" }));

    await waitFor(() => expect(toast).toHaveBeenCalledWith("내역을 2건으로 나눴습니다.", "success"));
    expect(screen.queryByRole("button", { name: "제출" })).not.toBeInTheDocument();
  });

  it("다시 적기는 같은 내용에 오늘 날짜를 넣은 추가 폼을 열고, 저장하면 새로 만든다", async () => {
    createTransaction.mockResolvedValue({ id: 42 });
    const food = { id: 3, name: "식비", kind: "expense", is_active: true, is_savings: false } as unknown as CategoryOut;
    const tx = {
      id: 7,
      amount: "12000.00",
      type: "expense",
      refunded_amount: "0.00",
      refund_of_id: null,
      category: food,
      transaction_date: "2025-07-10",
      description: "점심",
      payment_method: "credit_card",
      account: { id: 5 },
      savings_product_id: null,
      owner_user_id: "spouse",
      card_id: 9,
      card: { id: 9 },
      tags: [{ id: 1, name: "회식" }],
    } as unknown as TransactionOut;
    function Harness() {
      const actions = useTransactionActions({ ...args, categories: [food] });
      return (
        <>
          <button type="button" onClick={() => actions.openEdit(tx)}>
            수정 열기
          </button>
          <button type="button" onClick={() => actions.openCreate("2026-07-15")}>
            새로 열기
          </button>
          {actions.modals}
        </>
      );
    }
    render(<Harness />, { wrapper });

    fireEvent.click(screen.getByRole("button", { name: "수정 열기" }));
    fireEvent.click(await screen.findByRole("button", { name: "다시 적기" }));

    expect(screen.getByRole("dialog", { name: "내역 다시 적기" })).toBeInTheDocument();
    expect(formProps).toHaveBeenLastCalledWith(
      expect.objectContaining({
        transaction_date: currentDateIso(),
        category_id: "3",
        description: "점심",
        card_id: "9",
        owner_user_id: "spouse",
        tags: ["회식"],
      }),
    );
    fireEvent.click(screen.getByRole("button", { name: "제출" }));
    await waitFor(() => expect(createTransaction).toHaveBeenCalled());
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());

    // 다음에 여는 보통 추가 폼에는 남지 않는다
    fireEvent.click(screen.getByRole("button", { name: "새로 열기" }));
    expect(formProps).toHaveBeenLastCalledWith({ transaction_date: "2026-07-15", expense_project_item_id: "" });
  });

  it("추가 후 토스트의 '취소'는 방금 만든 거래를 실제로 지운다", async () => {
    createTransaction.mockResolvedValue({ id: 42 });
    deleteTransaction.mockResolvedValue(undefined);
    const { result } = renderHook(() => useTransactionActions(args), { wrapper });

    act(() => result.current.openCreate("2026-07-15"));
    render(<>{result.current.modals}</>, { wrapper });
    act(() => screen.getByRole("button", { name: "제출" }).click());

    await waitFor(() => expect(toast).toHaveBeenCalledWith("내역을 추가했습니다.", "success", expect.anything()));
    const action = toast.mock.calls[0][2] as { label: string; onClick: () => void };
    expect(action.label).toBe("취소");
    act(() => action.onClick());

    // mutationFn은 (변수, 컨텍스트)로 불린다 — 첫 인자만 본다.
    await waitFor(() => expect(deleteTransaction.mock.calls[0]?.[0]).toBe(42));
  });

  it("'취소'로 지워도 그 사이 새로 연 추가 폼은 닫지 않는다", async () => {
    createTransaction.mockResolvedValue({ id: 42 });
    deleteTransaction.mockResolvedValue(undefined);
    function Harness() {
      const actions = useTransactionActions(args);
      return (
        <>
          <button type="button" onClick={() => actions.openCreate("2026-07-15")}>
            열기
          </button>
          {actions.modals}
        </>
      );
    }
    render(<Harness />, { wrapper });

    fireEvent.click(screen.getByRole("button", { name: "열기" }));
    fireEvent.click(screen.getByRole("button", { name: "제출" }));
    await waitFor(() => expect(toast).toHaveBeenCalledWith("내역을 추가했습니다.", "success", expect.anything()));
    await waitFor(() => expect(screen.queryByRole("button", { name: "제출" })).not.toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: "열기" }));
    const action = toast.mock.calls[0][2] as { onClick: () => void };
    act(() => action.onClick());

    await waitFor(() =>
      expect(toast).toHaveBeenCalledWith("내역을 삭제했습니다.", "success", expect.objectContaining({ label: "되돌리기" })),
    );
    expect(screen.getByRole("button", { name: "제출" })).toBeInTheDocument();
  });

  it("삭제 토스트의 '되돌리기'는 지운 거래를 되살리고 비운 참조 안내를 띄운다", async () => {
    createTransaction.mockResolvedValue({ id: 42 });
    deleteTransaction.mockResolvedValue(undefined);
    restoreDeletedTransaction.mockResolvedValue({ transaction: { id: 42 }, warnings: ["계좌이(가) 더 이상 없어서 비워 두고 되돌렸어요."] });
    const { result } = renderHook(() => useTransactionActions(args), { wrapper });

    act(() => result.current.openCreate("2026-07-15"));
    render(<>{result.current.modals}</>, { wrapper });
    act(() => screen.getByRole("button", { name: "제출" }).click());
    await waitFor(() => expect(toast).toHaveBeenCalledWith("내역을 추가했습니다.", "success", expect.anything()));
    act(() => (toast.mock.calls[0][2] as { onClick: () => void }).onClick());
    await waitFor(() => expect(toast).toHaveBeenCalledWith("내역을 삭제했습니다.", "success", expect.anything()));

    const undo = toast.mock.calls[1][2] as { label: string; onClick: () => void };
    expect(undo.label).toBe("되돌리기");
    act(() => undo.onClick());

    await waitFor(() => expect(restoreDeletedTransaction.mock.calls[0]?.[0]).toBe(42));
    await waitFor(() => expect(toast).toHaveBeenCalledWith(expect.stringMatching(/^내역을 되돌렸어요\. 계좌/), "success"));
  });

  it("반복 내역이 적은 거래의 금액을 고치면 다음 회차부터도 그 금액으로 바꿀지 묻는다", async () => {
    const today = currentDateIso();
    const tx = {
      id: 7,
      amount: "800000.00",
      type: "expense",
      transaction_date: today,
      recurring_expense_id: 5,
      refunded_amount: "0",
      category: { id: 3, name: "주거", is_savings: false },
    } as TransactionOut;
    updateTransaction.mockResolvedValue({ ...tx, amount: "1000.00" });
    fetchRecurring.mockResolvedValue({
      items: [{ id: 5, name: "월세", amount: "800000.00", is_active: true, amount_varies: false, type: "expense" }],
      upcoming: [],
    });
    updateRecurring.mockResolvedValue({ id: 5 });
    function Harness() {
      const actions = useTransactionActions(args);
      return (
        <>
          <button type="button" onClick={() => actions.openEdit(tx)}>
            열기
          </button>
          {actions.modals}
        </>
      );
    }
    render(<Harness />, { wrapper });
    fireEvent.click(screen.getByRole("button", { name: "열기" }));
    fireEvent.click(screen.getByRole("button", { name: "제출" }));

    await waitFor(() =>
      expect(toast).toHaveBeenCalledWith(
        '내역을 수정했어요. "월세" 반복 내역은 아직 800,000원이에요.',
        "info",
        expect.objectContaining({ label: "다음부터 1,000원" }),
      ),
    );
    toast.mock.calls.at(-1)![2].onClick();
    await waitFor(() => expect(updateRecurring).toHaveBeenCalledWith(5, { amount: "1000.00" }));
  });

  it("수정 폼은 카드·계좌·소유자·저축상품을 채운다", () => {
    const { result } = renderHook(() => useTransactionActions(args), { wrapper });
    const tx = {
      id: 7,
      amount: "12000",
      type: "expense",
      category: { id: 3, name: "식비" },
      transaction_date: "2026-07-10",
      description: null,
      payment_method: "credit_card",
      account: { id: 5 },
      savings_product_id: null,
      owner_user_id: "spouse",
      card_id: 9,
      card: { id: 9 },
    } as unknown as TransactionOut;

    act(() => result.current.openEdit(tx));
    render(<>{result.current.modals}</>, { wrapper });

    expect(formProps).toHaveBeenLastCalledWith(
      expect.objectContaining({
        category_id: "3",
        account_id: "5",
        card_id: "9",
        owner_user_id: "spouse",
        savings_product_id: "",
        description: "",
      }),
    );
  });
});
