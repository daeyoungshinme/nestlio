import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClientMock, httpError, mockApi, resetApiMock } from "@/test/apiMock";
import { REFERENCE_ROUTES, SETTINGS } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import type { SavingsReviewOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const { default: SavingsReviewPage } = await import("@/pages/SavingsReviewPage");

const REVIEW: SavingsReviewOut = {
  year_month: "2026-06",
  spending: {
    year_month: "2026-06",
    months_analyzed: 3,
    items: [
      {
        rule_code: "trend_up",
        severity: "warning",
        category_id: 1,
        title: "식비가 평소보다 늘었어요",
        detail: "최근 3개월 평균보다 40% 많아요.",
        current_monthly_amount: "700000",
        estimated_monthly_saving: "200000",
        related: [],
      },
    ],
    total_estimated_monthly_saving: "200000",
  },
  insurance: {
    summary: {
      policies_count: 0,
      total_monthly_premium: "0",
      protection_monthly_premium: "0",
      savings_monthly_premium: "0",
      avg_monthly_income: "5000000",
      protection_income_pct: null,
      guideline_pct: 8,
      by_insured: [],
      coverage_table: [],
      top_riders: [],
    },
    findings: [],
    total_estimated_monthly_saving: "0",
  },
  total_estimated_monthly_saving: "200000",
} as SavingsReviewOut;

describe("SavingsReviewPage", () => {
  beforeEach(() => {
    resetApiMock();
    apiClientMock.apiGet.mockClear();
    mockApi({
      ...REFERENCE_ROUTES,
      "GET /settings": SETTINGS,
      "GET /reports/savings-review": REVIEW,
      "GET /insurance-policies": [],
      "GET /categories": [],
    });
  });

  it("소비 탭에 절감 여력과 후보를 보여 준다", async () => {
    renderPage(<SavingsReviewPage />, { route: "/review" });

    expect(await screen.findByText("식비가 평소보다 늘었어요")).toBeInTheDocument();
    expect(screen.getByText("월 절감 여력")).toBeInTheDocument();
  });

  it("보험 탭으로 바꾸면 달 선택을 숨긴다", async () => {
    const user = userEvent.setup();
    renderPage(<SavingsReviewPage />, { route: "/review" });
    await screen.findByText("식비가 평소보다 늘었어요");

    await user.click(screen.getByRole("tab", { name: "보험" }));

    expect(screen.getByRole("tab", { name: "보험" })).toHaveAttribute("aria-selected", "true");
    expect(screen.queryByText("식비가 평소보다 늘었어요")).not.toBeInTheDocument();
  });

  it("보험 탭은 점검 결과와 가입한 보험을 다섯 개씩만 보이고 나머지는 펼친다", async () => {
    const finding = (i: number) => ({
      rule_code: "renewal",
      severity: "info",
      title: `점검${i}`,
      detail: "",
      estimated_monthly_saving: "0",
    });
    const policy = (i: number) => ({
      id: i,
      name: `보험${i}`,
      insurer: null,
      policy_type: "health",
      insured_user_id: null,
      insured_name: null,
      premium_amount: "30000",
      payment_frequency: "monthly",
      monthly_premium: "30000",
      is_renewable: false,
      next_renewal_date: null,
      payment_end_date: null,
      coverage_end_date: null,
      coverages: [],
      riders: [],
      riders_monthly_premium: "0",
      main_monthly_premium: "30000",
      recurring_expense_id: null,
      memo: null,
      is_active: true,
      sort_order: i,
    });
    mockApi({
      "GET /reports/savings-review": {
        ...REVIEW,
        insurance: { ...REVIEW.insurance, findings: [1, 2, 3, 4, 5, 6, 7].map(finding) },
      },
      "GET /insurance-policies": [1, 2, 3, 4, 5, 6].map(policy),
    });
    const user = userEvent.setup();
    renderPage(<SavingsReviewPage />, { route: "/review?tab=보험" });

    expect(await screen.findByText("점검5")).toBeInTheDocument();
    expect(screen.queryByText("점검6")).toBeNull();
    await user.click(screen.getByRole("button", { name: "2개 더 보기" }));
    expect(screen.getByText("점검7")).toBeInTheDocument();

    expect(await screen.findByText("보험5")).toBeInTheDocument();
    expect(screen.queryByText("보험6")).toBeNull();
    await user.click(screen.getByRole("button", { name: "1개 더 보기" }));
    expect(screen.getByText("보험6")).toBeInTheDocument();
  });

  it("연말정산 탭은 절감 점검을 부르지 않는다", async () => {
    mockApi({ "GET /dashboard/card-deduction": httpError(500, "카드 공제 오류") });
    renderPage(<SavingsReviewPage />, { route: "/review?tab=연말정산" });

    expect(await screen.findByText("카드 공제 오류")).toBeInTheDocument();
    expect(apiClientMock.apiGet.mock.calls.map(([url]) => url)).not.toContain("/reports/savings-review");
  });

  it("절감 점검을 못 불러오면 에러 상태를 보인다", async () => {
    mockApi({ "GET /reports/savings-review": httpError(500, "점검 서버 오류") });
    renderPage(<SavingsReviewPage />, { route: "/review" });
    expect(await screen.findByText("점검 서버 오류")).toBeInTheDocument();
  });
});
