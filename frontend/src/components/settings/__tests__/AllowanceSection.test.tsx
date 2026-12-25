import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import AllowanceSection from "@/components/settings/AllowanceSection";
import { fetchAllowances, setAllowances } from "@/api/settings";
import { QUERY_KEYS } from "@/constants/queryKeys";

vi.mock("@/api/settings", () => ({
  fetchAllowances: vi.fn(),
  setAllowances: vi.fn().mockResolvedValue([]),
}));

const rows = (amount: string) => [
  { user_id: "me", display_name: "대영", amount, rollover: false },
  { user_id: "spouse", display_name: "지은", amount: "0", rollover: true },
];

describe("AllowanceSection", () => {
  it("keeps typed amounts when a background refetch returns the same saved values", async () => {
    vi.mocked(fetchAllowances).mockResolvedValue(rows("300000"));
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <AllowanceSection />
      </QueryClientProvider>,
    );
    const input = await screen.findByLabelText("대영 월 용돈");
    fireEvent.change(input, { target: { value: "450000" } });

    await act(() => client.refetchQueries({ queryKey: QUERY_KEYS.allowances }));
    expect(screen.getByLabelText("대영 월 용돈")).toHaveValue("450,000");

    // 배우자가 저장해 값이 바뀌었으면 새 값으로 다시 그린다
    vi.mocked(fetchAllowances).mockResolvedValue(rows("500000"));
    await act(() => client.refetchQueries({ queryKey: QUERY_KEYS.allowances }));
    await screen.findByDisplayValue("500,000");
  });

  it("사람마다 남은 용돈 넘기기를 켜고 끄고 함께 저장한다", async () => {
    vi.mocked(fetchAllowances).mockResolvedValue(rows("300000"));
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <AllowanceSection />
      </QueryClientProvider>,
    );
    const toggles = await screen.findAllByRole("switch", { name: /남은 용돈 다음 달로 넘기기/ });
    expect(toggles.map((t) => t.getAttribute("aria-checked"))).toEqual(["false", "true"]);
    fireEvent.click(toggles[0]);
    fireEvent.click(screen.getByRole("button", { name: "저장" }));
    await vi.waitFor(() =>
      expect(vi.mocked(setAllowances).mock.calls[0][0]).toEqual({
        items: [
          { user_id: "me", amount: "300000", rollover: true },
          { user_id: "spouse", amount: "0", rollover: true },
        ],
      }),
    );
  });
});
