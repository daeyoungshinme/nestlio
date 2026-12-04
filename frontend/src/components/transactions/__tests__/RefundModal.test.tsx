import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { TransactionOut } from "@/types";

const createRefund = vi.fn();
vi.mock("@/api/transactions", () => ({ createRefund: (...args: unknown[]) => createRefund(...args) }));

const { default: RefundModal } = await import("@/components/transactions/RefundModal");

const original = {
  id: 7,
  type: "expense",
  amount: "30000.00",
  transaction_date: "2026-08-10",
  refunded_amount: "10000.00",
  description: "신발",
  savings_product_id: null,
  category: { id: 1, name: "쇼핑", is_savings: false },
} as unknown as TransactionOut;

const onCreated = vi.fn();

beforeEach(() => {
  vi.clearAllMocks();
  createRefund.mockResolvedValue({ id: 8 });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <RefundModal original={original} onClose={() => {}} onCreated={onCreated} />
    </QueryClientProvider>,
  );
});

describe("RefundModal", () => {
  it("남은 금액을 기본값으로 채우고 양수로 보낸다", async () => {
    fireEvent.click(screen.getByRole("button", { name: "환불 기록" }));
    await waitFor(() => expect(onCreated).toHaveBeenCalled());
    const [id, payload] = createRefund.mock.calls[0];
    expect(id).toBe(7);
    expect(payload).toMatchObject({ amount: "20000", description: "신발" });
  });

  it("남은 금액보다 크면 저장을 막는다", () => {
    fireEvent.change(screen.getByLabelText(/환불 금액/), { target: { value: "20001" } });
    expect(screen.getByRole("button", { name: "환불 기록" })).toBeDisabled();
    expect(screen.getByText(/20,000원까지/)).toBeInTheDocument();
  });

  it("원래 지출보다 앞선 날짜는 막는다", () => {
    const input = screen.getByLabelText(/돌려받은 날짜/);
    expect(input).toHaveAttribute("min", "2026-08-10");
    fireEvent.change(input, { target: { value: "2026-08-09" } });
    expect(screen.getByRole("button", { name: "환불 기록" })).toBeDisabled();
    expect(screen.getByText(/2026-08-10\)부터/)).toBeInTheDocument();
    fireEvent.change(input, { target: { value: "2026-08-10" } });
    expect(screen.getByRole("button", { name: "환불 기록" })).toBeEnabled();
  });
});
