import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import RecurringManageSheet from "@/components/transactions/RecurringManageSheet";
import { apiWrites, mockApi, resetApiMock } from "@/test/apiMock";
import { account } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import type { CategoryOut, RecurringOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const HOUSING: CategoryOut = {
  id: 3,
  name: "주거",
  kind: "expense",
  type: "fixed",
  color: "#64748b",
  is_active: true,
  is_discretionary: false,
  is_debt: false,
  is_savings: false,
  sort_order: 0,
  benchmark_group: null,
  budget_rollover: false,
};

const BILL: RecurringOut = {
  id: 7,
  name: "관리비",
  category_id: HOUSING.id,
  amount: "200000.00",
  amount_varies: true,
  type: "expense",
  frequency: "monthly",
  day_of_month: 5,
  days_of_month: null,
  start_date: "2026-05-05",
  end_date: null,
  reminder_days_before: 3,
  next_due_date: "2026-09-05",
  is_active: true,
  savings_product_id: null,
  account_id: null,
  card_id: null,
  owner_user_id: null,
  payment_method: null,
  tags: [],
  category: HOUSING,
};

afterEach(() => resetApiMock());

describe("RecurringManageSheet", () => {
  // 예상 금액이 실제와 벌어진 반복거래는 최근 평균을 보여 주고 한 번에 바꾼다.
  it("offers the recent actual average as the expected amount", async () => {
    mockApi({
      "GET /recurring": { items: [BILL], upcoming: [] },
      "GET /recurring/amount-suggestions": [
        { recurring_id: 7, name: "관리비", amount: "200000.00", suggested_amount: "185000", sample_count: 3 },
      ],
      "PUT /recurring/7": { ...BILL, amount: "185000.00" },
    });
    renderPage(<RecurringManageSheet categories={[HOUSING]} onClose={() => {}} />);

    expect(await screen.findByText("최근 3번 실제 평균 185,000원")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "예상 금액으로" }));

    await waitFor(() =>
      expect(apiWrites).toContainEqual({ method: "PUT", url: "/recurring/7", data: { amount: "185000" } }),
    );
  });

  it("켜진 반복 내역을 한 달 기준으로 더해 보여 준다", async () => {
    const yearly = { ...BILL, id: 8, name: "자동차세", amount: "240000.00", amount_varies: false, frequency: "yearly" as const };
    const salary = { ...BILL, id: 9, name: "월급", amount: "3000000.00", amount_varies: false, type: "income" as const };
    const stopped = { ...BILL, id: 10, name: "헬스", amount: "70000.00", is_active: false };
    mockApi({
      "GET /recurring": { items: [BILL, yearly, salary, stopped], upcoming: [] },
      "GET /recurring/amount-suggestions": [],
    });
    renderPage(<RecurringManageSheet categories={[HOUSING]} onClose={() => {}} />);

    // 관리비 200,000 + 자동차세 240,000 ÷ 12 — 중지한 헬스는 빼고, 매년·예상 금액이 섞여 어림값
    expect(await screen.findByText("한 달로 치면 나가는 돈 220,000원 · 들어오는 돈 3,000,000원")).toBeInTheDocument();
    expect(screen.getByText(/매년은 12로 나눠 셌고/)).toBeInTheDocument();
    // 줄마다 며칠·몇 월에 나가는지
    expect(screen.getByText("매년 9월 5일")).toBeInTheDocument();
    expect(screen.getAllByText("매월 5일").length).toBeGreaterThan(0);
  });

  // 부부면 반복 내역이 20~30개라 한 줄로 쭉 그리면 화면 서너 장 — 흐름별 묶음으로 나누고 많으면 접는다.
  it("켜진 반복 내역을 나가는 돈·저축·들어오는 돈으로 묶고, 10건이 넘으면 접되 손볼 줄이 든 묶음은 펼친다", async () => {
    const bills = Array.from({ length: 11 }, (_, i) => ({
      ...BILL,
      id: 100 + i,
      name: `고정비${i}`,
      amount: "10000.00",
      amount_varies: false,
      account_id: 1,
    }));
    const salary = {
      ...BILL,
      id: 9,
      name: "월급",
      amount: "3000000.00",
      amount_varies: false,
      type: "income" as const,
      account_id: 1,
      skipped_due_date: "2026-08-25",
    };
    mockApi({
      "GET /recurring": { items: [...bills, salary], upcoming: [] },
      "GET /recurring/amount-suggestions": [],
      "GET /accounts": [{ account: account({ id: 1 }), balance: "500000" }],
    });
    renderPage(<RecurringManageSheet categories={[HOUSING]} onClose={() => {}} />);

    const expenseHeader = await screen.findByRole("button", { name: /나가는 돈 11건/ });
    expect(expenseHeader).toHaveTextContent("한 달 11만원");
    expect(expenseHeader).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("고정비0")).not.toBeInTheDocument();
    // 건너뛴 회차가 있는 월급은 위 안내를 보고 찾을 수 있게 펼친 채
    expect(screen.getByRole("button", { name: /들어오는 돈 1건/ })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("월급")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^저축/ })).not.toBeInTheDocument();

    fireEvent.click(expenseHeader);
    expect(screen.getByText("고정비0")).toBeInTheDocument();
  });

  it("주말·공휴일로 옮겨 적는 날과 규칙을 보여 준다", async () => {
    const shifted = { ...BILL, next_due_date: "2026-08-15", next_post_date: "2026-08-18", holiday_rule: "next" as const };
    mockApi({ "GET /recurring": { items: [shifted], upcoming: [] }, "GET /recurring/amount-suggestions": [] });
    renderPage(<RecurringManageSheet categories={[HOUSING]} onClose={() => {}} />);

    expect(await screen.findByText(/다음 예정일 2026-08-18/)).toHaveTextContent("휴일이라 옮김");
    expect(screen.getByText("매월 5일 · 휴일이면 다음 평일에")).toBeInTheDocument();
  });

  it("줄마다 그 반복 내역으로 적힌 내역을 가계부 전체 기간 검색으로 연다", async () => {
    const onClose = vi.fn();
    mockApi({ "GET /recurring": { items: [BILL], upcoming: [] }, "GET /recurring/amount-suggestions": [] });
    renderPage(<RecurringManageSheet categories={[HOUSING]} onClose={onClose} />);

    const link = await screen.findByRole("link", { name: "관리비 적힌 내역 보기" });
    expect(link).toHaveAttribute("href", "/transactions?q=%EA%B4%80%EB%A6%AC%EB%B9%84");
    fireEvent.click(link);
    expect(onClose).toHaveBeenCalled();
  });

  it("shows no suggestion when there is none", async () => {
    mockApi({ "GET /recurring": { items: [BILL], upcoming: [] }, "GET /recurring/amount-suggestions": [] });
    renderPage(<RecurringManageSheet categories={[HOUSING]} onClose={() => {}} />);

    expect(await screen.findByText("관리비")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "예상 금액으로" })).not.toBeInTheDocument();
  });

  const mockWith = (item: RecurringOut) =>
    mockApi({
      "GET /recurring": { items: [item], upcoming: [] },
      "GET /recurring/amount-suggestions": [],
      "GET /accounts": [{ account: account({ id: 4 }), balance: "500000" }],
      "GET /cards": [],
      "PUT /recurring/7": { ...item, account_id: 4 },
    });

  it("picks the account of an unassigned item in place", async () => {
    mockWith(BILL);
    renderPage(<RecurringManageSheet categories={[HOUSING]} onClose={() => {}} />);

    const select = await screen.findByRole("combobox", { name: "관리비 통장" });
    expect(screen.getByText(/정해지지 않은 반복 내역이 1건/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "정하기" })).toBeDisabled();
    fireEvent.change(select, { target: { value: "4" } });
    fireEvent.click(screen.getByRole("button", { name: "정하기" }));

    await waitFor(() =>
      expect(apiWrites).toContainEqual({ method: "PUT", url: "/recurring/7", data: { account_id: 4 } }),
    );
  });

  it("also drops a deactivated card, which would make the server keep the old account", async () => {
    mockWith({ ...BILL, card_id: 9 });
    renderPage(<RecurringManageSheet categories={[HOUSING]} onClose={() => {}} />);

    fireEvent.change(await screen.findByRole("combobox", { name: "관리비 통장" }), { target: { value: "4" } });
    fireEvent.click(screen.getByRole("button", { name: "정하기" }));
    await waitFor(() =>
      expect(apiWrites).toContainEqual({
        method: "PUT",
        url: "/recurring/7",
        data: { card_id: null, account_id: 4 },
      }),
    );
  });
});

describe("RecurringManageSheet 주말·공휴일 옮겨 적기 권유", () => {
  afterEach(() => window.localStorage.clear());
  const plain = { ...BILL, amount_varies: false, holiday_rule: "none" as const, account_id: 11 };
  const rent = { ...plain, id: 21, name: "월세", amount: "800000.00", payment_method: "transfer" as const };
  const salary = { ...plain, id: 22, name: "월급", amount: "3000000.00", type: "income" as const };
  const phone = { ...plain, id: 23, name: "통신비", amount: "55000.00", card_id: 5 };
  const mock = () =>
    mockApi({
      "GET /recurring": { items: [rent, salary, phone], upcoming: [] },
      "GET /recurring/amount-suggestions": [],
      "PUT /recurring/21": { ...rent, holiday_rule: "next" },
    });

  it("통장으로 오가는 것만 골라 권하고, 고른 것만 바꾼다", async () => {
    mock();
    renderPage(<RecurringManageSheet categories={[HOUSING]} onClose={() => {}} />);

    expect(await screen.findByText(/통장으로 오가는 반복 내역 2건이/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "골라서 맞추기" }));
    expect(screen.getByRole("checkbox", { name: /월세/ })).toBeChecked(); // 권한 것은 미리 골라 둔다
    expect(screen.queryByRole("checkbox", { name: /통신비/ })).not.toBeInTheDocument(); // 카드는 주말에도 그날
    fireEvent.click(screen.getByRole("checkbox", { name: /월급/ }));
    fireEvent.click(screen.getByRole("button", { name: "1건 옮겨 적기" }));

    await waitFor(() =>
      expect(apiWrites).toEqual([{ method: "PUT", url: "/recurring/21", data: { holiday_rule: "next" } }]),
    );
    // 고르지 않은 월급은 다시 권하지 않는다
    expect(window.localStorage.getItem("nestlio:holidayRuleNudgeDismissed")).toBe("[22]");
  });

  it("괜찮아요를 누르면 숨기고 다시 열어도 권하지 않는다", async () => {
    mock();
    const { unmount } = renderPage(<RecurringManageSheet categories={[HOUSING]} onClose={() => {}} />);
    fireEvent.click(await screen.findByRole("button", { name: "괜찮아요" }));
    expect(screen.queryByText(/통장으로 오가는 반복 내역/)).not.toBeInTheDocument();
    unmount();

    renderPage(<RecurringManageSheet categories={[HOUSING]} onClose={() => {}} />);
    await screen.findByText("월세");
    expect(screen.queryByText(/통장으로 오가는 반복 내역/)).not.toBeInTheDocument();
  });
});

describe("RecurringManageSheet 건너뛴 회차", () => {
  it("건너뛴 회차를 되살린다", async () => {
    mockApi({
      "GET /recurring": { items: [{ ...BILL, skipped_due_date: "2026-08-05" }], upcoming: [] },
      "GET /recurring/amount-suggestions": [],
      "POST /recurring/7/unskip": { ...BILL, next_due_date: "2026-08-05" },
    });
    renderPage(<RecurringManageSheet categories={[HOUSING]} onClose={() => {}} />);

    expect(await screen.findByText("2026-08-05 회차는 자동으로 적지 않아요")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "관리비 건너뛴 회차 되살리기" }));

    await waitFor(() =>
      expect(apiWrites).toContainEqual({ method: "POST", url: "/recurring/7/unskip", data: { due_date: "2026-08-05" } }),
    );
  });
});

describe("RecurringManageSheet 등록 후보", () => {
  it("매달 적는 내역을 채워진 폼으로 열어 그대로 등록한다", async () => {
    mockApi({
      "GET /recurring": { items: [], upcoming: [] },
      "GET /recurring/amount-suggestions": [],
      "GET /recurring/candidates": [
        {
          name: "월세", type: "expense", category_id: 3, category_name: "주거", amount: "800000.00", amount_varies: false,
          day_of_month: 5, month_count: 3, start_date: "2027-01-05", card_id: null, account_id: 4, payment_method: "transfer",
          owner_user_id: null, savings_product_id: null, loan_id: null, tags: [{ id: 1, name: "집" }],
        },
      ],
      "GET /accounts": [{ account: account({ id: 4 }), balance: "500000" }],
      "GET /cards": [],
      "POST /recurring": BILL,
    });
    renderPage(<RecurringManageSheet categories={[HOUSING]} onClose={() => {}} />);

    expect(await screen.findByText(/매월 5일쯤 · 800,000원/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "월세 등록" }));
    expect(screen.getByLabelText(/^항목명/)).toHaveValue("월세");
    fireEvent.click(screen.getByRole("button", { name: "추가" }));

    await waitFor(() => expect(apiWrites).toHaveLength(1));
    expect(apiWrites[0]).toMatchObject({
      method: "POST",
      url: "/recurring",
      data: {
        name: "월세", category_id: 3, frequency: "monthly", days_of_month: [5], start_date: "2027-01-05",
        account_id: 4, payment_method: "transfer", tags: ["집"],
      },
    });
  });

  it("후보가 많으면 세 건만 보이고 나머지는 펼친다", async () => {
    const candidate = (name: string) => ({
      name, type: "expense", category_id: 3, category_name: "주거", amount: "10000.00", amount_varies: false,
      day_of_month: 5, month_count: 3, start_date: "2027-01-05", card_id: null, account_id: null, payment_method: "transfer",
      owner_user_id: null, savings_product_id: null, loan_id: null, tags: [],
    });
    mockApi({
      "GET /recurring": { items: [], upcoming: [] },
      "GET /recurring/amount-suggestions": [],
      "GET /recurring/candidates": ["가", "나", "다", "라", "마"].map(candidate),
      "GET /accounts": [],
      "GET /cards": [],
    });
    renderPage(<RecurringManageSheet categories={[HOUSING]} onClose={() => {}} />);

    expect(await screen.findByRole("button", { name: "다 등록" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "라 등록" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "2건 더 보기" }));
    expect(screen.getByRole("button", { name: "마 등록" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "접기" })).toHaveAttribute("aria-expanded", "true");
  });
});
