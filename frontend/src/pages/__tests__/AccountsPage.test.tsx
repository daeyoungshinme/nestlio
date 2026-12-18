import { screen } from "@testing-library/react";
import { Link } from "react-router-dom";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { httpError, mockApi, resetApiMock } from "@/test/apiMock";
import { account, NET_WORTH, REFERENCE_ROUTES, savingsProduct } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const { default: AccountsPage } = await import("@/pages/AccountsPage");

describe("AccountsPage", () => {
  beforeEach(() => {
    resetApiMock();
    mockApi({
      ...REFERENCE_ROUTES,
      "GET /net-worth": NET_WORTH,
      "GET /net-worth/growlio-pushes/failed": [],
      "GET /savings-products": [savingsProduct({ name: "청년 적금" })],
      "GET /accounts": [{ account: account({ name: "생활비 통장" }), balance: "2500000" }],
      "GET /cards": [],
      "GET /loans": [],
    });
  });

  it("기본으로 계좌 섹션을 펼치고 섹션 합계를 붙인다", async () => {
    renderPage(<AccountsPage />, { route: "/accounts" });

    expect(await screen.findByText("생활비 통장")).toBeInTheDocument();
    for (const section of ["통장 구성", "계좌", "저축·투자", "부동산", "대출"]) {
      expect(screen.getAllByText(section).length).toBeGreaterThan(0);
    }
    expect(screen.queryByText("청년 적금")).not.toBeInTheDocument(); // 접힌 섹션은 그리지 않는다
  });

  it("?section=으로 들어오면 그 섹션을 펼친다", async () => {
    renderPage(<AccountsPage />, { route: "/accounts?section=저축·투자" });
    expect(await screen.findByText("청년 적금", {}, { timeout: 3000 })).toBeInTheDocument(); // 섹션은 lazy 청크 — 전체 실행 부하 대비
  });

  it("이 화면에 있는 채로 ?section= 링크를 눌러도 그 섹션을 펼친다", async () => {
    const user = userEvent.setup();
    renderPage(
      <>
        <Link to="/accounts?section=저축·투자">만기 알림</Link>
        <AccountsPage />
      </>,
      { route: "/accounts" },
    );
    await screen.findByText("생활비 통장");
    expect(screen.queryByText("청년 적금")).not.toBeInTheDocument();

    await user.click(screen.getByRole("link", { name: "만기 알림" }));

    expect(await screen.findByText("청년 적금", {}, { timeout: 3000 })).toBeInTheDocument();
    expect(screen.getByText("생활비 통장")).toBeInTheDocument(); // 다른 섹션은 그대로
  });

  it("접힌 섹션을 눌러 펼친다", async () => {
    const user = userEvent.setup();
    renderPage(<AccountsPage />, { route: "/accounts" });
    await screen.findByText("생활비 통장");

    await user.click(screen.getByRole("button", { name: /저축·투자/ }));

    expect(await screen.findByText("청년 적금", {}, { timeout: 3000 })).toBeInTheDocument(); // 섹션은 lazy 청크 — 전체 실행 부하 대비
  });

  it("계좌 목록을 못 불러와도 화면의 나머지는 남는다", async () => {
    mockApi({ "GET /accounts": httpError(500, "계좌 서버 오류") });
    renderPage(<AccountsPage />, { route: "/accounts" });

    expect(await screen.findByText("계좌 서버 오류")).toBeInTheDocument();
    expect(screen.getAllByText("대출").length).toBeGreaterThan(0);
  });
});
