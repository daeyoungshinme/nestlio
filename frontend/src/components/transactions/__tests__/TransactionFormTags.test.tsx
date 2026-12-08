import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import type { CategoryOut, TransactionCreateIn } from "@/types";
import type { TransactionFormValues } from "@/components/transactions/TransactionForm";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const { default: TransactionForm } = await import("@/components/transactions/TransactionForm");

const FOOD = { id: 1, name: "식비", kind: "expense", type: "variable", color: "#000", is_active: true, sort_order: 0 } as CategoryOut;

function setup(props: { initialValues?: Partial<TransactionFormValues>; isNew?: boolean; editingRefund?: "linked" } = {}) {
  mockApi({
    "GET /tags": [
      { id: 1, name: "여행", transaction_count: 3 },
      { id: 2, name: "병원", transaction_count: 1 },
    ],
    "GET /cards": [],
    "GET /expense-projects": [],
    "GET /transactions/recent-items": [],
  });
  const onSubmit = vi.fn();
  renderPage(
    <TransactionForm
      categories={[FOOD]}
      accounts={[]}
      savingsProducts={[]}
      users={[]}
      submitLabel="저장"
      onSubmit={onSubmit}
      isNew={props.isNew ?? true}
      showQuickPicks={false}
      initialValues={{ category_id: "1", amount: "5000", ...props.initialValues }}
      editingRefund={props.editingRefund}
    />,
  );
  return { onSubmit, user: userEvent.setup() };
}

const payload = (onSubmit: ReturnType<typeof vi.fn>) => onSubmit.mock.calls[0][0] as TransactionCreateIn;

describe("거래 폼 태그", () => {
  beforeEach(() => resetApiMock());

  it("기존 태그를 제안받아 붙이고, 새 이름도 함께 보낸다", async () => {
    const { onSubmit, user } = setup();
    const input = screen.getByLabelText("태그");
    await user.type(input, "여");
    await user.click(await screen.findByRole("button", { name: "#여행" }));
    await user.type(input, "제주"); // 저장 버튼을 바로 눌러도 적던 이름이 빠지지 않는다

    await user.click(screen.getByRole("button", { name: "저장" }));

    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1));
    expect(payload(onSubmit).tags).toEqual(["여행", "제주"]);
  });

  it("태그를 모르는 수정 폼(옛 응답)은 칸을 숨기고 tags를 보내지 않는다 — 서버가 기존 태그를 유지한다", async () => {
    const { onSubmit, user } = setup({ isNew: false, initialValues: { tags: null } });
    expect(screen.queryByLabelText("태그")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "저장" }));
    expect(payload(onSubmit)).not.toHaveProperty("tags");
  });

  it("원 거래가 남은 환불은 태그 칸을 숨기고 지금 태그를 그대로 보낸다", async () => {
    const { onSubmit, user } = setup({ isNew: false, editingRefund: "linked", initialValues: { tags: ["여행"] } });
    expect(screen.queryByLabelText("태그")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "저장" }));
    expect(payload(onSubmit).tags).toEqual(["여행"]);
  });
});
