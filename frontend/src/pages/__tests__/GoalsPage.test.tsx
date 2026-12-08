import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiWrites, httpError, mockApi, resetApiMock } from "@/test/apiMock";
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

  it("보관한 목표는 접힌 보관함에만 있고, 진행 중 목표가 없으면 다 달성했다고 알린다", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /financial-goals": [goal({ id: 4, name: "지난 여행", archived_at: "2026-07-01T00:00:00" })] });
    renderPage(<GoalsPage />, { route: "/goals" });

    expect(await screen.findByText(/모든 목표를 달성했어요/)).toBeInTheDocument();
    expect(screen.queryByText("지난 여행")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /보관함/ }));
    expect(screen.getByText("지난 여행")).toBeInTheDocument();
  });

  it("목표 상세의 '다음 목표 만들기'(?new=goal)는 새 목표 폼을 바로 연다", async () => {
    mockApi({ "GET /financial-goals": [goal({ id: 1, name: "내 집 마련" })] });
    renderPage(<GoalsPage />, { route: "/goals?new=goal" });

    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    expect(within(screen.getByRole("dialog")).getByText("목표 추가")).toBeInTheDocument();
  });

  it("삭제는 확인을 거쳐 그 목표만 지운다", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /financial-goals": [goal({ id: 7, name: "내 집 마련" })] });
    renderPage(<GoalsPage />, { route: "/goals" });
    await screen.findByText("내 집 마련");

    await user.click(screen.getByRole("button", { name: "삭제" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: /삭제|확인/ }));

    await waitFor(() => expect(apiWrites).toEqual([{ method: "DELETE", url: "/financial-goals/7", data: undefined }]));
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
