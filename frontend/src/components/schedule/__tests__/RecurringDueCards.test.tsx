import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import type { RecurringOut } from "@/types";

const skipNextRecurring = vi.fn();
vi.mock("@/api/recurring", () => ({
  createRecurring: vi.fn(),
  updateRecurring: vi.fn(),
  deactivateRecurring: vi.fn(),
  reactivateRecurring: vi.fn(),
  unskipRecurring: vi.fn(),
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

  it("확인을 거쳐 화면에 보인 회차를 건너뛴다", async () => {
    skipNextRecurring.mockResolvedValue({ ...PHONE, next_due_date: "2026-09-25" });
    renderCards([PHONE]);

    fireEvent.click(screen.getByRole("button", { name: "통신비 이번 회차 건너뛰기" }));
    expect(screen.getByText(/2026-08-25 회차를 건너뛸까요/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "건너뛰기" }));

    await waitFor(() => expect(skipNextRecurring).toHaveBeenCalledWith(3, { due_date: "2026-08-25" }));
    await waitFor(() => expect(screen.queryByText(/회차를 건너뛸까요/)).not.toBeInTheDocument());
  });

  it("다음 기한이 아닌 뒤 회차는 예정만 보이고 건너뛸 수 없다", () => {
    renderCards([PHONE], "2026-09-25");
    expect(screen.getByText("반복 내역 예정 · 2026-09-25")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /건너뛰기/ })).not.toBeInTheDocument();
  });
});
