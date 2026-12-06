import { renderHook } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { CATCH_UP_REFRESH_DELAY_MS, useCatchUpRefresh } from "@/hooks/useCatchUpRefresh";

let queryClient: QueryClient;
function wrapper({ children }: { children: ReactNode }) {
  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
}

beforeEach(() => {
  vi.useFakeTimers();
  queryClient = new QueryClient();
});
afterEach(() => {
  vi.useRealTimers();
});

describe("useCatchUpRefresh", () => {
  it("따라잡기가 있으면 잠시 뒤 거래 관련 캐시를 한 번만 다시 받는다", () => {
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");
    const { rerender } = renderHook(({ scheduled }) => useCatchUpRefresh(scheduled), {
      wrapper,
      initialProps: { scheduled: true as boolean | undefined },
    });

    vi.advanceTimersByTime(CATCH_UP_REFRESH_DELAY_MS - 1);
    expect(invalidate).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1);
    expect(invalidate).toHaveBeenCalledWith({ queryKey: QUERY_KEYS.transactionsAll });
    const calls = invalidate.mock.calls.length;

    // 다시 받은 응답이 아직 true여도 반복하지 않는다
    rerender({ scheduled: false });
    rerender({ scheduled: true });
    vi.advanceTimersByTime(CATCH_UP_REFRESH_DELAY_MS * 2);
    expect(invalidate).toHaveBeenCalledTimes(calls);
  });

  it("따라잡기가 없으면 아무것도 하지 않는다", () => {
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");
    renderHook(() => useCatchUpRefresh(undefined), { wrapper });
    vi.advanceTimersByTime(CATCH_UP_REFRESH_DELAY_MS * 2);
    expect(invalidate).not.toHaveBeenCalled();
  });
});
