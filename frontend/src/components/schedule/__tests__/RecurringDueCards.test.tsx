import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import { APP_EVENTS } from "@/constants/events";
import type { RecurringOut } from "@/types";
import { currentDateIso } from "@/utils/date";
import type { ToastEvent } from "@/utils/toast";

const skipNextRecurring = vi.fn();
const recordRecurringEarly = vi.fn();
const unskipRecurring = vi.fn();
const deleteTransaction = vi.fn();
vi.mock("@/api/transactions", () => ({ deleteTransaction: (id: number) => deleteTransaction(id) }));
vi.mock("@/api/recurring", () => ({
  createRecurring: vi.fn(),
  updateRecurring: vi.fn(),
  deactivateRecurring: vi.fn(),
  reactivateRecurring: vi.fn(),
  unskipRecurring: (...args: unknown[]) => unskipRecurring(...args),
  recordRecurringEarly: (...args: unknown[]) => recordRecurringEarly(...args),
  skipNextRecurring: (id: number, payload: { due_date: string }) => skipNextRecurring(id, payload),
}));

const { default: RecurringDueCards } = await import("@/components/schedule/RecurringDueCards");

const PHONE = {
  id: 3,
  name: "통신비",
  amount: "55000.00",
  type: "expense",
  next_due_date: "2026-08-25",
  is_active: true,
} as RecurringOut;

function renderCards(items: RecurringOut[], date = "2026-08-25") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <RecurringDueCards recurringDue={items} date={date} />
    </QueryClientProvider>,
  );
}

describe("RecurringDueCards", () => {
  it("예정 회차가 없으면 아무것도 그리지 않는다", () => {
    const { container } = renderCards([]);
    expect(container).toBeEmptyDOMElement();
  });

  it("예정이 많은 날은 세 건만 보이고 나머지는 펼친다", () => {
    const names = ["월세", "통신비", "보험", "관리비", "적금"];
    renderCards(names.map((name, i) => ({ ...PHONE, id: i + 1, name })));
    expect(screen.getByText("보험")).toBeInTheDocument();
    expect(screen.queryByText("관리비")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "예정 2건 더 보기" }));
    expect(screen.getByText("적금")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "접기" }));
    expect(screen.queryByText("적금")).toBeNull();
  });

  it("확인을 거쳐 화면에 보인 회차를 건너뛴다", async () => {
    skipNextRecurring.mockResolvedValue({ ...PHONE, next_due_date: "2026-09-25" });
    renderCards([PHONE]);

    fireEvent.click(screen.getByRole("button", { name: "통신비 이번 회차 건너뛰기" }));
    expect(screen.getByText(/2026-08-25 회차를 건너뛸까요/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "건너뛰기" }));

    await waitFor(() => expect(skipNextRecurring).toHaveBeenCalledWith(3, { due_date: "2026-08-25" }));
    await waitFor(() => expect(screen.queryByText(/회차를 건너뛸까요/)).not.toBeInTheDocument());
  });

  it("미리 낸 회차를 실제 금액으로 적고, 되돌리면 거래를 지우고 회차를 되살린다", async () => {
    const toasts: ToastEvent[] = [];
    const listen = (e: Event) => toasts.push((e as CustomEvent<ToastEvent>).detail);
    window.addEventListener(APP_EVENTS.toast, listen);
    recordRecurringEarly.mockResolvedValue({ id: 41, description: "통신비", amount: "56000.00" });
    deleteTransaction.mockResolvedValue(undefined);
    unskipRecurring.mockResolvedValue(PHONE);
    renderCards([PHONE]);

    fireEvent.click(screen.getByRole("button", { name: "통신비 미리 적기" }));
    fireEvent.change(screen.getByLabelText(/실제 금액/), { target: { value: "56000" } });
    fireEvent.click(screen.getByRole("button", { name: "적기" }));

    await waitFor(() =>
      expect(recordRecurringEarly).toHaveBeenCalledWith(3, {
        due_date: "2026-08-25",
        amount: "56000",
        transaction_date: currentDateIso(),
      }),
    );
    await waitFor(() => expect(toasts[0]?.message).toBe("통신비 56,000원을 적었어요. 2026.08.25에는 또 적지 않아요."));
    toasts[0].action?.onClick();
    await waitFor(() => expect(unskipRecurring).toHaveBeenCalledWith(3, { due_date: "2026-08-25" }));
    expect(deleteTransaction).toHaveBeenCalledWith(41);
    window.removeEventListener(APP_EVENTS.toast, listen);
  });

  it("주말·공휴일로 옮겨 적는 회차는 옮긴 날에 보이고, 건너뛸 때는 원래 회차를 보낸다", async () => {
    const shifted = { ...PHONE, next_due_date: "2026-08-15", next_post_date: "2026-08-18" } as RecurringOut;
    skipNextRecurring.mockResolvedValue({ ...shifted, next_due_date: "2026-09-15", next_post_date: "2026-09-15" });
    renderCards([shifted], "2026-08-18");

    fireEvent.click(screen.getByRole("button", { name: "통신비 이번 회차 건너뛰기" }));
    expect(screen.getByText(/2026-08-18 회차를 건너뛸까요/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "건너뛰기" }));

    await waitFor(() => expect(skipNextRecurring).toHaveBeenCalledWith(3, { due_date: "2026-08-15" }));
  });

  it("다음 기한이 아닌 뒤 회차는 예정만 보이고 건너뛸 수 없다", () => {
    renderCards([PHONE], "2026-09-25");
    expect(screen.getByText("반복 내역 예정 · 2026-09-25")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /건너뛰기|미리 적기/ })).not.toBeInTheDocument();
  });
});
