import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiWrites, httpError, mockApi, resetApiMock } from "@/test/apiMock";
import { goal, REFERENCE_ROUTES } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import { repeatPeriod } from "@/components/financialPlan/challengeRepeat";
import { currentDateIso } from "@/utils/date";
import type { CategoryOut } from "@/types";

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

function category(id: number, name: string): CategoryOut {
  return {
    id,
    name,
    kind: "expense",
    type: "variable",
    color: "#999999",
    is_active: true,
    is_discretionary: true,
    is_debt: false,
    is_savings: false,
    sort_order: id,
    benchmark_group: null,
    budget_rollover: false,
  } as CategoryOut;
}

// 오래전에 끝난 달 단위 챌린지 — 새 기간은 오늘 날짜에 따라 이번 달 또는 다음 달이라 기대값도 같은 함수로 만든다.
const ENDED_CAP = goal({
  id: 21,
  kind: "challenge",
  name: "배달 줄이기",
  start_date: "2020-03-01",
  target_date: "2020-03-31",
  required_amount: "300000",
  current_amount: "250000",
  progress_pct: "83",
  status: "succeeded",
  effective_status: "succeeded",
  achieved_on: "2020-04-01",
  challenge_metric: "category_cap",
  category_ids: [3, 4],
  monthly_targets: [],
} as Parameters<typeof goal>[0]);

describe("GoalsPage 챌린지 다시 하기", () => {
  beforeEach(() => {
    resetApiMock();
    mockApi({
      ...REFERENCE_ROUTES,
      "GET /savings-products": [],
      "GET /accounts": [],
      "GET /loans": [],
      "GET /financial-goals": [ENDED_CAP, goal({ id: 22, kind: "challenge", name: "진행 중 챌린지", target_date: "2999-12-31" } as Parameters<typeof goal>[0])],
      // 목록은 쓰는 카테고리만 준다 — 4번은 이제 안 써서 새 챌린지에서 빠진다.
      "GET /categories": [category(3, "배달")],
      "GET /financial-goals/cap-suggestion": {
        months_counted: 3,
        period_days: 31,
        average_amount: "280000",
        options: [
          { off_pct: 0, amount: "280000" },
          { off_pct: 10, amount: "252000" },
          { off_pct: 20, amount: "224000" },
        ],
      },
    });
  });

  it("끝난 챌린지만 다시 하기가 있고, 누르면 지난 설정으로 채운 새 챌린지를 만든다", async () => {
    const user = userEvent.setup();
    renderPage(<GoalsPage />, { route: "/goals" });
    await screen.findByText("진행 중 챌린지");
    expect(screen.queryByRole("button", { name: "다시 하기" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /달성한 목표/ }));

    const buttons = screen.getAllByRole("button", { name: "다시 하기" });
    expect(buttons).toHaveLength(1);
    await user.click(buttons[0]);

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("챌린지 다시 하기")).toBeInTheDocument();
    expect(within(dialog).getByText(/지난번 쓴 돈 250,000원 \/ 상한 300,000원 · 지켰어요/)).toBeInTheDocument();
    expect(within(dialog).getByText("쓰지 않는 카테고리 1개는 빼고 채웠어요.")).toBeInTheDocument();

    // 제안 칩으로 상한을 10% 덜 쓰는 금액으로 바꾼다.
    await user.click(await within(dialog).findByRole("button", { name: /10% 덜/ }));
    await user.click(within(dialog).getByRole("button", { name: "만들기" }));

    const period = repeatPeriod("2020-03-01", "2020-03-31", currentDateIso());
    await waitFor(() => expect(apiWrites).toHaveLength(1));
    expect(apiWrites[0]).toMatchObject({
      method: "POST",
      url: "/financial-goals",
      data: expect.objectContaining({
        kind: "challenge",
        name: "배달 줄이기",
        challenge_metric: "category_cap",
        category_ids: [3],
        required_amount: "252000",
        current_amount: "0",
        start_date: period.start_date,
        target_date: period.target_date,
      }),
    });
  });

  it("상세의 다시 하기 링크(?repeat=)는 그 챌린지로 채운 폼을 바로 연다", async () => {
    renderPage(<GoalsPage />, { route: "/goals?repeat=21" });

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("챌린지 다시 하기")).toBeInTheDocument();
    expect(within(dialog).getByDisplayValue("배달 줄이기")).toBeInTheDocument();
  });
});
