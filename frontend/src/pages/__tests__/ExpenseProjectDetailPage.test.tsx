import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiWrites, httpError, mockApi, resetApiMock } from "@/test/apiMock";
import { ME, PARTNER, REFERENCE_ROUTES } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import { useAuthStore } from "@/stores/authStore";
import type { ExpenseProjectDetailOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);
const toast = vi.fn();
vi.mock("@/utils/toast", () => ({ toast: (...args: unknown[]) => toast(...args) }));

const { default: ExpenseProjectDetailPage } = await import("@/pages/ExpenseProjectDetailPage");

function project(overrides: Partial<ExpenseProjectDetailOut> = {}): ExpenseProjectDetailOut {
  return {
    id: 3,
    name: "결혼 준비",
    is_active: true,
    total_budget: "10000000",
    total_spent: "2500000",
    transaction_count: 2,
    has_transactions: true,
    items: [
      { id: 31, name: "스드메", budget_amount: "3000000", spent: "2000000", transaction_count: 1, has_transactions: true },
      { id: 32, name: "예식장", budget_amount: "7000000", spent: "500000", transaction_count: 1, has_transactions: true },
    ],
    owners: [
      { owner_user_id: ME.id, display_name: ME.display_name, amount: "2000000" },
      { owner_user_id: PARTNER.id, display_name: PARTNER.display_name, amount: "500000" },
    ],
    transactions: [],
    ...overrides,
  };
}

function render(detail: ExpenseProjectDetailOut | Error, route = "/expense-projects/3") {
  mockApi({
    ...REFERENCE_ROUTES,
    "GET /categories": [],
    "GET /accounts": [],
    "GET /savings-products": [],
    "GET /expense-projects/3": detail,
    "POST /expense-projects/3/archive": { ...project(), is_active: false },
  });
  renderPage(<ExpenseProjectDetailPage />, { route, path: "/expense-projects/:id" });
}

describe("ExpenseProjectDetailPage", () => {
  beforeEach(() => {
    resetApiMock();
    toast.mockReset();
    useAuthStore.setState({ userId: ME.id });
  });

  it("외화로 낸 돈을 통화별로 한 줄 보이고, 없으면 줄을 그리지 않는다", async () => {
    render(
      project({
        foreign_totals: [
          { currency: "USD", amount: "120.00" },
          { currency: "JPY", amount: "42000.00" },
        ],
      }),
    );
    expect(await screen.findByText("외화로 낸 돈 $120 · ¥42,000")).toBeInTheDocument();
  });

  it("외화 합계가 없으면(옛 응답 포함) 외화 줄이 없다", async () => {
    render(project());
    expect(await screen.findByText("결혼 준비")).toBeInTheDocument();
    expect(screen.queryByText(/외화로 낸 돈/)).toBeNull();
  });

  it("총액·사람별 합계·항목을 보이고, 거래가 있으면 삭제 대신 보관하게 한다", async () => {
    render(project());

    expect(await screen.findByText("결혼 준비")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "누가 냈는지" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "스드메" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "예식장" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "묶음 삭제" }));
    // 눌러도 막힌 이유를 알린다 — 확인 창은 열지 않는다(서버가 409로 거절).
    expect(toast).toHaveBeenCalledWith(expect.stringContaining("거래가 묶여 있어 삭제할 수 없어요"), "info");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("예산을 정하지 않은 항목의 지출이 총예산 막대에 섞이면 밝힌다", async () => {
    render(
      project({
        total_budget: "3000000",
        total_spent: "3500000",
        items: [
          { id: 31, name: "스드메", budget_amount: "3000000", spent: "2000000", transaction_count: 1, has_transactions: true },
          { id: 32, name: "기타", budget_amount: "0", spent: "1500000", transaction_count: 1, has_transactions: true },
        ],
      }),
    );

    expect(await screen.findByText("예산을 정하지 않은 항목에서 쓴 1,500,000원도 들어 있어요.")).toBeInTheDocument();
  });

  it("보관하면 서버에 보관을 요청한다", async () => {
    const user = userEvent.setup();
    render(project());

    await user.click(await screen.findByRole("button", { name: "보관" }));
    await waitFor(() =>
      expect(apiWrites).toEqual([{ method: "POST", url: "/expense-projects/3/archive", data: undefined }]),
    );
  });

  it("보관된 묶음은 '보관 해제'를 보이고 항목에 지출을 더할 수 없다", async () => {
    const user = userEvent.setup();
    render(project({ is_active: false }));

    expect(await screen.findByText("결혼 준비 (보관됨)")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "보관 해제" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /스드메/ }));
    expect(screen.queryByRole("button", { name: "스드메 지출 추가" })).not.toBeInTheDocument();
  });

  it("진행 중 묶음은 항목을 펼쳐 그 항목으로 지출을 추가할 수 있다", async () => {
    const user = userEvent.setup();
    render(project());

    await user.click(await screen.findByRole("button", { name: /스드메/ }));
    expect(screen.getByRole("button", { name: "스드메 지출 추가" })).toBeInTheDocument();
  });

  it("없는 묶음(404)이면 오류 대신 목록으로 가는 안내를 보인다", async () => {
    render(httpError(404, "없음"));

    expect(await screen.findByText("지출 묶음을 찾을 수 없어요")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "지출 묶음 목록으로" })).toHaveAttribute("href", "/expense-projects");
  });

  it("잘못된 주소(숫자 아님)도 같은 안내를 보인다", async () => {
    render(project(), "/expense-projects/abc");
    expect(await screen.findByText("지출 묶음을 찾을 수 없어요")).toBeInTheDocument();
  });

  it("서버 오류면 오류 상태를 보인다", async () => {
    render(httpError(500, "묶음 서버 오류"));
    expect(await screen.findByText("묶음 서버 오류")).toBeInTheDocument();
  });
});
