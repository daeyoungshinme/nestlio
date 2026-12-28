import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiWrites, httpError, mockApi, resetApiMock } from "@/test/apiMock";
import { account, goal, ME, PARTNER, REFERENCE_ROUTES } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import type { CategoryOut, WishItemOut, WishListOut } from "@/types";

const toast = vi.hoisted(() => vi.fn());
const navigate = vi.hoisted(() => vi.fn());
vi.mock("@/utils/toast", () => ({ toast: (...args: unknown[]) => toast(...args) }));
vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);
vi.mock("@/stores/authStore", () => ({
  useAuthStore: (select: (state: { userId: string }) => unknown) => select({ userId: ME.id }),
}));
vi.mock("react-router-dom", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-router-dom")>()),
  useNavigate: () => navigate,
}));

const { default: WishListPage } = await import("@/pages/WishListPage");

const HOME_CATEGORY: CategoryOut = {
  id: 7,
  name: "생활용품",
  kind: "expense",
  type: "irregular",
  color: "#999999",
  is_active: true,
  is_discretionary: true,
  is_debt: false,
  is_savings: false,
  sort_order: 0,
  benchmark_group: null,
  budget_rollover: false,
};

function wish(overrides: Partial<WishItemOut> = {}): WishItemOut {
  return {
    id: 1,
    name: "로봇청소기",
    price: "800000",
    priority: "normal",
    url: null,
    memo: null,
    status: "open",
    bought_at: null,
    transaction_id: null,
    goal_id: null,
    created_by_id: ME.id,
    created_at: "2026-12-20T10:00:00",
    votes: [],
    ...overrides,
  };
}

function list(overrides: Partial<WishListOut> = {}): WishListOut {
  return { open: [], bought: [], dropped: [], open_total: "0", ...overrides };
}

describe("WishListPage", () => {
  beforeEach(() => {
    resetApiMock();
    toast.mockClear();
    navigate.mockClear();
    mockApi({
      ...REFERENCE_ROUTES,
      "GET /categories": [HOME_CATEGORY],
      "GET /financial-goals": [],
      "GET /cards": [],
      "GET /accounts": [{ account: account({ id: 3, name: "생활비 통장" }), balance: "1000000" }],
    });
  });

  it("열린 것을 우선순위로 묶고 합계·배우자 의견·이은 목표를 보인다", async () => {
    mockApi({
      "GET /financial-goals": [goal({ id: 40, name: "소파", progress_pct: "35.5" })],
      "GET /wish-items": list({
        open: [
          wish({ id: 1, name: "소파", priority: "high", price: "1500000", goal_id: 40 }),
          wish({
            id: 2,
            name: "커피머신",
            priority: "low",
            price: "300000",
            url: "https://example.com/coffee",
            votes: [{ user_id: PARTNER.id, vote: "rethink", updated_at: "2026-12-21T09:00:00" }],
          }),
        ],
        bought: [wish({ id: 3, name: "전기포트", status: "bought", bought_at: "2026-12-01", transaction_id: 9 })],
        open_total: "1800000",
      }),
    });
    renderPage(<WishListPage />, { route: "/wishlist" });

    expect(await screen.findByText("열린 것 2개, 모두 사면 1,800,000원")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "먼저 사요 · 1개" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "언젠가 · 1개" })).toBeInTheDocument();
    expect(screen.getByText("지영: 다시 생각해요")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "링크 열기" })).toHaveAttribute("href", "https://example.com/coffee");
    expect(await screen.findByRole("link", { name: "목표 '소파' 35% 모았어요 →" })).toHaveAttribute("href", "/goals/40");
    // 이미 목표로 만든 물건엔 "목표로 만들기"가 없다
    expect(screen.getAllByRole("button", { name: "목표로 만들기" })).toHaveLength(1);
    // 산 것은 접혀 있다
    expect(screen.queryByText("전기포트")).not.toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: /산 것 · 1개/ }));
    expect(screen.getByText("전기포트")).toBeInTheDocument();
  });

  it("배우자가 올린 물건에만 의견 버튼이 있고 누르면 그 의견을 보낸다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /wish-items": list({
        open: [wish({ id: 1, name: "내가 올린 것" }), wish({ id: 2, name: "배우자가 올린 것", created_by_id: PARTNER.id })],
        open_total: "1600000",
      }),
      "POST /wish-items/2/vote": wish({ id: 2, created_by_id: PARTNER.id }),
    });
    renderPage(<WishListPage />, { route: "/wishlist" });

    await screen.findByText("배우자가 올린 것");
    expect(screen.queryByRole("group", { name: "내가 올린 것에 의견 남기기" })).not.toBeInTheDocument();
    const group = screen.getByRole("group", { name: "배우자가 올린 것에 의견 남기기" });
    await user.click(within(group).getByRole("button", { name: "좋아요" }));

    await waitFor(() => expect(apiWrites).toContainEqual({ method: "POST", url: "/wish-items/2/vote", data: { vote: "like" } }));
  });

  it("샀어요는 카테고리를 고르게 하고 가계부에 적을 칸을 보낸다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /wish-items": list({ open: [wish()], open_total: "800000" }),
      "POST /wish-items/1/buy": wish({ status: "bought" }),
    });
    renderPage(<WishListPage />, { route: "/wishlist" });

    await user.click(await screen.findByRole("button", { name: "샀어요" }));
    const dialog = await screen.findByRole("dialog");
    const amount = within(dialog).getByLabelText(/산 금액/);
    await user.clear(amount);
    await user.type(amount, "750000");
    await user.click(within(dialog).getByRole("button", { name: "샀어요" }));
    expect(within(dialog).getByRole("alert")).toHaveTextContent("가계부에 적을 카테고리를 골라 주세요.");
    expect(apiWrites).toHaveLength(0);

    await user.selectOptions(within(dialog).getByLabelText("카테고리"), "7");
    await user.selectOptions(within(dialog).getByLabelText("계좌"), "3");
    await user.click(within(dialog).getByRole("button", { name: "샀어요" }));

    await waitFor(() => expect(apiWrites).toHaveLength(1));
    expect(apiWrites[0]).toMatchObject({
      method: "POST",
      url: "/wish-items/1/buy",
      data: {
        record_transaction: true,
        amount: "750000",
        category_id: 7,
        account_id: 3,
        card_id: null,
        payment_method: null,
        owner_user_id: ME.id,
      },
    });
    expect(toast).toHaveBeenCalledWith("샀어요! 가계부에도 적었어요.", "success");
  });

  it("가계부에 적지 않으면 금액·날짜만 보낸다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /wish-items": list({ open: [wish()], open_total: "800000" }),
      "POST /wish-items/1/buy": wish({ status: "bought" }),
    });
    renderPage(<WishListPage />, { route: "/wishlist" });

    await user.click(await screen.findByRole("button", { name: "샀어요" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByLabelText("가계부에도 지출로 적기"));
    expect(within(dialog).queryByLabelText("카테고리")).not.toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "샀어요" }));

    await waitFor(() => expect(apiWrites).toHaveLength(1));
    expect(apiWrites[0].data).toEqual({ record_transaction: false, amount: "800000", bought_at: expect.any(String) });
  });

  it("목표로 만들기는 확인 뒤 만든 목표로 간다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /wish-items": list({ open: [wish()], open_total: "800000" }),
      "POST /wish-items/1/goal": wish({ goal_id: 55 }),
    });
    renderPage(<WishListPage />, { route: "/wishlist" });

    await user.click(await screen.findByRole("button", { name: "목표로 만들기" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("800,000원을 목표 금액으로 '로봇청소기' 장기 목표를 만들까요?");
    await user.click(within(dialog).getByRole("button", { name: "목표로 만들기" }));

    await waitFor(() => expect(navigate).toHaveBeenCalledWith("/goals/55"));
    expect(apiWrites).toContainEqual({ method: "POST", url: "/wish-items/1/goal", data: undefined });
  });

  it("물건을 올릴 때 http가 아닌 링크는 막는다", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /wish-items": list(), "POST /wish-items": wish() });
    renderPage(<WishListPage />, { route: "/wishlist" });

    expect(await screen.findByText("아직 올린 물건이 없어요")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "물건 올리기" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText(/이름/), "캠핑 의자");
    await user.type(within(dialog).getByLabelText(/가격/), "120000");
    await user.click(within(dialog).getByRole("button", { name: "언젠가" }));
    const urlInput = within(dialog).getByLabelText(/링크/);
    await user.type(urlInput, "example.com");
    await user.click(within(dialog).getByRole("button", { name: "저장" }));
    expect(within(dialog).getByRole("alert")).toHaveTextContent("링크는 http:// 또는 https://로 시작해야 해요.");

    await user.clear(urlInput);
    await user.click(within(dialog).getByRole("button", { name: "저장" }));
    await waitFor(() => expect(apiWrites).toHaveLength(1));
    expect(apiWrites[0]).toEqual({
      method: "POST",
      url: "/wish-items",
      data: { name: "캠핑 의자", price: "120000", priority: "low", url: null, memo: null },
    });
  });

  it("목록을 못 받으면 빈 상태가 아니라 오류를 보인다", async () => {
    mockApi({ "GET /wish-items": httpError(500) });
    renderPage(<WishListPage />, { route: "/wishlist" });
    expect(await screen.findByRole("button", { name: "다시 시도" })).toBeInTheDocument();
    expect(screen.queryByText("아직 올린 물건이 없어요")).not.toBeInTheDocument();
  });
});
