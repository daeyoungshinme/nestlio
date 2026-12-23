import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { skipNextRecurring, unskipRecurring } from "@/api/recurring";
import { deleteTransaction, fetchTransactionDuplicate, fetchUpcomingRecurringMatch } from "@/api/transactions";
import { APP_EVENTS } from "@/constants/events";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { useCreateTransaction } from "../useInvalidateTransactionRelated";
import type { ToastEvent } from "@/utils/toast";
import type { DuplicatePairOut, RecurringOut, TransactionCreateIn } from "@/types";

vi.mock("@/api/transactions", () => ({
  createTransaction: vi.fn(async () => ({ id: 42 })),
  deleteTransaction: vi.fn(async () => undefined),
  fetchTransactionDuplicate: vi.fn(async () => null),
  fetchUpcomingRecurringMatch: vi.fn(async () => null),
  restoreDeletedTransaction: vi.fn(),
}));
vi.mock("@/api/recurring", () => ({
  createRecurring: vi.fn(),
  deactivateRecurring: vi.fn(),
  reactivateRecurring: vi.fn(),
  skipNextRecurring: vi.fn(),
  unskipRecurring: vi.fn(),
  updateRecurring: vi.fn(),
}));

const toasts: ToastEvent[] = [];
const collect = (e: Event) => toasts.push((e as CustomEvent<ToastEvent>).detail);

function create() {
  toasts.length = 0;
  window.addEventListener(APP_EVENTS.toast, collect);
  const client = new QueryClient();
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  const { result } = renderHook(() => useCreateTransaction(vi.fn()), { wrapper });
  result.current.mutate({} as TransactionCreateIn);
}

afterEach(() => window.removeEventListener(APP_EVENTS.toast, collect));

describe("useCreateTransaction", () => {
  it("invalidates transaction-derived caches, then hands the created row to the caller", async () => {
    const client = new QueryClient();
    const spy = vi.spyOn(client, "invalidateQueries");
    const onCreated = vi.fn();
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );

    const { result } = renderHook(() => useCreateTransaction(onCreated), { wrapper });
    result.current.mutate({} as TransactionCreateIn);
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(onCreated).toHaveBeenCalledWith({ id: 42 });
    const invalidated = spy.mock.calls.map(([filters]) => filters?.queryKey);
    expect(invalidated).toContainEqual(QUERY_KEYS.transactionsAll);
    expect(invalidated).toContainEqual(QUERY_KEYS.netWorthAll);
  });

  it("배우자가 이미 적은 내역이면 알리고 방금 것을 지울 수 있다", async () => {
    const existing = {
      id: 7,
      transaction_date: "2026-08-10",
      source: "manual",
      user: { display_name: "민지" },
      description: "고깃집",
      amount: "45000",
    };
    vi.mocked(fetchTransactionDuplicate).mockResolvedValueOnce({
      reason: "both_recorded",
      first: existing,
      second: { id: 42 },
    } as DuplicatePairOut);

    create();

    await waitFor(() => expect(toasts).toHaveLength(1));
    expect(toasts[0].message).toBe('이미 있는 내역 같아요. 2026.08.10에 민지님이 적은 "고깃집" 45,000원');
    toasts[0].action?.onClick();
    await waitFor(() => expect(toasts[1]?.action?.label).toBe("되돌리기"));
    expect(deleteTransaction).toHaveBeenCalledWith(42);
  });

  it("곧 자동으로 적힐 반복 내역이면 이번 회차를 건너뛸 수 있다", async () => {
    vi.mocked(fetchUpcomingRecurringMatch).mockResolvedValueOnce({ recurring_id: 7, name: "월세", due_date: "2026-08-15" });
    vi.mocked(skipNextRecurring).mockResolvedValueOnce({ is_active: true, next_due_date: "2026-09-15" } as RecurringOut);

    create();

    await waitFor(() => expect(toasts).toHaveLength(1));
    expect(toasts[0].message).toBe('2026.08.15에 자동으로 적힐 같은 내역이 있어요: "월세"');
    toasts[0].action?.onClick();
    await waitFor(() => expect(toasts[1]?.message).toContain("다음 예정일은 2026.09.15"));
    expect(skipNextRecurring).toHaveBeenCalledWith(7, { due_date: "2026-08-15" });

    // 잘못 눌렀으면 그 토스트에서 바로 되돌린다
    vi.mocked(unskipRecurring).mockResolvedValueOnce({ is_active: true, next_due_date: "2026-08-15" } as RecurringOut);
    toasts[1].action?.onClick();
    await waitFor(() => expect(toasts[2]?.message).toContain("2026.08.15 회차를 되살렸어요"));
    expect(unskipRecurring).toHaveBeenCalledWith(7, { due_date: "2026-08-15" });
  });

  it("주말·공휴일로 옮겨 적힐 회차는 옮긴 날로 알리고, 건너뛸 때는 원래 회차를 보낸다", async () => {
    vi.mocked(fetchUpcomingRecurringMatch).mockResolvedValueOnce({
      recurring_id: 7,
      name: "카드값",
      due_date: "2026-08-15",
      post_date: "2026-08-18",
    });
    vi.mocked(skipNextRecurring).mockResolvedValueOnce({ is_active: true, next_due_date: "2026-09-15" } as RecurringOut);

    create();

    await waitFor(() => expect(toasts).toHaveLength(1));
    expect(toasts[0].message).toBe('2026.08.18에 자동으로 적힐 같은 내역이 있어요: "카드값"');
    toasts[0].action?.onClick();
    await waitFor(() => expect(skipNextRecurring).toHaveBeenCalledWith(7, { due_date: "2026-08-15" }));
  });

  it("겹친 내역을 못 찾거나 조회에 실패하면 조용히 넘어간다", async () => {
    vi.mocked(fetchTransactionDuplicate).mockClear();
    create();
    await waitFor(() => expect(fetchTransactionDuplicate).toHaveBeenCalledWith(42));
    vi.mocked(fetchTransactionDuplicate).mockRejectedValueOnce(new Error("down"));
    create();
    await waitFor(() => expect(fetchTransactionDuplicate).toHaveBeenCalledTimes(2));
    await Promise.resolve();
    expect(toasts).toEqual([]);
  });
});
