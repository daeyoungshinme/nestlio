import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ME, PARTNER, account } from "@/test/fixtures";
import { mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import { useAuthStore } from "@/stores/authStore";
import type { CardOut, CategoryOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const { default: RecurringForm } = await import("@/components/transactions/RecurringForm");

const RENT = { id: 1, name: "월세", type: "fixed", kind: "expense", is_savings: false, sort_order: 0, is_active: true } as CategoryOut;
const SALARY = { id: 2, name: "급여", type: "fixed", kind: "income", is_savings: false, sort_order: 1, is_active: true } as CategoryOut;

function card(overrides: Partial<CardOut>): CardOut {
  return {
    id: 5,
    name: "생활카드",
    card_type: "credit",
    payment_account_id: 11,
    payment_account: null,
    owner_user_id: null,
    monthly_target: null,
    is_active: true,
    sort_order: 0,
    ...overrides,
  };
}

const LIVING = account({ id: 11, name: "생활비 통장" });
const SALARY_ACCOUNT = account({ id: 12, name: "월급 통장" });

function setup({
  users = [ME, PARTNER],
  cards = [card({})],
  initial,
  editing,
}: {
  users?: typeof ME[];
  cards?: CardOut[];
  initial?: Parameters<typeof RecurringForm>[0]["initial"];
  editing?: boolean;
} = {}) {
  mockApi({
    "GET /users": users,
    "GET /cards": cards.map((c) => ({ card: c, unlinked_transaction_count: 0 })),
    "GET /accounts": [LIVING, SALARY_ACCOUNT].map((a) => ({ account: a, balance: "0" })),
  });
  const onSubmit = vi.fn();
  renderPage(
    <RecurringForm
      categories={[RENT, SALARY]}
      initial={initial}
      submitLabel="저장"
      onSubmit={onSubmit}
      editing={editing}
    />,
  );
  return { onSubmit, user: userEvent.setup() };
}

const EXISTING = {
  name: "월세",
  category_id: 1,
  amount: "800000",
  type: "expense" as const,
  frequency: "monthly" as const,
  start_date: "2026-08-25",
  card_id: 5,
  account_id: 99,
  payment_method: "credit_card" as const,
  owner_user_id: null,
};

describe("RecurringForm 결제·쓴 사람 칸", () => {
  beforeEach(() => {
    resetApiMock();
    useAuthStore.setState({ userId: ME.id });
  });

  it("시작일 아래에 고른 주기로 언제 적히는지 미리 보여 준다", async () => {
    const { user } = setup({ initial: { ...EXISTING, start_date: "2026-08-14" } });
    expect(screen.getByText("매월 14일에 적혀요")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("주기"), "weekly");
    expect(screen.getByText("매주 금요일에 적혀요")).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("주기"), "yearly");
    expect(screen.getByText("매년 8월 14일에 적혀요")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("주기"), "monthly");
    await user.click(screen.getByRole("button", { name: "25" }));
    await user.click(screen.getByRole("button", { name: "5" }));
    expect(screen.getByText("매월 5, 25일에 적혀요")).toBeInTheDocument();
  });

  it("주말·공휴일이면 언제 적을지 골라 저장한다", async () => {
    const { user, onSubmit } = setup({ initial: { ...EXISTING, card_id: null } });
    expect(screen.getByLabelText("그 날이 주말·공휴일이면")).toHaveValue("none");

    await user.selectOptions(screen.getByLabelText("그 날이 주말·공휴일이면"), "next");
    await user.click(screen.getByRole("button", { name: "저장" }));

    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ holiday_rule: "next" }));
  });

  it("이 칸이 없던 옛 응답으로 연 수정 폼은 주말·공휴일 칸을 숨긴다", () => {
    setup({ initial: EXISTING, editing: true });
    expect(screen.queryByLabelText("그 날이 주말·공휴일이면")).not.toBeInTheDocument();
  });

  it("새 반복 내역의 시작일이 지났으면 지난 회차를 적을지 고르게 하고, 기본은 오늘부터", async () => {
    const { user, onSubmit } = setup({ initial: { ...EXISTING, start_date: "2020-01-05", card_id: null } });

    const box = screen.getByRole("checkbox", { name: /지난 [\d,]+회도 지금 적기/ });
    expect(box).not.toBeChecked();
    expect(screen.getByText(/지난 회차는 적지 않고 .+부터 적혀요/)).toBeInTheDocument();

    await user.click(box);
    expect(screen.getByText(/한꺼번에 적혀요/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "저장" }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ backfill: true })));
  });

  it("수정 폼에는 지난 회차 선택이 없다", () => {
    setup({ initial: { ...EXISTING, start_date: "2020-01-05" }, editing: true });
    expect(screen.queryByRole("checkbox", { name: /지금 적기/ })).not.toBeInTheDocument();
  });

  it("카드를 고르면 계좌가 그 카드의 결제계좌로 바뀌고 잠긴다", async () => {
    const { user } = setup();
    const payment = screen.getByLabelText("결제");
    await screen.findByRole("option", { name: "생활카드 (신용카드)" });

    await user.selectOptions(payment, "card:5");

    const accountSelect = screen.getByLabelText("계좌");
    expect(accountSelect).toBeDisabled();
    expect(accountSelect).toHaveValue("11");

    // 카드 대신 결제수단을 고르면 계좌를 다시 고를 수 있다
    await user.selectOptions(payment, "method:cash");
    expect(screen.getByLabelText("계좌")).toBeEnabled();
  });

  it("수정 중 다른 카드로 바꿨다 되돌리면 저장된 계좌로 돌아간다", async () => {
    const { user } = setup({ cards: [card({}), card({ id: 6, name: "체크카드", card_type: "debit", payment_account_id: 12 })], initial: EXISTING, editing: true });
    await screen.findByRole("option", { name: "체크카드 (체크카드)" });
    const payment = screen.getByLabelText("결제");

    await user.selectOptions(payment, "card:6");
    expect(screen.getByLabelText("계좌")).toHaveValue("12");
    await user.selectOptions(payment, "card:5");
    // 카드의 지금 결제계좌(11)가 아니라 저장된 계좌(99) — 서버도 카드가 그대로면 저장값을 유지한다
    expect((screen.getByLabelText("계좌") as HTMLSelectElement).value).toBe("");
    expect(screen.getByText(/다음 회차부터 적용돼요/)).toBeInTheDocument();
  });

  it("그 사이 비활성이 된 카드는 빼고 저장한다", async () => {
    const { user, onSubmit } = setup({ cards: [], initial: EXISTING, editing: true });
    await waitFor(() => expect(screen.getByLabelText("결제")).toBeInTheDocument());
    // 카드 목록을 받은 뒤에만 판단한다(못 받았으면 서버에 맡긴다)
    await waitFor(() => expect(screen.queryByText(/결제카드 목록을 불러오지 못했어요/)).not.toBeInTheDocument());
    await screen.findByRole("option", { name: "월급 통장" });

    await user.click(screen.getByRole("button", { name: "저장" }));

    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(onSubmit.mock.calls[0][0]).toMatchObject({ card_id: "", payment_method: "credit_card" });
  });

  it("두 사람 가구면 '누가 썼나요'를 보이고, 수입이면 결제 칸을 숨긴다", async () => {
    const { user, onSubmit } = setup();
    expect(await screen.findByText("누가 썼나요")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "지영" }));

    await user.click(screen.getByRole("button", { name: "수입" }));
    expect(screen.queryByLabelText("결제")).not.toBeInTheDocument();
    expect(screen.getByLabelText("계좌")).toBeEnabled();

    await user.type(screen.getByLabelText(/항목명/), "월급");
    await user.selectOptions(screen.getByLabelText("카테고리"), "2");
    await user.type(screen.getByLabelText(/^시작일/), "2026-08-25");
    await user.click(screen.getByRole("button", { name: "저장" }));
    expect(onSubmit.mock.calls[0][0]).toMatchObject({ type: "income", owner_user_id: PARTNER.id });
  });

  it("혼자인 가구면 '누가 썼나요'를 숨긴다", async () => {
    setup({ users: [ME] });
    await screen.findByRole("option", { name: "생활카드 (신용카드)" });
    expect(screen.queryByText("누가 썼나요")).not.toBeInTheDocument();
  });

  it("태그를 보여 주고 고친 태그로 저장한다", async () => {
    const { user, onSubmit } = setup({ initial: { ...EXISTING, tags: [{ id: 1, name: "집" }] }, editing: true });
    expect(screen.getByRole("button", { name: "집 태그 빼기" })).toBeInTheDocument();

    await user.type(screen.getByLabelText("태그"), "주거{Enter}");
    await user.click(screen.getByRole("button", { name: "저장" }));

    expect(onSubmit.mock.calls[0][0]).toMatchObject({ tags: ["집", "주거"] });
  });

  it("태그를 모르는 옛 응답으로 연 수정 폼은 태그 칸을 숨긴다", () => {
    setup({ initial: EXISTING, editing: true });
    expect(screen.queryByLabelText("태그")).not.toBeInTheDocument();
  });
});
