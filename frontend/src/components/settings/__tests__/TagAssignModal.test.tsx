import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiWrites, mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import type { TagListItemOut, TransactionOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);
const toast = vi.fn();
vi.mock("@/utils/toast", () => ({ toast: (...args: unknown[]) => toast(...args) }));

const { default: TagAssignModal } = await import("@/components/settings/TagAssignModal");

const TAGS: TagListItemOut[] = [{ id: 1, name: "제주여행", transaction_count: 1, recurring_count: 0 }];

function tx(id: number, description: string, extra: Partial<TransactionOut> = {}): TransactionOut {
  return {
    id,
    description,
    amount: "10000",
    type: "expense",
    transaction_date: "2026-11-02",
    category: { id: 1, name: "식비", is_savings: false },
    tags: [],
    refund_of_id: null,
    ...extra,
  } as unknown as TransactionOut;
}

const ITEMS = [
  tx(1, "흑돼지"),
  tx(2, "렌터카", { tags: [{ id: 1, name: "제주여행" }] }),
  // 원 거래가 남은 환불은 원 거래를 따라가므로 후보가 아니다
  tx(3, "렌터카 환불", { amount: "-3000", refund_of_id: 2 }),
];

function setup(initialName = "") {
  const params: unknown[] = [];
  mockApi({
    "GET /tags": TAGS,
    "GET /transactions": (p?: Record<string, unknown>) => {
      params.push(p);
      return { items: ITEMS, totals: {}, truncated: false };
    },
    "POST /tags/assign": { updated: 1, tag: { id: 1, name: "제주여행" } },
  });
  renderPage(<TagAssignModal initialName={initialName} onClose={() => {}} />);
  return { user: userEvent.setup(), params };
}

const rowLabels = () =>
  within(screen.getByRole("list"))
    .getAllByRole("checkbox")
    .map((box) => box.closest("label")!.textContent);

describe("TagAssignModal", () => {
  beforeEach(() => {
    resetApiMock();
    toast.mockReset();
  });

  it("붙이기는 그 태그가 없는 거래만 보이고, 고른 거래에 붙인다", async () => {
    const { user, params } = setup("#제주여행");

    await screen.findByText("흑돼지");
    expect(rowLabels()).toHaveLength(1); // 이미 붙은 렌터카·연결된 환불은 빠진다
    expect(params[0]).toMatchObject({ date_from: expect.any(String), date_to: expect.any(String) });

    await user.click(screen.getByLabelText(/흑돼지/));
    await user.click(screen.getByRole("button", { name: "1건에 붙이기" }));

    await waitFor(() =>
      expect(apiWrites).toEqual([
        { method: "POST", url: "/tags/assign", data: { transaction_ids: [1], name: "제주여행", action: "add" } },
      ]),
    );
    expect(toast).toHaveBeenCalledWith("1건에 #제주여행을(를) 붙였어요.", "success");
  });

  it("떼기로 바꾸면 그 태그가 붙은 거래만 보인다", async () => {
    const { user } = setup("제주여행");
    await screen.findByText("흑돼지");

    await user.click(screen.getByRole("button", { name: "떼기" }));

    expect(await screen.findByText("렌터카")).toBeInTheDocument();
    expect(screen.queryByText("흑돼지")).not.toBeInTheDocument();
  });

  it("태그 이름이 없으면 보낼 수 없고, 적던 이름으로 기존 태그를 고를 수 있다", async () => {
    const { user } = setup();
    await screen.findByText("흑돼지");
    await user.click(screen.getByLabelText(/흑돼지/));
    expect(screen.getByRole("button", { name: "1건에 붙이기" })).toBeDisabled();

    await user.type(screen.getByLabelText("태그"), "제주");
    await user.click(within(screen.getByRole("group", { name: "기존 태그" })).getByRole("button", { name: "#제주여행" }));

    expect(screen.getByLabelText("태그")).toHaveValue("제주여행");
  });
});
