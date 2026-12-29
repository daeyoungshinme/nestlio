import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, useLocation, useNavigate } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { currentDateIso, formatDayHeader, shiftYearMonth } from "@/utils/date";
import type { EventOut, TransactionListOut, TransactionOut } from "@/types";

const fetchTransactions = vi.fn();
vi.mock("@/api/transactions", () => ({
  fetchTransactions: (...args: unknown[]) => fetchTransactions(...args),
  fetchCategoryBreakdown: vi.fn(async () => []),
  createTransaction: vi.fn(),
  updateTransaction: vi.fn(),
  deleteTransaction: vi.fn(),
  restoreDeletedTransaction: vi.fn(),
  bulkEditTransactions: vi.fn(),
  fetchEstimatedTransactions: vi.fn(async () => []),
  confirmTransactionAmount: vi.fn(),
}));
const fetchEvents = vi.fn();
vi.mock("@/api/events", () => ({
  fetchEvents: (...args: unknown[]) => fetchEvents(...args),
  createEvent: vi.fn(),
  updateEvent: vi.fn(),
  deleteEvent: vi.fn(),
  completeEvent: vi.fn(),
}));
const fetchNoSpend = vi.fn();
const fetchWeekBudget = vi.fn();
vi.mock("@/api/dashboard", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/api/dashboard")>()),
  fetchNoSpend: (...args: unknown[]) => fetchNoSpend(...args),
  fetchWeekBudget: (...args: unknown[]) => fetchWeekBudget(...args),
}));
const ME = { id: "u-1", display_name: "나" };
vi.mock("@/hooks/useReferenceData", () => {
  const ok = <T,>(data: T) => ({ data, isError: false, isLoading: false, refetch: vi.fn() });
  return {
    useCategories: () => ok([{ id: 1, name: "식비", type: "variable", is_active: true, is_savings: false }]),
    useAccounts: () => ok([]),
    useSavingsProducts: () => ok([]),
    useCards: () => ok([]),
    useLoans: () => ok([]),
    useExpenseProjects: () => ok([]),
    useTags: () => ok([]),
    useMe: () => ok(ME),
    useUsers: () => ok([ME]),
  };
});

const { default: TransactionsPage } = await import("@/pages/TransactionsPage");

const TODAY = currentDateIso();

/** 달력 칸 버튼 — 이름이 날짜("11.19 (목)")로 시작하고 뒤에 칸의 금액·미리보기가 이어 읽힌다. 거래 목록 행도
 * 날짜로 시작하므로 칸만 갖는 `aria-pressed`로 가른다. */
const dayCell = (date: string) => (name: string, el: Element) =>
  el.hasAttribute("aria-pressed") && name.startsWith(formatDayHeader(date));

function tx(overrides: Partial<TransactionOut> = {}): TransactionOut {
  return {
    id: 1,
    type: "expense",
    amount: "12000",
    transaction_date: TODAY,
    description: "점심 김밥",
    payment_method: null,
    account_id: null,
    savings_product_id: null,
    card_id: null,
    category: { id: 1, name: "식비", type: "variable", color: "#f00", is_active: true, is_savings: false },
    account: null,
    card: null,
    savings_product: null,
    user: ME,
    owner_user_id: null,
    created_at: `${TODAY}T12:00:00`,
    updated_at: `${TODAY}T12:00:00`,
    ...overrides,
  } as TransactionOut;
}

function listOut(items: TransactionOut[]): TransactionListOut {
  return {
    items,
    totals: { income: "3000000", expense: "12000", fixed: "0", variable: "12000", irregular: "0", savings: "0" },
    truncated: false,
  };
}

/** 열린 페이지에서 알림 딥링크처럼 `?date=`만 바꾸는 버튼. */
function GoToDate({ date }: { date: string }) {
  const navigate = useNavigate();
  return (
    <button type="button" onClick={() => navigate(`/transactions?date=${date}`)}>
      딥링크
    </button>
  );
}

function CurrentSearch() {
  return <p data-testid="search">{useLocation().search}</p>;
}

function renderAt(url = "/transactions", deepLinkDate?: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[url]}>
        <TransactionsPage />
        {deepLinkDate && <GoToDate date={deepLinkDate} />}
        <CurrentSearch />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  fetchTransactions.mockResolvedValue(listOut([tx()]));
  fetchEvents.mockResolvedValue({ items: [], recurring_due: [] });
  fetchNoSpend.mockResolvedValue({ year_month: TODAY.slice(0, 7), days: [], count: 0, counted_days: 0, previous: null });
  fetchWeekBudget.mockResolvedValue(null);
});

// 분할(PR M) 전 안전망 — 가계부의 월 합계·내역 목록·일정 보기·조회 실패 표시를 고정한다.
describe("TransactionsPage", () => {
  it("shows this month's totals and the transaction list", async () => {
    renderAt();

    // 캘린더 칸 미리보기 + 아래 한 달 목록 두 군데에 나온다.
    expect((await screen.findAllByText("점심 김밥")).length).toBe(2);
    expect(screen.getByText("수입")).toBeInTheDocument();
    expect(screen.getByText("300만원")).toBeInTheDocument();
    const [filters] = fetchTransactions.mock.calls[0];
    expect(filters.date_from.slice(0, 7)).toBe(TODAY.slice(0, 7));
  });

  it("이번 달을 볼 때만 요약 아래에 이번 주 쓴 생활비와 몫을 보인다", async () => {
    fetchWeekBudget.mockResolvedValue({
      basis: "average",
      week_start: TODAY,
      week_end: TODAY,
      month_budget: "900000",
      budget: "210000",
      spent: "60000",
      left: "150000",
      days_left: 1,
      daily_left: "150000",
    });
    renderAt();
    expect(await screen.findByText("이번 주 6만원 썼어요 / 이번 주 몫 21만원")).toBeInTheDocument();
    expect(screen.getByText("(지난 3개월 평균)")).toBeInTheDocument();

  });

  it("지난 달을 보면 이번 주 생활비 줄이 없다", async () => {
    fetchWeekBudget.mockResolvedValue({
      basis: "plan",
      week_start: TODAY,
      week_end: TODAY,
      month_budget: "900000",
      budget: "210000",
      spent: "60000",
      left: "150000",
      days_left: 1,
      daily_left: "150000",
    });
    renderAt(`/transactions?month=${shiftYearMonth(TODAY.slice(0, 7), -1)}`);
    await screen.findAllByText("점심 김밥");
    expect(screen.queryByText(/이번 주 .* 썼어요/)).not.toBeInTheDocument();
    expect(fetchWeekBudget).not.toHaveBeenCalled();
  });

  // 달을 상태로만 쥐어 다른 화면에 다녀오거나 새로고침하면 이번 달로 돌아갔다.
  it("opens the month from ?month= and keeps the month it moves to in the address", async () => {
    const lastMonth = shiftYearMonth(TODAY.slice(0, 7), -1);
    renderAt(`/transactions?month=${lastMonth}`);

    await screen.findAllByText("점심 김밥");
    expect(fetchTransactions.mock.calls[0][0].date_from.slice(0, 7)).toBe(lastMonth);

    fireEvent.click(screen.getByRole("button", { name: "이전 달" }));
    const twoBack = shiftYearMonth(lastMonth, -1);
    expect(screen.getByTestId("search")).toHaveTextContent(`?month=${twoBack}`);
    await vi.waitFor(() =>
      expect(fetchTransactions.mock.calls.some(([f]) => f.date_from.startsWith(twoBack))).toBe(true),
    );
  });

  it("keeps the month of a ?date= link after the link is cleared", async () => {
    const lastMonthDay = `${shiftYearMonth(TODAY.slice(0, 7), -1)}-15`;
    renderAt(`/transactions?date=${lastMonthDay}`);
    await screen.findByRole("region", { name: `${formatDayHeader(lastMonthDay)} 내역` });
    expect(screen.getByTestId("search")).toHaveTextContent(`?month=${lastMonthDay.slice(0, 7)}`);
  });

  it("한꺼번에 고치기는 지금 보이는 목록으로 열린다", async () => {
    renderAt();
    fireEvent.click(await screen.findByRole("button", { name: "한꺼번에 고치기" }));

    const dialog = screen.getByRole("dialog", { name: "한꺼번에 고치기" });
    expect(within(dialog).getByLabelText(/점심 김밥/)).toBeInTheDocument();
  });

  it("shows the schedule list for ?view=일정", async () => {
    fetchEvents.mockResolvedValue({
      items: [
        {
          id: 3,
          title: "치과",
          start_at: `${TODAY}T10:00:00`,
          occurrence_start: `${TODAY}T10:00:00`,
          frequency: "once",
          all_day: false,
          completed_at: null,
          creator: ME,
          assignee: null,
        } as unknown as EventOut,
      ],
      recurring_due: [],
    });
    renderAt("/transactions?view=일정");

    expect((await screen.findAllByText("치과")).length).toBeGreaterThan(0);
    expect(screen.queryByText("점심 김밥")).not.toBeInTheDocument();
  });

  it("puts the 내역/일정 tabs above the calendar they switch", async () => {
    renderAt();
    const dayButton = await screen.findByRole("button", { name: dayCell(TODAY) });
    const scheduleTab = screen.getByRole("tab", { name: "일정" });

    expect(scheduleTab.compareDocumentPosition(dayButton) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("narrows the list below the calendar to the selected day and toggles back to the month", async () => {
    const otherDay = `${TODAY.slice(0, 7)}-${TODAY.endsWith("-01") ? "02" : "01"}`;
    fetchTransactions.mockResolvedValue(
      listOut([tx(), tx({ id: 2, description: "다른 날 커피", transaction_date: otherDay })]),
    );
    renderAt();
    const dayButton = await screen.findByRole("button", { name: dayCell(TODAY) });
    expect(screen.getAllByText("다른 날 커피").length).toBe(2);

    fireEvent.click(dayButton);

    const detail = screen.getByRole("region", { name: `${formatDayHeader(TODAY)} 내역` });
    expect(within(detail).getByText("점심 김밥")).toBeInTheDocument();
    expect(within(detail).queryByText("다른 날 커피")).not.toBeInTheDocument();
    expect(dayButton).toHaveAttribute("aria-pressed", "true");
    // 한 달 목록은 숨는다 — 남은 "다른 날 커피"는 캘린더 칸 미리보기뿐.
    expect(screen.getAllByText("다른 날 커피").length).toBe(1);
    expect(screen.queryByPlaceholderText(/검색/)).not.toBeInTheDocument();

    fireEvent.click(dayButton);
    expect(screen.queryByRole("region", { name: `${formatDayHeader(TODAY)} 내역` })).not.toBeInTheDocument();
    expect(screen.getAllByText("다른 날 커피").length).toBe(2);
  });

  it("opens the add form for the selected day from the day detail", async () => {
    renderAt();
    fireEvent.click(await screen.findByRole("button", { name: dayCell(TODAY) }));

    fireEvent.click(screen.getByRole("button", { name: "내역 추가" }));

    expect(screen.getByRole("heading", { name: "내역 추가" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "한 달 전체" }));
    expect(screen.queryByRole("region", { name: `${formatDayHeader(TODAY)} 내역` })).not.toBeInTheDocument();
  });

  it("selects the day from ?date= and shows that day's schedule in the 일정 view", async () => {
    fetchEvents.mockResolvedValue({
      items: [
        {
          id: 3,
          title: "치과",
          start_at: `${TODAY}T10:00:00`,
          occurrence_start: `${TODAY}T10:00:00`,
          frequency: "once",
          all_day: false,
          completed_at: null,
          creator: ME,
          assignee: null,
        } as unknown as EventOut,
      ],
      recurring_due: [],
    });
    renderAt(`/transactions?view=일정&date=${TODAY}`);

    const detail = await screen.findByRole("region", { name: `${formatDayHeader(TODAY)} 일정` });
    expect(await within(detail).findByText("치과")).toBeInTheDocument();
    expect(within(detail).getByRole("button", { name: "일정 추가" })).toBeInTheDocument();
  });

  it("shows an error, not an empty list, when transactions fail to load", async () => {
    fetchTransactions.mockRejectedValue({ isAxiosError: true, response: { status: 500 } });
    renderAt();

    expect((await screen.findAllByText("내역을 불러오지 못했습니다.")).length).toBeGreaterThan(0);
    expect(screen.queryByText("해당 조건의 내역이 없어요")).not.toBeInTheDocument();
  });

  it("marks the month's no-spend days on the calendar, but not for months still to come", async () => {
    const lastMonth = shiftYearMonth(TODAY.slice(0, 7), -1);
    fetchNoSpend.mockResolvedValue({
      year_month: lastMonth,
      days: [`${lastMonth}-05`],
      count: 1,
      counted_days: 28,
      previous: null,
    });
    renderAt(`/transactions?month=${lastMonth}`);

    const noSpendDay = await screen.findByRole("button", { name: dayCell(`${lastMonth}-05`) });
    await vi.waitFor(() => expect(noSpendDay).toHaveAccessibleName(expect.stringContaining("무지출")));
    expect(screen.getByRole("button", { name: dayCell(`${lastMonth}-06`) })).not.toHaveAccessibleName(
      expect.stringContaining("무지출"),
    );
    expect(fetchNoSpend).toHaveBeenCalledWith(lastMonth);

    fetchNoSpend.mockClear();
    fireEvent.click(screen.getByRole("button", { name: "다음 달" }));
    fireEvent.click(screen.getByRole("button", { name: "다음 달" }));
    await screen.findByRole("button", { name: dayCell(`${shiftYearMonth(TODAY.slice(0, 7), 1)}-01`) });
    expect(fetchNoSpend).not.toHaveBeenCalledWith(shiftYearMonth(TODAY.slice(0, 7), 1));
  });

  it("reads the cell's amount after the date, not just the date", async () => {
    renderAt();
    const dayButton = await screen.findByRole("button", { name: dayCell(TODAY) });
    expect(dayButton).toHaveAccessibleName(expect.stringContaining("점심 김밥"));
  });

  it("keeps the search box while a day is selected with a search applied", async () => {
    renderAt();
    fireEvent.change(await screen.findByRole("searchbox", { name: "거래 내역 검색" }), { target: { value: "김밥" } });
    fireEvent.click(screen.getByRole("button", { name: dayCell(TODAY) }));

    expect(screen.getByRole("searchbox", { name: "거래 내역 검색" })).toHaveValue("김밥");
    fireEvent.click(screen.getByRole("button", { name: "검색어 지우기" }));
    expect(screen.queryByRole("searchbox", { name: "거래 내역 검색" })).not.toBeInTheDocument();
  });

  // 열린 페이지에서 ?date=로 다른 달에 들어가면, 그 달을 받기 전 이전 달 데이터로 "이 날 내역 없음"이 깜빡이면 안 된다.
  it("shows a skeleton, not an empty day, while another month loads from ?date=", async () => {
    const lastMonthDay = `${shiftYearMonth(TODAY.slice(0, 7), -1)}-15`;
    let finishLastMonth: () => void = () => {};
    fetchTransactions.mockImplementation((filters: { date_from: string }) =>
      filters.date_from.startsWith(lastMonthDay.slice(0, 7))
        ? new Promise((resolve) => {
            finishLastMonth = () =>
              resolve(listOut([tx({ id: 9, description: "지난달 영화", transaction_date: lastMonthDay })]));
          })
        : Promise.resolve(listOut([tx()])),
    );
    renderAt("/transactions", lastMonthDay);
    await screen.findAllByText("점심 김밥");

    fireEvent.click(screen.getByRole("button", { name: "딥링크" }));
    expect(screen.queryByText("이 날 내역이 없어요")).not.toBeInTheDocument();

    await act(async () => finishLastMonth());
    const detail = await screen.findByRole("region", { name: `${formatDayHeader(lastMonthDay)} 내역` });
    expect(within(detail).getByText("지난달 영화")).toBeInTheDocument();
  });

  it("searches every month from the scope toggle and says when results were cut", async () => {
    renderAt();
    fireEvent.change(await screen.findByRole("searchbox", { name: "거래 내역 검색" }), { target: { value: "김밥" } });
    fetchTransactions.mockResolvedValue({ ...listOut([tx({ description: "작년 김밥", transaction_date: "2025-03-02" })]), truncated: true });
    fireEvent.click(await screen.findByRole("button", { name: "전체 기간에서" }));

    expect(await screen.findByText("작년 김밥")).toBeInTheDocument();
    expect(screen.getByText(/최근 500건만 보여요/)).toBeInTheDocument();
    const allCall = fetchTransactions.mock.calls.find(([filters]) => filters.date_from === undefined);
    expect(allCall?.[0]).toMatchObject({ q: "김밥" });
  });
});
