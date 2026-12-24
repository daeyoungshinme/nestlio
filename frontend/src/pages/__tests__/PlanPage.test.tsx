import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { httpError, mockApi, resetApiMock } from "@/test/apiMock";
import { REFERENCE_ROUTES } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import { currentYearMonth } from "@/utils/date";
import { formatYearMonth } from "@/utils/format";
import { LAZY_CHUNK_WAIT } from "@/test/timeouts";
import type { AnnualPlanListOut, CashflowPlanListOut, SavingsProductAnnualPlanListOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const { default: PlanPage } = await import("@/pages/PlanPage");

const section = (planned: string) => ({ planned, actual: null, pct: null, status: null, suggested_amount: null });

const MONTH_PLAN = ((params: Record<string, unknown> | undefined) => ({
  year_month: params?.year_month,
  prev_month: "2026-06",
  next_month: "2026-08",
  items: [
    {
      id: 1,
      section: "fixed",
      year_month: params?.year_month,
      owner_user_id: null,
      name: "월세",
      amount: "800000",
      category_id: null,
      category_name: null,
      category_color: null,
      sort_order: 0,
      installment_no: null,
      installment_total: null,
      installment_total_amount: null,
      recurring_expense_id: null,
      recurring_active: null,
      spans_multiple_months: false,
    },
  ],
  summary: {
    income: section("4000000"),
    fixed: section("800000"),
    variable: section("0"),
    irregular: section("0"),
    expense_total: "800000",
    available: "3200000",
  },
  category_budgets: [],
})) as unknown as (params: Record<string, unknown> | undefined) => CashflowPlanListOut;

const annualSection = (name: string) => ({
  section: name,
  elapsed_months: 6,
  annual_target: "0",
  target_to_date: "0",
  actual: "0",
  pct: null,
  annual_pct: null,
  status: null,
  monthly: [],
});
const EMPTY_YEAR = ((params: Record<string, unknown> | undefined) => ({
  year: params?.year,
  items: [],
  summary: {
    income: annualSection("income"),
    fixed: annualSection("fixed"),
    variable: annualSection("variable"),
    irregular: annualSection("irregular"),
    expense_total: "0",
    available: "0",
  },
  category_budgets: [],
})) as unknown as (params: Record<string, unknown> | undefined) => AnnualPlanListOut;

const savingsGroup = { annual_target: "0", target_to_date: "0", actual: null, pct: null, annual_pct: null, status: null };
const EMPTY_SAVINGS_YEAR = ((params: Record<string, unknown> | undefined) => ({
  year: params?.year,
  elapsed_months: 6,
  items: [],
  savings: savingsGroup,
  investment: savingsGroup,
})) as unknown as (params: Record<string, unknown> | undefined) => SavingsProductAnnualPlanListOut;

describe("PlanPage", () => {
  beforeEach(() => {
    resetApiMock();
    mockApi({
      ...REFERENCE_ROUTES,
      "GET /categories": [],
      "GET /cashflow-plan": MONTH_PLAN,
      "GET /savings-products/plan": {
        items: [],
        savings: { planned: "300000", actual: null, pct: null, status: null },
        investment: { planned: "0", actual: null, pct: null, status: null },
      },
      "GET /annual-plan": EMPTY_YEAR,
      "GET /savings-products/annual-plan": EMPTY_SAVINGS_YEAR,
    });
  });

  it("기본은 이번 달 보기이고 섹션을 요약한다", async () => {
    renderPage(<PlanPage />, { route: "/plan" });

    expect(await screen.findByRole("button", { name: /고정지출/ })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "이번 달" })).toHaveAttribute("aria-selected", "true");
    for (const label of ["수입", "변동지출", "비정기지출", "저축·투자"]) {
      expect(screen.getByRole("button", { name: new RegExp(label) })).toBeInTheDocument();
    }
  });

  it("연간 탭으로 바꾸면 계획이 없는 해는 새해 시작 안내를 보인다", async () => {
    const user = userEvent.setup();
    renderPage(<PlanPage />, { route: "/plan" });
    await screen.findByRole("button", { name: /고정지출/ });

    await user.click(screen.getByRole("tab", { name: "연간" }));

    expect(screen.getByRole("tab", { name: "연간" })).toHaveAttribute("aria-selected", "true");
    expect(await screen.findByText(/년 계획을 시작해요/, {}, LAZY_CHUNK_WAIT)).toBeInTheDocument();
    expect(screen.getByText(/실적 분석/)).toBeInTheDocument();
  });

  it("연말 결산의 새해 계획 링크(?year=)로 들어오면 그해를 연다", async () => {
    renderPage(<PlanPage />, { route: "/plan?view=연간&year=2030" });

    expect(await screen.findByText("2030년 계획을 시작해요", {}, LAZY_CHUNK_WAIT)).toBeInTheDocument();
  });

  it("넘긴 해는 이번 달 탭에 다녀와도 그대로다", async () => {
    const user = userEvent.setup();
    renderPage(<PlanPage />, { route: "/plan?view=연간&year=2030" });
    await screen.findByText("2030년 계획을 시작해요", {}, LAZY_CHUNK_WAIT);

    await user.click(screen.getByRole("button", { name: "다음 해" }));
    expect(await screen.findByText("2031년 계획을 시작해요")).toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: "이번 달" }));
    await screen.findByRole("button", { name: /고정지출/ });
    await user.click(screen.getByRole("tab", { name: "연간" }));
    expect(await screen.findByText("2031년 계획을 시작해요", {}, LAZY_CHUNK_WAIT)).toBeInTheDocument();
  });

  it("주소의 ?month=로 들어오면 그 달 계획을 연다 — 가계부에 다녀오거나 새로고침해도 고른 달이 남는다", async () => {
    renderPage(<PlanPage />, { route: "/plan?view=이번 달&month=2025-03" });

    expect((await screen.findAllByText("2025년 3월")).length).toBeGreaterThan(0);
  });

  it("?month=가 달 형식이 아니면 이번 달을 연다", async () => {
    renderPage(<PlanPage />, { route: "/plan?view=이번 달&month=2025-13" });

    await screen.findByRole("button", { name: /고정지출/ });
    expect(screen.queryByText("2025년 13월")).not.toBeInTheDocument();
    expect(screen.getAllByText(formatYearMonth(currentYearMonth())).length).toBeGreaterThan(0);
  });

  it("연간 계획을 못 불러오면 다시 시도할 수 있는 에러 상태를 보인다", async () => {
    mockApi({ "GET /annual-plan": httpError(500) });
    renderPage(<PlanPage />, { route: "/plan?view=연간" });

    expect(await screen.findByText("불러오지 못했습니다")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "다시 시도" })).toBeInTheDocument();
  });

  it("이번 달 계획을 못 불러오면 에러 상태를 보인다", async () => {
    mockApi({ "GET /cashflow-plan": httpError(500, "계획 서버 오류") });
    renderPage(<PlanPage />, { route: "/plan" });
    expect(await screen.findByText("계획 서버 오류")).toBeInTheDocument();
  });
});
