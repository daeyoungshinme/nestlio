import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { mockApi, resetApiMock } from "@/test/apiMock";
import { renderPage } from "@/test/renderPage";
import type { MerchantSpendingOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const { default: MerchantSpendingSection } = await import("@/components/review/MerchantSpendingSection");

const item = (name: string, amount: string, count = 1) => ({
  name,
  category_name: "장보기",
  amount,
  count,
  average_amount: String(Number(amount) / count),
});

function data(over: Partial<MerchantSpendingOut> = {}): MerchantSpendingOut {
  return {
    date_from: "2026-09-01",
    date_to: "2026-09-30",
    total_expense: "400000",
    unlabeled_amount: "30000",
    unlabeled_count: 2,
    merchant_count: 1,
    items: [item("쿠팡", "100000", 4)],
    ...over,
  };
}

beforeEach(() => resetApiMock());

it("가게별 금액·건수를 보이고 가계부 검색으로 잇는다", async () => {
  const calls: unknown[] = [];
  mockApi({
    "GET /reports/merchants": (params: unknown) => {
      calls.push(params);
      return data();
    },
  });
  renderPage(<MerchantSpendingSection yearMonth="2026-09" owner="shared" />);

  const link = await screen.findByRole("link", { name: /쿠팡/ });
  expect(link).toHaveAttribute("href", `/transactions?q=${encodeURIComponent("쿠팡")}`);
  expect(link).toHaveTextContent("장보기 · 4번 · 한 번에 25,000원");
  expect(link).toHaveTextContent("지출의 25%");
  expect(screen.getByText(/메모 없는 지출 2건 30,000원은 빠져/)).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: "12개월" }));
  expect(calls).toEqual([
    { year_month: "2026-09", months: 1, owner: "shared" },
    { year_month: "2026-09", months: 12, owner: "shared" },
  ]);
});

it("다섯 곳까지 보이고 펼칠 수 있다", async () => {
  mockApi({ "GET /reports/merchants": data({ items: ["가", "나", "다", "라", "마", "바"].map((n) => item(`${n}게`, "1000")) }) });
  renderPage(<MerchantSpendingSection yearMonth="2026-09" />);

  expect(await screen.findAllByRole("link")).toHaveLength(5);
  await userEvent.click(screen.getByRole("button", { name: "6곳 모두 보기" }));
  expect(screen.getAllByRole("link")).toHaveLength(6);
});
