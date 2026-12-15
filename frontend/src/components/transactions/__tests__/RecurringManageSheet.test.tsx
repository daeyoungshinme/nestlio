import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import RecurringManageSheet from "@/components/transactions/RecurringManageSheet";
import { apiWrites, mockApi, resetApiMock } from "@/test/apiMock";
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

  it("shows no suggestion when there is none", async () => {
    mockApi({ "GET /recurring": { items: [BILL], upcoming: [] }, "GET /recurring/amount-suggestions": [] });
    renderPage(<RecurringManageSheet categories={[HOUSING]} onClose={() => {}} />);

    expect(await screen.findByText("관리비")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "예상 금액으로" })).not.toBeInTheDocument();
  });
});
