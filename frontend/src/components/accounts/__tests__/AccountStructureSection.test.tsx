import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { AccountStructureOut, AccountWithBalanceOut } from "@/types";

const fetchAccountStructure = vi.fn();
const fetchAccounts = vi.fn();
const updateAccount = vi.fn();
const createAccount = vi.fn();
vi.mock("@/api/accounts", () => ({
  fetchAccountStructure: (...args: unknown[]) => fetchAccountStructure(...args),
  fetchAccounts: () => fetchAccounts(),
  updateAccount: (...args: unknown[]) => updateAccount(...args),
  createAccount: (...args: unknown[]) => createAccount(...args),
}));

const { default: AccountStructureSection } = await import("@/components/accounts/AccountStructureSection");

const ME = "11111111-1111-1111-1111-111111111111";
const PARTNER = "22222222-2222-2222-2222-222222222222";

function structure(overrides: Partial<AccountStructureOut> = {}): AccountStructureOut {
  const slot = (role: AccountStructureOut["slots"][number]["role"], label: string, owner: string | null, ownerName: string | null) => ({
    role,
    label,
    owner_user_id: owner,
    owner_name: ownerName,
    accounts: [] as { id: number; name: string }[],
    status: "missing" as const,
    hint: null,
  });
  return {
    year_month: "2026-08",
    basis: "plan",
    shared: { fixed: "1400000", living: "1050000", savings: "700000", shared_income: "0" },
    members: [
      {
        user_id: ME,
        display_name: "나",
        income: "4000000",
        ratio_pct: 57.1,
        fixed: "800000",
        living: "600000",
        savings: "400000",
        allowance: "300000",
        shared_total: "1800000",
        remaining: "1900000",
      },
      {
        user_id: PARTNER,
        display_name: "배우자",
        income: "1000000",
        ratio_pct: 42.9,
        fixed: "600000",
        living: "450000",
        savings: "300000",
        allowance: "0",
        shared_total: "1350000",
        remaining: "-350000",
      },
    ],
    slots: [
      { ...slot("salary", "월급통장", ME, "나"), accounts: [{ id: 1, name: "내 급여" }], status: "ok" },
      slot("allowance", "용돈 통장", ME, "나"),
      slot("salary", "월급통장", PARTNER, "배우자"),
      { ...slot("allowance", "용돈 통장", PARTNER, "배우자"), status: "optional" },
      slot("fixed", "고정비 통장", null, null),
      slot("living", "생활비 통장", null, null),
    ],
    emergency_fund: null,
    notes: [],
    ...overrides,
  };
}

const ACCOUNTS = [
  {
    account: { id: 5, name: "모임통장", account_type: "bank", owner_user_id: PARTNER, role: null },
    balance: "120000",
  },
] as unknown as AccountWithBalanceOut[];

function renderSection() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <AccountStructureSection />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("AccountStructureSection", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    fetchAccounts.mockResolvedValue(ACCOUNTS);
  });

  it("사람별 배분액과 부족분, 비율 근거를 보여준다", async () => {
    fetchAccountStructure.mockResolvedValue(structure());
    renderSection();

    expect(await screen.findByText("통장별로 보낼 돈")).toBeInTheDocument();
    expect(screen.getByText(/이번 달 수입 계획/)).toBeInTheDocument();
    expect(screen.getByText(/나 57.1% : 배우자 42.9%/)).toBeInTheDocument();
    expect(screen.getByText("부족한 돈")).toBeInTheDocument();
    expect(screen.getByText("350,000원")).toBeInTheDocument();
  });

  it("빈 칸의 '통장 지정하기'로 기존 계좌를 그 사람의 용도 통장으로 바꾼다", async () => {
    fetchAccountStructure.mockResolvedValue(structure());
    updateAccount.mockResolvedValue({});
    renderSection();

    await screen.findByText("통장별로 보낼 돈");
    // 내 월급통장은 지정됨이라 버튼이 없다 — 화면 순서: 배우자 월급 → 고정비 → 생활비 → 내 용돈 → 배우자 용돈(선택)
    const buttons = await screen.findAllByRole("button", { name: "통장 지정하기" });
    expect(buttons).toHaveLength(5);
    fireEvent.click(buttons[0]);
    fireEvent.click(await screen.findByRole("button", { name: "지정" }));

    await waitFor(() =>
      expect(updateAccount).toHaveBeenCalledWith(5, {
        name: "모임통장",
        account_type: "bank",
        current_balance: "120000",
        owner_user_id: PARTNER,
        role: "salary",
      }),
    );
  });

  it("계획이 비었다는 안내에 계획 링크를, 비상금 부족분을 함께 보여준다", async () => {
    fetchAccountStructure.mockResolvedValue(
      structure({
        notes: ["이번 달 계획이 비어 있어 공동 몫을 계산할 수 없어요."],
        emergency_fund: { balance: "1000000", target: "6000000", target_months: 6, shortfall: "5000000" },
      }),
    );
    renderSection();

    expect(await screen.findByRole("link", { name: "계획 열기" })).toHaveAttribute("href", "/plan");
    expect(screen.getByText(/5,000,000원 부족해요/)).toBeInTheDocument();
  });
});
