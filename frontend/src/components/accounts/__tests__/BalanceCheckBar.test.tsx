import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import BalanceCheckBar from "@/components/accounts/BalanceCheckBar";
import { apiWrites, mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const ROWS = [
  { account_id: 1, account_name: "생활비 통장", balance: "300000.00", checked_at: null },
  { account_id: 2, account_name: "월급 통장", balance: "1000000.00", checked_at: null },
  { account_id: 3, account_name: "비상금 통장", balance: "50000.00", checked_at: null },
];

afterEach(() => resetApiMock());

describe("BalanceCheckBar", () => {
  it("sends only the filled accounts and explains the difference", async () => {
    mockApi({ "GET /accounts/balance-check": ROWS, "POST /accounts/balance-check": ROWS });
    renderPage(<BalanceCheckBar />);

    expect(await screen.findByText("통장 3개의 잔액을 30일 넘게 실제와 맞추지 않았어요.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "잔액 맞추기" }));
    expect(screen.getByRole("button", { name: "맞추기" })).toBeDisabled();

    fireEvent.change(screen.getByLabelText("생활비 통장"), { target: { value: "280,000" } });
    expect(screen.getByText(/앱보다 20,000원 적어요/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "월급 통장 앱 잔액과 같아요" }));
    fireEvent.click(screen.getByRole("button", { name: "2개 맞추기" }));

    await waitFor(() =>
      expect(apiWrites).toContainEqual({
        method: "POST",
        url: "/accounts/balance-check",
        data: {
          items: [
            { account_id: 1, actual_balance: "280000" },
            { account_id: 2, actual_balance: "1000000" },
          ],
        },
      }),
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });
});
