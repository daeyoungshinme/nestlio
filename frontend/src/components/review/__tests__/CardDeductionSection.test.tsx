import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import CardDeductionSection from "@/components/review/CardDeductionSection";
import { cardDeductionAdvice, defaultDeductionYear, isDeductionSeason } from "@/components/review/cardDeductionAdvice";
import { fetchCardDeduction } from "@/api/dashboard";
import { setCardDeductionProfiles } from "@/api/settings";
import type { CardDeductionEstimateOut, CardDeductionOut, CardDeductionUsageOut } from "@/types";

vi.mock("@/api/dashboard", () => ({ fetchCardDeduction: vi.fn() }));
vi.mock("@/api/settings", () => ({ setCardDeductionProfiles: vi.fn().mockResolvedValue([]) }));

const usage = (over: Partial<CardDeductionUsageOut> = {}): CardDeductionUsageOut => ({
  credit: "0", debit: "0", cash: "0", excluded_total: "0", excluded: [], ...over,
});
const estimate: CardDeductionEstimateOut = {
  threshold: "12500000", remaining_to_threshold: "0", limit: "3000000", deduction: "450000",
  next_method: "credit", credit_room: "2500000",
};
const data = (over: Partial<CardDeductionOut> = {}): CardDeductionOut => ({
  year: 2026,
  rule_registered: true,
  as_of: "2026-12-03",
  people: [
    {
      user_id: "me", display_name: "대영", salary: "50000000", children: 0, estimate,
      usage: usage({ credit: "10000000", excluded_total: "50000", excluded: [{ category_name: "보험료", amount: "50000" }] }),
    },
    { user_id: "spouse", display_name: "지은", salary: "0", children: 0, estimate: null, usage: usage() },
  ],
  unassigned: usage({ debit: "7000" }),
  ...over,
});

function renderSection(value: CardDeductionOut) {
  vi.mocked(fetchCardDeduction).mockResolvedValue(value);
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <CardDeductionSection />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("CardDeductionSection", () => {
  it("shows the estimate, excluded spending and unassigned amount, and saves salaries", async () => {
    renderSection(data());
    await screen.findByText("450,000원");
    expect(screen.getByText(/보험료 50,000원/)).toBeInTheDocument();
    expect(screen.getByText("명의 미지정 7,000원")).toBeInTheDocument();
    expect(screen.getByText(/아래에 총급여를 넣으면/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("지은 총급여(연)"), { target: { value: "40000000" } });
    fireEvent.change(screen.getByLabelText("지은 공제 자녀 수"), { target: { value: "1" } });
    fireEvent.click(screen.getByRole("button", { name: "저장" }));
    await waitFor(() =>
      expect(vi.mocked(setCardDeductionProfiles).mock.calls[0][0]).toEqual({
        items: [
          { user_id: "me", salary: "50000000", children: 0 },
          { user_id: "spouse", salary: "40000000", children: 1 },
        ],
      }),
    );
  });

  it("explains when the tax year has no registered rule", async () => {
    const base = data();
    renderSection(data({ rule_registered: false, people: base.people.map((p) => ({ ...p, estimate: null })) }));
    await screen.findByText(/공제 기준은 아직 앱에 없어요/);
    expect(screen.queryByText(/아래에 총급여를 넣으면/)).toBeNull();
  });
});

describe("cardDeductionAdvice", () => {
  it("names the next payment method", () => {
    expect(cardDeductionAdvice(estimate)).toContain("2,500,000원");
    expect(cardDeductionAdvice({ ...estimate, next_method: "debit" })).toContain("체크카드가 공제에 유리");
    expect(cardDeductionAdvice({ ...estimate, next_method: "any" })).toContain("한도를 다 채웠어요");
  });

  it("looks at last year in January and February", () => {
    expect([defaultDeductionYear("2027-02"), defaultDeductionYear("2027-03")]).toEqual([2026, 2027]);
    expect(["2026-10", "2026-11", "2027-02", "2027-03"].map(isDeductionSeason)).toEqual([false, true, true, false]);
  });
});
