import { useState } from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ME, PARTNER } from "@/test/fixtures";
import type { SettlementOut } from "@/types";

const fetchSettlement = vi.fn();
const settleMonth = vi.fn();
const unsettleMonth = vi.fn();
vi.mock("@/api/settlement", () => ({
  fetchSettlement: (...args: unknown[]) => fetchSettlement(...args),
  settleMonth: (...args: unknown[]) => settleMonth(...args),
  unsettleMonth: (...args: unknown[]) => unsettleMonth(...args),
}));

const { default: LedgerSettlementCard } = await import("@/components/transactions/LedgerSettlementCard");

const TRANSFER = { from_user_id: PARTNER.id, to_user_id: ME.id, amount: "15000" };

function settlement(overrides: Partial<SettlementOut> = {}): SettlementOut {
  return {
    year_month: "2026-07",
    available: true,
    transfer: TRANSFER,
    items: [
      {
        transaction_id: 1,
        transaction_date: "2026-07-03",
        description: "장보기",
        category_name: "식비",
        amount: "30000",
        owner_user_id: null,
        payer_user_id: ME.id,
        owed_by_user_id: PARTNER.id,
        owed_amount: "15000",
      },
    ],
    unknown_count: 0,
    unknown_amount: "0",
    settled: null,
    remaining: null,
    ...overrides,
  };
}

function Harness({ initiallyOpen }: { initiallyOpen: boolean }) {
  const [open, setOpen] = useState(initiallyOpen);
  return <LedgerSettlementCard yearMonth="2026-07" users={[ME, PARTNER]} meId={ME.id} open={open} onOpenChange={setOpen} />;
}

function renderCard({ open = false }: { open?: boolean } = {}) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <Harness initiallyOpen={open} />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("LedgerSettlementCard", () => {
  it("보낼 돈을 보여 주고 근거 거래와 함께 '정산했어요'로 기록한다", async () => {
    fetchSettlement.mockResolvedValue(settlement());
    const settled = { ...TRANSFER, settled_at: "2026-07-31T21:00:00", settled_by_user_id: ME.id };
    settleMonth.mockResolvedValue(settlement({ settled }));
    renderCard();

    fireEvent.click(await screen.findByRole("button", { name: "정산 · 지영 → 나 15,000원" }));
    const list = screen.getByRole("list", { name: "정산 근거 거래" });
    expect(within(list).getByText("장보기")).toBeInTheDocument();
    expect(within(list).getByText(/나 결제 · 공통 반반/)).toBeInTheDocument();
    expect(within(list).getByText("지영 몫 15,000원")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "정산했어요" }));
    await waitFor(() => expect(settleMonth).toHaveBeenCalledWith({ year_month: "2026-07", ...TRANSFER }));
    expect(await screen.findByRole("button", { name: "정산 취소" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "정산했어요" })).not.toBeInTheDocument();
  });

  it("정산한 뒤 거래가 바뀌면 더 보낼 돈을 알리고 다시 정산할 수 있다", async () => {
    const settled = { ...TRANSFER, settled_at: "2026-07-20T09:00:00", settled_by_user_id: ME.id };
    const remaining = { from_user_id: ME.id, to_user_id: PARTNER.id, amount: "16000" };
    fetchSettlement.mockResolvedValue(
      settlement({ transfer: { ...remaining, amount: "1000" }, settled, remaining }),
    );
    renderCard();

    fireEvent.click(await screen.findByRole("button", { name: "정산 뒤 바뀜 · 나 → 지영 16,000원 더" }));
    expect(screen.getByRole("button", { name: "정산했어요" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "정산 취소" })).toBeInTheDocument();
  });

  it("누가 냈는지 모르는 공통 지출만 있으면 그 건수를 알린다", async () => {
    fetchSettlement.mockResolvedValue(settlement({ transfer: null, items: [], unknown_count: 2, unknown_amount: "24000" }));
    renderCard();

    fireEvent.click(await screen.findByRole("button", { name: "정산 · 누가 냈는지 모르는 공통 지출 2건" }));
    expect(screen.getByText(/2건\(24,000원\)은 누가 냈는지 몰라/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "정산했어요" })).not.toBeInTheDocument();
  });

  it("정산할 게 없거나 두 사람이 아니면 그리지 않는다", async () => {
    fetchSettlement.mockResolvedValue(settlement({ transfer: null, items: [] }));
    const { container } = renderCard();
    await waitFor(() => expect(fetchSettlement).toHaveBeenCalledWith("2026-07"));
    expect(container).toBeEmptyDOMElement();
  });

  it("알림 링크로 열면 정산할 게 없어도 창을 띄우고, 닫으면 다시 숨는다", async () => {
    fetchSettlement.mockResolvedValue(settlement({ transfer: null, items: [] }));
    renderCard({ open: true });

    expect(await screen.findByText("보낼 돈이 없어요")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /닫기/ }));
    await waitFor(() => expect(screen.queryByText("보낼 돈이 없어요")).not.toBeInTheDocument());
  });
});
