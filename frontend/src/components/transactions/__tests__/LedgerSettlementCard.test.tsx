import { useState } from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ME, PARTNER } from "@/test/fixtures";
import type { SettlementOut } from "@/types";

const fetchSettlement = vi.fn();
const settleMonth = vi.fn();
const unsettleMonth = vi.fn();
const setSettlementShare = vi.fn();
vi.mock("@/api/settlement", () => ({
  setSettlementShare: (...args: unknown[]) => setSettlementShare(...args),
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
    joint_sources: [],
    shares: [
      { user_id: ME.id, pct: 50 },
      { user_id: PARTNER.id, pct: 50 },
    ],
    share_since: null,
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
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <Harness initiallyOpen={open} />
      </QueryClientProvider>
    </MemoryRouter>,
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

  it("명의자 없는 계좌·카드로만 냈으면 그 이유를 한 줄로 알리고 자산 화면으로 잇는다", async () => {
    fetchSettlement.mockResolvedValue(
      settlement({
        transfer: null,
        items: [],
        joint_sources: [
          { kind: "account", id: 3, name: "생활비 통장", count: 2, amount: "15000" },
          { kind: "card", id: 9, name: "체크카드", count: 1, amount: "2000" },
        ],
      }),
    );
    renderCard();

    fireEvent.click(await screen.findByRole("button", { name: "정산 · 보낼 돈 없음 · 명의자 없는 계좌·카드 지출 3건" }));
    const list = screen.getByRole("list", { name: "명의자 없는 계좌·카드" });
    expect(within(list).getByText("생활비 통장")).toBeInTheDocument();
    expect(within(list).getByText("2건 15,000원")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "자산에서 명의자 정하기" })).toHaveAttribute(
      "href",
      "/accounts?section=계좌",
    );
  });

  it("부담 비율을 바꾸면 그 달부터 적용하고 새 정산을 그린다", async () => {
    const after = settlement({
      transfer: { ...TRANSFER, amount: "12000" },
      shares: [
        { user_id: ME.id, pct: 60 },
        { user_id: PARTNER.id, pct: 40 },
      ],
      share_since: "2026-07",
      items: [{ ...settlement().items[0], owed_amount: "12000" }],
    });
    fetchSettlement.mockResolvedValueOnce(settlement()).mockResolvedValue(after);
    setSettlementShare.mockResolvedValue(after);
    renderCard();

    fireEvent.click(await screen.findByRole("button", { name: /정산 · 지영 → 나 15,000원/ }));
    expect(screen.getByText("부담 비율 · 나 50% : 지영 50% (기본)")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "비율 바꾸기" }));
    fireEvent.change(screen.getByLabelText("나 부담 %"), { target: { value: "60" } });
    fireEvent.click(screen.getByRole("button", { name: "7월부터 적용" }));

    await waitFor(() =>
      expect(setSettlementShare).toHaveBeenCalledWith({ year_month: "2026-07", user_id: ME.id, pct: 60 }),
    );
    expect(await screen.findByText("부담 비율 · 나 60% : 지영 40% (7월부터)")).toBeInTheDocument();
    expect(screen.getByText(/공통 · 지영 40%/)).toBeInTheDocument();
    // 그 뒤 달에도 적용되므로 받아 둔 정산을 다시 받는다
    await waitFor(() => expect(fetchSettlement).toHaveBeenCalledTimes(2));
  });

  it("비율은 0부터 100 사이 정수만 저장한다", async () => {
    fetchSettlement.mockResolvedValue(settlement());
    renderCard({ open: true });

    fireEvent.click(await screen.findByRole("button", { name: "비율 바꾸기" }));
    fireEvent.change(screen.getByLabelText("나 부담 %"), { target: { value: "120" } });
    expect(screen.getByText("0부터 100 사이의 정수로 적어 주세요.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "7월부터 적용" })).toBeDisabled();
  });
});
