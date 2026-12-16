import { screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import RecurringWithoutAccountLine from "@/components/accounts/RecurringWithoutAccountLine";
import { mockApi, resetApiMock } from "@/test/apiMock";
import { account } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const item = (id: number, name: string, account_id: number | null) => ({
  id,
  name,
  account_id,
  card_id: null,
  payment_method: null,
  is_active: true,
  end_date: null,
  next_due_date: "2026-12-20",
});

afterEach(() => resetApiMock());

describe("RecurringWithoutAccountLine", () => {
  it("links to the recurring sheet when some items have no account", async () => {
    mockApi({
      "GET /recurring": { items: [item(1, "월세", null), item(2, "관리비", null), item(3, "월급", 1), { ...item(4, "통신비", null), card_id: 5 }], upcoming: [] },
      "GET /accounts": [{ account: account(), balance: "0" }],
      "GET /cards": [{ card: { id: 5 } }],
    });
    renderPage(<RecurringWithoutAccountLine />);
    const link = await screen.findByRole("link", { name: /월세 외 1건의 통장이 정해지지 않았어요/ });
    expect(link).toHaveAttribute("href", "/transactions?recurring=manage");
  });

  it("stays hidden while a list is missing", async () => {
    const recurring = vi.fn(() => ({ items: [item(1, "월세", null)], upcoming: [] }));
    mockApi({ "GET /recurring": recurring, "GET /accounts": [{ account: account(), balance: "0" }] });
    renderPage(<RecurringWithoutAccountLine />);
    await waitFor(() => expect(recurring).toHaveBeenCalled());
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
});
