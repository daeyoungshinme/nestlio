import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiWrites, mockApi, resetApiMock } from "@/test/apiMock";
import { ME, PARTNER } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import type { CategoryOut, TransactionOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);
const toast = vi.fn();
vi.mock("@/utils/toast", () => ({ toast: (...args: unknown[]) => toast(...args) }));

const { default: BulkEditModal } = await import("@/components/transactions/BulkEditModal");

const FOOD = { id: 1, name: "식비", kind: "expense", is_savings: false, is_active: true } as CategoryOut;
const RENT = { id: 2, name: "주거비", kind: "expense", is_savings: false, is_active: true } as CategoryOut;

function tx(id: number, description: string, extra: Partial<TransactionOut> = {}): TransactionOut {
  return {
    id,
    description,
    type: "expense",
    amount: "10000",
    transaction_date: "2026-11-02",
    category: FOOD,
    owner_user_id: ME.id,
    card_id: null,
    account_id: null,
    card: null,
    account: null,
    savings_product_id: null,
    refund_of_id: null,
    refunded_amount: "0",
    ...extra,
  } as TransactionOut;
}

function setup() {
  mockApi({
    "GET /cards": [{ card: { id: 7, name: "생활카드" }, unlinked_transaction_count: 0 }],
    "GET /accounts": [],
    "POST /transactions/bulk-edit": { updated: 2 },
  });
  renderPage(
    <BulkEditModal
      transactions={[tx(1, "마트"), tx(2, "월세", { category: RENT }), tx(3, "관리비")]}
      categories={[FOOD, RENT]}
      users={[ME, PARTNER]}
      meId={ME.id}
      onClose={() => {}}
    />,
  );
  return userEvent.setup();
}

describe("BulkEditModal", () => {
  beforeEach(() => {
    resetApiMock();
    toast.mockReset();
  });

  it("고른 칸만 보내고, 이미 그 카테고리인 거래는 빠진다", async () => {
    const user = setup();
    await user.click(screen.getByLabelText("보이는 3건 모두 선택"));
    expect(screen.getByRole("button", { name: "3건 고치기" })).toBeDisabled(); // 바꿀 항목을 아직 안 골랐다

    await user.selectOptions(screen.getByLabelText("카테고리"), "주거비");
    expect(screen.queryByLabelText(/월세/)).not.toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("누가 썼나"), "공통");
    expect(screen.getByLabelText(/월세/)).toBeInTheDocument(); // 쓴 사람은 바뀌므로 다시 후보다
    await user.selectOptions(screen.getByLabelText("누가 썼나"), "그대로 두기");
    await user.click(screen.getByRole("button", { name: "2건 고치기" }));

    await waitFor(() =>
      expect(apiWrites).toEqual([
        { method: "POST", url: "/transactions/bulk-edit", data: { transaction_ids: [1, 3], category_id: 2 } },
      ]),
    );
    expect(toast).toHaveBeenCalledWith("2건을 고쳤어요.", "success");
  });

  it("공통은 null로, 카드는 카드 id로 보낸다", async () => {
    const user = setup();
    await user.selectOptions(screen.getByLabelText("누가 썼나"), "공통");
    await user.selectOptions(screen.getByLabelText("결제"), await screen.findByRole("option", { name: "생활카드" }));
    await user.click(screen.getByLabelText(/마트/));
    await user.click(screen.getByRole("button", { name: "1건 고치기" }));

    await waitFor(() =>
      expect(apiWrites[0]?.data).toEqual({ transaction_ids: [1], owner_user_id: null, card_id: 7 }),
    );
  });
});
