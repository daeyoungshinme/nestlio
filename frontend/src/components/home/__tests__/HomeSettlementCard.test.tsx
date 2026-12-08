import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ME, PARTNER } from "@/test/fixtures";
import type { SettlementOut } from "@/types";

const fetchSettlement = vi.fn();
vi.mock("@/api/settlement", () => ({ fetchSettlement: (...args: unknown[]) => fetchSettlement(...args) }));

const { default: HomeSettlementCard } = await import("@/components/home/HomeSettlementCard");

const TRANSFER = { from_user_id: PARTNER.id, to_user_id: ME.id, amount: "15000" };

function settlement(overrides: Partial<SettlementOut> = {}): SettlementOut {
  return {
    year_month: "2026-07",
    available: true,
    transfer: TRANSFER,
    items: [],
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

function renderCard(users = [ME, PARTNER]) {
  return render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <HomeSettlementCard yearMonth="2026-08" users={users} meId={ME.id} />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("HomeSettlementCard", () => {
  it("지난달 정산이 남았으면 보낼 돈을 보이고 그 달 정산 창으로 잇는다", async () => {
    fetchSettlement.mockResolvedValue(settlement());
    renderCard();

    const link = await screen.findByRole("link", { name: /7월 정산이 남았어요/ });
    expect(link).toHaveAttribute("href", "/transactions?settlement=2026-07");
    expect(link).toHaveTextContent("지영 → 나 15,000원");
    expect(fetchSettlement).toHaveBeenCalledWith("2026-07");
  });

  it("정산한 뒤 바뀐 차액만 알린다", async () => {
    const settled = { ...TRANSFER, settled_at: "2026-08-01T09:00:00", settled_by_user_id: ME.id };
    fetchSettlement.mockResolvedValue(
      settlement({ settled, remaining: { from_user_id: PARTNER.id, to_user_id: ME.id, amount: "3000" } }),
    );
    renderCard();

    const link = await screen.findByRole("link", { name: /7월 정산 뒤 바뀐 금액이 있어요/ });
    expect(link).toHaveTextContent("지영 → 나 3,000원 더");
  });

  it("정산이 끝났으면 그리지 않는다", async () => {
    const settled = { ...TRANSFER, settled_at: "2026-08-01T09:00:00", settled_by_user_id: ME.id };
    fetchSettlement.mockResolvedValue(settlement({ settled }));
    const { container } = renderCard();
    await waitFor(() => expect(fetchSettlement).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });

  it("혼자면 묻지도 않는다", () => {
    const { container } = renderCard([ME]);
    expect(fetchSettlement).not.toHaveBeenCalled();
    expect(container).toBeEmptyDOMElement();
  });
});
