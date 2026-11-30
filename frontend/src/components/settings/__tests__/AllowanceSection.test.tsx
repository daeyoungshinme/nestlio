import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import AllowanceSection from "@/components/settings/AllowanceSection";
import { fetchAllowances } from "@/api/settings";
import { QUERY_KEYS } from "@/constants/queryKeys";

vi.mock("@/api/settings", () => ({
  fetchAllowances: vi.fn(),
  setAllowances: vi.fn().mockResolvedValue([]),
}));

const rows = (amount: string) => [
  { user_id: "me", display_name: "대영", amount },
  { user_id: "spouse", display_name: "지은", amount: "0" },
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
});
