import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiWrites, mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import type { TransactionOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);
vi.mock("@/utils/toast", () => ({ toast: vi.fn() }));

const { default: EstimatedAmountCard } = await import("@/components/transactions/EstimatedAmountCard");

const bill = {
  id: 5,
  description: "관리비",
  type: "expense",
  amount: "200000.00",
  transaction_date: "2026-12-01",
  category: { id: 1, name: "주거" },
  amount_estimated: true,
} as unknown as TransactionOut;

describe("EstimatedAmountCard", () => {
  beforeEach(resetApiMock);

  it("확인할 내역이 없으면 보이지 않는다", async () => {
    const list = vi.fn(() => []);
    mockApi({ "GET /transactions/estimated": list });
    renderPage(<EstimatedAmountCard />);
    await waitFor(() => expect(list).toHaveBeenCalled());
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("실제 금액을 적어 저장하면 목록에서 빠진다", async () => {
    let calls = 0;
    mockApi({
      "GET /transactions/estimated": () => (calls++ === 0 ? [bill] : []),
      "POST /transactions/5/confirm-amount": { ...bill, amount: "187400.00", amount_estimated: false },
    });
    renderPage(<EstimatedAmountCard />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: /금액을 확인할 내역 1건 · 관리비/ }));
    const input = screen.getByRole("textbox");
    expect(input).toHaveValue("200,000");
    await user.clear(input);
    expect(screen.getByRole("button", { name: "관리비 금액 저장" })).toBeDisabled();
    await user.type(input, "187400");
    await user.click(screen.getByRole("button", { name: "관리비 금액 저장" }));

    expect(await screen.findByText("다 확인했어요")).toBeInTheDocument();
    expect(JSON.stringify(apiWrites)).toContain("187400");
  });
});
