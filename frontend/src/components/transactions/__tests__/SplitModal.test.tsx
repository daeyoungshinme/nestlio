import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { CategoryOut, TransactionOut } from "@/types";

const splitTransaction = vi.fn();
vi.mock("@/api/transactions", () => ({ splitTransaction: (...args: unknown[]) => splitTransaction(...args) }));

const { default: SplitModal } = await import("@/components/transactions/SplitModal");

const categories = [
  { id: 1, name: "식비", kind: "expense", is_active: true, is_savings: false },
  { id: 2, name: "생활용품", kind: "expense", is_active: true, is_savings: false },
  { id: 3, name: "적금", kind: "expense", is_active: true, is_savings: true },
  { id: 4, name: "급여", kind: "income", is_active: true, is_savings: false },
  { id: 5, name: "안 쓰는 것", kind: "expense", is_active: false, is_savings: false },
] as unknown as CategoryOut[];

const original = {
  id: 7,
  type: "expense",
  amount: "87000.00",
  refunded_amount: "0.00",
  description: "이마트",
  category: categories[0],
} as unknown as TransactionOut;

const onSplit = vi.fn();

function renderModal(tx: TransactionOut = original) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <SplitModal original={tx} categories={categories} onClose={() => {}} onSplit={onSplit} />
    </QueryClientProvider>,
  );
}

const submit = () => screen.getByRole("button", { name: "나누기" });
const type = (label: string, value: string, index = 0) =>
  fireEvent.change(screen.getAllByLabelText(new RegExp(`^${label}`))[index], { target: { value } });

beforeEach(() => {
  vi.clearAllMocks();
  splitTransaction.mockResolvedValue([{ id: 7 }, { id: 8 }]);
});

describe("SplitModal", () => {
  it("떼어 낼 금액을 적으면 남는 금액을 보여 주고 원래 금액과 함께 보낸다", async () => {
    renderModal();
    expect(submit()).toBeDisabled();
    type("카테고리", "2");
    type("금액", "27000");
    expect(screen.getByRole("status")).toHaveTextContent("원래 내역(식비)에 60,000원이 남아요.");

    fireEvent.click(submit());

    await waitFor(() => expect(onSplit).toHaveBeenCalled());
    expect(splitTransaction).toHaveBeenCalledWith(7, {
      original_amount: "87000.00",
      parts: [{ category_id: 2, amount: "27000", description: null }],
    });
  });

  it("저축·수입·비활성 카테고리는 고를 수 없다", () => {
    renderModal();
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["골라 주세요", "식비", "생활용품"]);
  });

  it("줄을 더하고 뺄 수 있고, 합이 원래 금액 이상이면 막는다", () => {
    renderModal();
    type("카테고리", "2");
    type("금액", "27000");
    fireEvent.click(screen.getByRole("button", { name: "줄 추가" }));
    expect(submit()).toBeDisabled(); // 새 줄이 비어 있다
    type("카테고리", "1", 1);
    type("금액", "60000", 1);
    expect(submit()).toBeDisabled();
    expect(screen.getByRole("status")).toHaveTextContent("87,000원보다 작아야 해요");

    fireEvent.click(screen.getByRole("button", { name: "나눌 내역 2 빼기" }));
    expect(submit()).toBeEnabled();
  });

  it("기록한 환불만큼은 원래 내역에 남겨야 한다", () => {
    renderModal({ ...original, refunded_amount: "70000.00" });
    type("카테고리", "2");
    type("금액", "27000");
    expect(submit()).toBeDisabled();
    expect(screen.getByRole("status")).toHaveTextContent("환불 70,000원");
  });
});
