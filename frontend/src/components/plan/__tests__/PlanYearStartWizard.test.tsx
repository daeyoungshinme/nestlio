import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiWrites, mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import type { AnnualPlanSeedCandidateOut, AnnualPlanSeedPreviewOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);
const toast = vi.fn();
vi.mock("@/utils/toast", () => ({ toast: (...args: unknown[]) => toast(...args) }));

const { default: PlanYearStartWizard } = await import("@/components/plan/PlanYearStartWizard");

function candidate(overrides: Partial<AnnualPlanSeedCandidateOut>): AnnualPlanSeedCandidateOut {
  return {
    key: "category:1",
    section: "variable",
    name: "식비",
    category_id: 1,
    owner_user_id: null,
    recurring_linked: false,
    months: 12,
    year_months: Array.from({ length: 12 }, (_, i) => `2027-${String(i + 1).padStart(2, "0")}`),
    monthly_average: "300000",
    year_total: "3600000",
    ...overrides,
  };
}

function preview(overrides: Partial<AnnualPlanSeedPreviewOut> = {}): AnnualPlanSeedPreviewOut {
  return {
    year: 2027,
    source: "recent_year_average",
    has_items: false,
    items: [
      candidate({ key: "category:9", section: "income", name: "월급", monthly_average: "4000000", year_total: "48000000" }),
      candidate({ key: "category:2", section: "fixed", name: "월세", monthly_average: "800000", year_total: "9600000" }),
      candidate({ key: "category:1" }),
      candidate({
        key: "category:3",
        section: "irregular",
        name: "명절비",
        months: 2,
        year_months: ["2027-02", "2027-09"],
        monthly_average: "600000",
        year_total: "1200000",
      }),
    ],
    ...overrides,
  };
}

beforeEach(() => {
  resetApiMock();
  vi.clearAllMocks();
});

describe("PlanYearStartWizard", () => {
  it("방법을 고르면 만들 항목을 미리 보여 주고, 고른 항목만 넣는다", async () => {
    const user = userEvent.setup();
    const asked: unknown[] = [];
    mockApi({
      "GET /annual-plan/seed-preview": (params: unknown) => {
        asked.push(params);
        return preview();
      },
      "POST /annual-plan/seed": { year: 2027, items: [] },
    });
    renderPage(<PlanYearStartWizard year={2027} />);

    await user.click(screen.getByRole("button", { name: /최근 1년 평균으로 채우기/ }));

    expect(await screen.findByRole("checkbox", { name: /월세/ })).toBeChecked();
    expect(asked).toEqual([{ year: 2027, source: "recent_year_average" }]);
    const irregular = within(screen.getByRole("group", { name: "비정기지출" }));
    expect(irregular.getByText("2·9월")).toBeInTheDocument();
    expect(irregular.getByText(/연 1,200,000원/)).toBeInTheDocument();
    // 목돈은 열두 달로 나눠 한 달 평균에 든다: 월세 80만 + 식비 30만 + 명절비 10만
    expect(screen.getByText(/수입 400만원 · 지출 120만원/)).toBeInTheDocument();

    await user.click(screen.getByRole("checkbox", { name: /명절비/ }));
    await user.click(screen.getByRole("checkbox", { name: /식비/ }));
    expect(screen.getByText(/수입 400만원 · 지출 80만원/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "고른 2개로 2027년 계획 만들기" }));

    await waitFor(() => expect(toast).toHaveBeenCalledWith(expect.stringContaining("2027년 계획 초안"), "success"));
    expect(apiWrites).toContainEqual(
      expect.objectContaining({
        method: "POST",
        url: "/annual-plan/seed",
        data: { year: 2027, source: "recent_year_average", keys: ["category:9", "category:2"] },
      }),
    );
  });

  it("가져올 항목이 없으면 안내하고, 뒤로 가서 다른 방법을 고를 수 있다", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /annual-plan/seed-preview": preview({ items: [] }) });
    renderPage(<PlanYearStartWizard year={2027} />);

    await user.click(screen.getByRole("button", { name: /작년 계획 이어가기/ }));
    expect(await screen.findByText(/가져올 항목이 없어요/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "다른 방법 고르기" }));
    expect(screen.getByRole("button", { name: /반복 거래로 채우기/ })).toBeInTheDocument();
  });

  it("하나도 고르지 않으면 만들 수 없다", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /annual-plan/seed-preview": preview({ items: [candidate({})] }) });
    renderPage(<PlanYearStartWizard year={2027} />);

    await user.click(screen.getByRole("button", { name: /최근 3개월 평균으로 채우기/ }));
    await user.click(await screen.findByRole("checkbox", { name: /식비/ }));

    expect(screen.getByRole("button", { name: "고른 0개로 2027년 계획 만들기" })).toBeDisabled();
  });
});
