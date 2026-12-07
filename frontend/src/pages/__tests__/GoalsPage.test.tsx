import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { httpError, mockApi, resetApiMock } from "@/test/apiMock";
import { goal, REFERENCE_ROUTES } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const { default: GoalsPage } = await import("@/pages/GoalsPage");

describe("GoalsPage", () => {
  beforeEach(() => {
    resetApiMock();
    mockApi({ ...REFERENCE_ROUTES, "GET /savings-products": [], "GET /accounts": [], "GET /loans": [] });
  });

  it("진행 중인 목표와 달성한 목표를 나눠 보여 준다", async () => {
    mockApi({
      "GET /financial-goals": [
        goal({ id: 1, name: "내 집 마련" }),
        goal({ id: 2, name: "여행", priority: 2 }),
        goal({ id: 3, name: "비상금 채우기", achieved_on: "2026-06-30", progress_pct: "100", current_amount: "10000000" }),
      ],
    });
    renderPage(<GoalsPage />, { route: "/goals" });

    expect(await screen.findByText("내 집 마련")).toBeInTheDocument();
    expect(screen.getByText("여행")).toBeInTheDocument();
    expect(screen.getByText("총 3개")).toBeInTheDocument();
    expect(screen.getByText("달성한 목표")).toBeInTheDocument();
  });

  it("정렬 탭을 바꿀 수 있다", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /financial-goals": [goal({ id: 1, name: "내 집 마련" }), goal({ id: 2, name: "여행", priority: 2 })] });
    renderPage(<GoalsPage />, { route: "/goals" });
    await screen.findByText("내 집 마련");

    const tabs = screen.getAllByRole("tab");
    const other = tabs.find((t) => t.getAttribute("aria-selected") !== "true")!;
    await user.click(other);

    expect(other).toHaveAttribute("aria-selected", "true");
  });

  it("목표가 없으면 빈 상태를 보이고 목표 추가 폼을 연다", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /financial-goals": [] });
    renderPage(<GoalsPage />, { route: "/goals" });

    expect(await screen.findByText("등록된 재무목표가 없어요")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "목표 추가" }));
    expect(within(screen.getByRole("dialog")).getByText("목표 추가")).toBeInTheDocument();
  });

  it("목표를 못 불러오면 에러 상태를 보인다", async () => {
    mockApi({ "GET /financial-goals": httpError(500, "잠시 후 다시 시도해 주세요.") });
    renderPage(<GoalsPage />, { route: "/goals" });

    expect(await screen.findByText("잠시 후 다시 시도해 주세요.")).toBeInTheDocument();
    expect(screen.queryByText("등록된 재무목표가 없어요")).not.toBeInTheDocument();
  });
});
