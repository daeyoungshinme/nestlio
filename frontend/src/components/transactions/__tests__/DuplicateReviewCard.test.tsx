import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiWrites, httpError, mockApi, resetApiMock } from "@/test/apiMock";
import { ME } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import type { DuplicateListOut, TransactionOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);
const toast = vi.fn();
vi.mock("@/utils/toast", () => ({ toast: (...args: unknown[]) => toast(...args) }));

const { default: DuplicateReviewCard } = await import("@/components/transactions/DuplicateReviewCard");

function tx(id: number, description: string, source: TransactionOut["source"]): TransactionOut {
  return {
    id,
    description,
    source,
    type: "expense",
    amount: "12000",
    transaction_date: "2026-11-02",
    category: { id: 1, name: "식비" },
    card: null,
    account: null,
    user: ME,
    refunded_amount: "0",
  } as TransactionOut;
}

const ONE: DuplicateListOut = {
  pairs: [{ reason: "imported", first: tx(1, "점심", "manual"), second: tx(2, "김밥천국", "import") }],
  total: 1,
};
const NONE: DuplicateListOut = { pairs: [], total: 0 };

/** 첫 조회는 한 쌍, 정리한 뒤의 조회는 빈 목록. */
function setup() {
  let calls = 0;
  mockApi({ "GET /transactions/duplicates": () => (calls++ === 0 ? ONE : NONE) });
  renderPage(<DuplicateReviewCard />);
  return userEvent.setup();
}

describe("DuplicateReviewCard", () => {
  beforeEach(() => {
    resetApiMock();
    toast.mockReset();
  });

  it("후보가 없거나 조회에 실패하면 보이지 않는다", async () => {
    const list = vi.fn(() => NONE);
    mockApi({ "GET /transactions/duplicates": list });
    const { unmount } = renderPage(<DuplicateReviewCard />);
    await waitFor(() => expect(list).toHaveBeenCalled());
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    unmount();

    mockApi({ "GET /transactions/duplicates": httpError(500) });
    renderPage(<DuplicateReviewCard />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("한쪽을 지우면 확인을 거쳐 그 거래만 지우고, 다 정리하면 알려 준다", async () => {
    const user = setup();
    await user.click(await screen.findByRole("button", { name: /1쌍 · 확인하기/ }));
    expect(screen.getByText("가져온 내역과 겹쳐요")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "김밥천국 (가져오기) 지우기" }));
    await user.click(screen.getByRole("button", { name: "확인" }));

    await waitFor(() => expect(apiWrites).toMatchObject([{ method: "DELETE", url: "/transactions/2" }]));
    expect(await screen.findByText("다 확인했어요")).toBeInTheDocument();
    expect(toast).toHaveBeenCalledWith("내역을 삭제했습니다.", "success", expect.objectContaining({ label: "되돌리기" }));
  });

  it("둘 다 맞아요는 쌍을 넘긴다", async () => {
    const user = setup();
    await user.click(await screen.findByRole("button", { name: /확인하기/ }));
    await user.click(screen.getByRole("button", { name: "둘 다 맞아요" }));

    await waitFor(() =>
      expect(apiWrites).toEqual([
        { method: "POST", url: "/transactions/duplicates/dismiss", data: { first_id: 1, second_id: 2 } },
      ]),
    );
    expect(await screen.findByText("다 확인했어요")).toBeInTheDocument();
  });
});
