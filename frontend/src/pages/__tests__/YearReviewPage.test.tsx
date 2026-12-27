import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { mockApi, resetApiMock } from "@/test/apiMock";
import { ME, PARTNER, REFERENCE_ROUTES } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import { yearReviewSeasonYear } from "@/components/review/SavingsReviewLinkCard";
import { currentYearMonth } from "@/utils/date";
import type { YearReviewOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const { default: YearReviewPage } = await import("@/pages/YearReviewPage");

const THIS_YEAR = Number(currentYearMonth().slice(0, 4));

function review(overrides: Partial<YearReviewOut> = {}): YearReviewOut {
  return {
    year: THIS_YEAR - 1,
    in_progress: false,
    end: `${THIS_YEAR - 1}-12-31`,
    months_with_records: 12,
    totals: { income: "60000000", expense: "36000000", fixed: "0", variable: "0", irregular: "0", savings: "24000000" },
    savings_investment: "12000000",
    savings_rate_pct: "40.0",
    owner_totals: [
      { owner_user_id: PARTNER.id, display_name: PARTNER.display_name, income: "30000000", expense: "6000000", savings: "0", savings_investment: "5000000" },
      { owner_user_id: ME.id, display_name: ME.display_name, income: "30000000", expense: "8000000", savings: "0", savings_investment: "7000000" },
      { owner_user_id: null, display_name: "공통", income: "0", expense: "22000000", savings: "0", savings_investment: "0" },
    ],
    biggest_expense_month: { year_month: `${THIS_YEAR - 1}-08`, expense: "5200000" },
    monthly_average_expense: "3000000",
    top_categories: [
      { category_id: 1, name: "식비", color: "#f00", type: "variable", amount: "9000000" },
      { category_id: 2, name: "주거", color: "#0f0", type: "fixed", amount: "8000000" },
    ],
    top_tags: [{ id: 7, name: "제주여행", expense: "1500000", savings: "0", income: "0", transaction_count: 12 }],
    goals_achieved: [{ goal_id: 3, name: "비상금", kind: "goal", required_amount: "10000000", achieved_on: `${THIS_YEAR - 1}-05-02` }],
    net_worth: {
      start_date: `${THIS_YEAR - 1}-01-01`,
      start: "50000000",
      end_date: `${THIS_YEAR}-01-01`,
      end: "62000000",
      change: "12000000",
    },
    settled_months: 10,
    settled_total: "1350000",
    plan: {
      sections: [
        { section: "fixed", planned: "9600000", actual: "9000000" },
        { section: "variable", planned: "3600000", actual: "4000000" },
      ],
      over_categories: [{ category_id: 1, name: "식비", budget: "3600000", actual: "4000000" }],
      unplanned_categories: [{ category_id: 5, name: "경조사", budget: "0", actual: "200000" }],
      under_categories: [{ category_id: 2, name: "주거", budget: "9600000", actual: "9000000" }],
    },
    previous_year: {
      start: `${THIS_YEAR - 2}-01-01`,
      end: `${THIS_YEAR - 2}-12-31`,
      income: "56000000",
      expense: "36400000",
      savings: "19600000",
      savings_investment: "9000000",
      savings_rate_pct: "35.0",
    },
    ...overrides,
  } as YearReviewOut;
}

describe("YearReviewPage", () => {
  beforeEach(() => {
    resetApiMock();
  });

  it("한 해 요약·각자·많이 쓴 곳·이룬 목표·순자산·정산을 보여 준다", async () => {
    mockApi({ ...REFERENCE_ROUTES, "GET /reports/year-review": ({ year }: { year: number }) => review({ year }) });
    renderPage(<YearReviewPage />, { route: `/year-review?year=${THIS_YEAR - 1}` });

    expect(await screen.findByRole("heading", { name: `${THIS_YEAR - 1}년 한눈에` })).toBeInTheDocument();
    expect(screen.getByText(/수입의 40.0%를 남겼어요/)).toBeInTheDocument();
    expect(screen.getByText("지난해 대비 수입 +400만원 · 지출 -40만원 · 저축률 35.0% → 40.0%")).toBeInTheDocument();

    const people = screen.getByRole("region", { name: "각자 한 해" });
    // 나 먼저 — 내 정보(/users/me)를 받은 뒤 정렬된다
    await waitFor(() => expect(within(people).getAllByRole("listitem")[0]).toHaveTextContent(/^나/));
    expect(within(people).getByText(/공통 지출/)).toBeInTheDocument();

    expect(screen.getByText(/가장 많이 쓴 달은 8월/)).toBeInTheDocument();
    expect(within(screen.getByRole("list", { name: "많이 쓴 카테고리" })).getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getByRole("link", { name: /#제주여행/ })).toHaveAttribute("href", expect.stringContaining("tag=7"));
    expect(screen.getByRole("link", { name: "비상금" })).toHaveAttribute("href", "/goals/3");
    expect(screen.getByRole("heading", { name: "함께 이룬 목표 1개" })).toBeInTheDocument();
    expect(screen.getByText(/부부 정산 10번/)).toBeInTheDocument();
    const plan = screen.getByRole("region", { name: "계획 대비" });
    expect(within(plan).getByText("계획 360만원 · 실제 400만원 (+40만원)")).toBeInTheDocument();
    expect(within(within(plan).getByRole("list", { name: "계획보다 많이 쓴 곳" })).getByText("+40만원")).toBeInTheDocument();
    expect(within(within(plan).getByRole("list", { name: "계획에 없던 지출" })).getByText("경조사")).toBeInTheDocument();
    expect(within(within(plan).getByRole("list", { name: "계획보다 덜 쓴 곳" })).getByText("-60만원")).toBeInTheDocument();
    expect(screen.getByText(`${THIS_YEAR - 1}-01-01 ~ ${THIS_YEAR}-01-01 기록 기준`)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: new RegExp(`${THIS_YEAR}년 계획 세우기`) })).toHaveAttribute(
      "href",
      `/plan?view=연간&year=${THIS_YEAR}`,
    );
  });

  it("몇 해 전 결산에는 새해 계획 링크를 두지 않는다", async () => {
    mockApi({ ...REFERENCE_ROUTES, "GET /reports/year-review": ({ year }: { year: number }) => review({ year }) });
    renderPage(<YearReviewPage />, { route: `/year-review?year=${THIS_YEAR - 3}` });

    expect(await screen.findByRole("heading", { name: `${THIS_YEAR - 3}년 한눈에` })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /계획 세우기/ })).not.toBeInTheDocument();
  });

  it("그해 경조사 장부를 한 칸으로 보이고, 기록이 없으면 칸이 없다", async () => {
    const gifts = {
      given_total: "300000",
      given_count: 3,
      received_total: "100000",
      received_count: 1,
      people_count: 3,
      by_kind: [
        { event_kind: "wedding" as const, count: 3, given_total: "200000", received_total: "100000" },
        { event_kind: "funeral" as const, count: 1, given_total: "100000", received_total: "0" },
      ],
    };
    mockApi({
      ...REFERENCE_ROUTES,
      "GET /reports/year-review": ({ year }: { year: number }) => review({ year, gifts: year === THIS_YEAR - 1 ? gifts : null }),
    });
    const { unmount } = renderPage(<YearReviewPage />, { route: `/year-review?year=${THIS_YEAR - 1}` });

    const section = (await screen.findByRole("heading", { name: "경조사" })).closest("section")!;
    expect(section).toHaveTextContent("낸 돈 3번300,000원");
    expect(section).toHaveTextContent("받은 돈 1번100,000원");
    expect(section).toHaveTextContent("3분과 주고받음 · 결혼식 3번 · 장례식 1번");
    expect(within(section).getByRole("link", { name: "장부 보기" })).toHaveAttribute("href", "/gifts");
    unmount();

    renderPage(<YearReviewPage />, { route: `/year-review?year=${THIS_YEAR - 2}` });
    expect(await screen.findByRole("heading", { name: `${THIS_YEAR - 2}년 한눈에` })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "경조사" })).not.toBeInTheDocument();
  });

  it("올해 결산 제목에는 집계한 마지막 날을 적는다", async () => {
    mockApi({
      ...REFERENCE_ROUTES,
      "GET /reports/year-review": review({ year: THIS_YEAR, in_progress: true, end: `${THIS_YEAR}-12-09` }),
    });
    renderPage(<YearReviewPage />, { route: `/year-review?year=${THIS_YEAR}` });

    expect(await screen.findByRole("heading", { name: `${THIS_YEAR}년 한눈에 (12월 9일까지)` })).toBeInTheDocument();
  });

  it("기록이 없는 해는 빈 상태, 앞으로의 해로는 넘어가지 않는다", async () => {
    const user = userEvent.setup();
    const asked: number[] = [];
    mockApi({
      ...REFERENCE_ROUTES,
      "GET /reports/year-review": ({ year }: { year: number }) => {
        asked.push(year);
        return review({ year, in_progress: year === THIS_YEAR, months_with_records: 0 });
      },
    });
    renderPage(<YearReviewPage />, { route: `/year-review?year=${THIS_YEAR + 3}` });

    expect(await screen.findByText(`${THIS_YEAR}년에는 기록이 없어요`)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "다음 해" }));
    expect(screen.getByText(`${THIS_YEAR}년`)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "이전 해" }));
    expect(await screen.findByText(`${THIS_YEAR - 1}년에는 기록이 없어요`)).toBeInTheDocument();
    expect(asked).not.toContain(THIS_YEAR + 1);
  });
});

describe("yearReviewSeasonYear", () => {
  it("12월은 올해, 1월은 지난해, 그 밖엔 없음", () => {
    expect(yearReviewSeasonYear("2026-12")).toBe(2026);
    expect(yearReviewSeasonYear("2027-01")).toBe(2026);
    expect(yearReviewSeasonYear("2026-06")).toBeNull();
  });
});
