import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiWrites, mockApi, resetApiMock } from "@/test/apiMock";
import { ME } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import type { TaxSimplifiedItemOut, TaxSimplifiedOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const { default: TaxSimplifiedSection } = await import("@/components/review/TaxSimplifiedSection");

const item = (key: TaxSimplifiedItemOut["key"], over: Partial<TaxSimplifiedItemOut> = {}): TaxSimplifiedItemOut => ({
  key,
  simplified: null,
  app: "0",
  diff: null,
  direction: null,
  ...over,
});

const data = (items: TaxSimplifiedItemOut[]): TaxSimplifiedOut => ({
  year: 2026,
  as_of: "2026-12-31",
  people: [
    {
      user_id: ME.id,
      display_name: ME.display_name,
      entered: items.some((i) => i.simplified !== null),
      items,
      cards: [{ card_id: 1, name: "내 신용카드", spent: "1000000" }],
    },
  ],
  unassigned_card_spent: "400000",
});

async function openSection(user: ReturnType<typeof userEvent.setup>) {
  const toggle = screen.getByRole("button", { name: /홈택스 간소화 자료와 맞춰 보기/ });
  if (toggle.getAttribute("aria-expanded") === "false") await user.click(toggle);
}

describe("TaxSimplifiedSection", () => {
  beforeEach(() => {
    resetApiMock();
  });

  it("적은 항목마다 앱과의 차이를 알리고, 명의 카드별 사용액을 보인다", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /dashboard/tax-simplified": data([
        item("credit", { simplified: "1250000", app: "1000000", diff: "250000", direction: "app_short" }),
        item("debit_cash", { simplified: "400000", app: "650000", diff: "-250000", direction: "app_over" }),
        item("medical", { simplified: "150000", app: "150000", diff: "0", direction: "match" }),
        item("pension", { app: "2000000" }),
      ]),
    });
    renderPage(<TaxSimplifiedSection year={2026} />);
    await openSection(user);

    const results = await screen.findByRole("list", { name: `${ME.display_name} 대조 결과` });
    expect(within(results).getAllByRole("listitem")).toHaveLength(3);
    expect(within(results).getByText("앱에 250,000원 덜 적혀 있어요. 빠진 거래가 있는지 가계부에서 찾아보세요.")).toBeInTheDocument();
    expect(within(results).getByText(/현금영수증을 받은 것만 잡혀서/)).toBeInTheDocument();
    expect(within(results).getByText("거의 같아요.")).toBeInTheDocument();
    expect(screen.getByText("내 신용카드")).toBeInTheDocument();
    expect(screen.getByText(/명의자를 정하지 않은 카드로 쓴 400,000원/)).toBeInTheDocument();
  });

  it("빈 칸은 null로 보내 저장한다", async () => {
    const user = userEvent.setup();
    const saved = data([
      item("credit", { simplified: "1200000", app: "0", diff: "1200000", direction: "app_short" }),
      item("debit_cash"),
      item("medical"),
      item("pension"),
    ]);
    mockApi({
      "GET /dashboard/tax-simplified": data([item("credit"), item("debit_cash"), item("medical"), item("pension")]),
      "PUT /settings/tax-simplified": saved,
    });
    renderPage(<TaxSimplifiedSection year={2026} />);
    await openSection(user);

    await user.type(await screen.findByLabelText(`${ME.display_name} 신용카드`), "1200000");
    await user.click(screen.getByRole("button", { name: `${ME.display_name} 저장` }));

    await waitFor(() =>
      expect(apiWrites).toContainEqual(
        expect.objectContaining({
          url: "/settings/tax-simplified",
          data: { year: 2026, user_id: ME.id, credit: "1200000", debit_cash: null, medical: null, pension: null },
        }),
      ),
    );
    expect(await screen.findByText(/앱에 1,200,000원 덜 적혀 있어요/)).toBeInTheDocument();
  });
});
