import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LoanSelect } from "@/components/transactions/TransactionFormFields";
import { apiWrites, mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import type { LoanOut, TransactionOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const { default: LoanLinkPastModal } = await import("@/components/accounts/LoanLinkPastModal");

const LOAN = { id: 7, name: "전세대출", growlio_account_id: null, interest_rate: "3.5", is_active: true } as unknown as LoanOut;

function tx(id: number, description: string, extra: Partial<TransactionOut> = {}): TransactionOut {
  return {
    id,
    description,
    amount: "300000",
    type: "expense",
    transaction_date: "2026-05-05",
    category: { id: 1, name: "주거", is_savings: false },
    loan_id: null,
    refund_of_id: null,
    ...extra,
  } as unknown as TransactionOut;
}

describe("LoanLinkPastModal", () => {
  beforeEach(() => resetApiMock());

  it("연결되지 않은 지출만 보이고, 고른 거래를 대출에 연결한다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /transactions": {
        items: [
          tx(1, "5월 이자"),
          tx(2, "이미 연결", { loan_id: 7 }),
          tx(3, "환불", { amount: "-1000" }),
          tx(4, "적금", { category: { id: 2, name: "저축", is_savings: true } as TransactionOut["category"] }),
        ],
        totals: {},
        truncated: false,
      },
      "POST /loans/7/link-past": { updated: 1 },
    });
    renderPage(<LoanLinkPastModal loan={LOAN} onClose={() => {}} />);

    const list = await screen.findByRole("list");
    expect(within(list).getAllByRole("checkbox")).toHaveLength(1);
    expect(screen.getByRole("button", { name: "연결" })).toBeDisabled();
    await user.click(within(list).getByRole("checkbox"));
    expect(screen.getByText("고른 1건 · 300,000원")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "연결" }));
    await waitFor(() => expect(apiWrites).toHaveLength(1));
    expect(JSON.stringify(apiWrites[0])).toContain('"transaction_ids":[1]');
  });
});

describe("LoanSelect", () => {
  it("연결만 한 상환을 고칠 때는 잔액이 준다고 하지 않는다", () => {
    renderPage(<LoanSelect id="loan" value="7" initialValue="7" loans={[LOAN]} linkOnly onChange={() => {}} />);
    expect(screen.getByText("대출 잔액은 그대로 두고 연결만 한 상환이에요.")).toBeInTheDocument();
  });
});
