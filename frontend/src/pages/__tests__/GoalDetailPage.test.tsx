import { screen } from "@testing-library/react";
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
      "GET /financial-goals": [goal({ id: 7, name: "내 집 마련" }), goal({ id: 8, kind: "challenge", name: "배달 끊기" })],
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
