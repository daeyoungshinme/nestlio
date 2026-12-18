import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Link } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { httpError, mockApi, resetApiMock } from "@/test/apiMock";
import { goal, REFERENCE_ROUTES } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const { default: GoalDetailPage } = await import("@/pages/GoalDetailPage");

const renderDetail = (id: number) => renderPage(<GoalDetailPage />, { route: `/goals/${id}`, path: "/goals/:id" });

describe("GoalDetailPage", () => {
  beforeEach(() => {
    resetApiMock();
    mockApi({
      ...REFERENCE_ROUTES,
      "GET /savings-products": [],
      "GET /notifications": { items: [], unread_count: 0 },
      "GET /financial-goals": [
        goal({ id: 7, name: "내 집 마련" }),
        goal({ id: 8, kind: "challenge", name: "배달 끊기" }),
        goal({ id: 9, name: "여행 자금" }),
      ],
    });
  });

  it("목표 요약과 월별 기록을 보여 준다", async () => {
    renderDetail(7);

    expect(await screen.findByRole("link", { name: "목표 목록" })).toHaveAttribute("href", "/goals");
    expect(screen.getAllByText("내 집 마련").length).toBeGreaterThan(0);
  });

  it("챌린지 상세도 그린다", async () => {
    renderDetail(8);
    expect((await screen.findAllByText("배달 끊기")).length).toBeGreaterThan(0);
  });

  it("다른 목표로 옮겨 가면 쓰던 응원 문구가 따라오지 않는다", async () => {
    const user = userEvent.setup();
    renderPage(
      <>
        <Link to="/goals/9">여행 자금 알림</Link>
        <GoalDetailPage />
      </>,
      { route: "/goals/7", path: "/goals/:id" },
    );
    await user.type(await screen.findByRole("textbox", { name: "응원 메시지" }), "힘내자");

    await user.click(screen.getByRole("link", { name: "여행 자금 알림" }));

    expect((await screen.findAllByText("여행 자금")).length).toBeGreaterThan(0);
    expect(screen.getByRole("textbox", { name: "응원 메시지" })).toHaveValue("");
  });

  it("없는 목표면 안내와 목록 링크를 보인다", async () => {
    renderDetail(999);

    expect(await screen.findByText("목표를 찾을 수 없어요")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "목표 목록으로" })).toHaveAttribute("href", "/goals");
  });

  it("목표를 못 불러오면 에러 상태를 보인다", async () => {
    mockApi({ "GET /financial-goals": httpError(500, "잠시 후 다시 시도해 주세요.") });
    renderDetail(7);
    expect(await screen.findByText("잠시 후 다시 시도해 주세요.")).toBeInTheDocument();
  });
});
