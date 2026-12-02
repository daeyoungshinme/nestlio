import type { ReactNode } from "react";
import { act, render, renderHook, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import { useConfirmDelete } from "@/hooks/useConfirmDelete";

// "취소" 토스트의 즉시 삭제가 끝나도 다른 거래에 열어 둔 확인 모달은 그대로여야 한다.
describe("useConfirmDelete", () => {
  it("an immediate delete does not close a confirm modal opened for another item", async () => {
    const onDeleted = vi.fn();
    const client = new QueryClient();
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );
    const { result } = renderHook(
      () =>
        useConfirmDelete<{ id: number }>({
          remove: () => Promise.resolve(),
          message: (t) => `${t.id}번을 지울까요?`,
          onDeleted,
        }),
      { wrapper },
    );

    act(() => result.current.openDelete({ id: 1 }));
    act(() => result.current.deleteNow(2));

    await waitFor(() => expect(onDeleted).toHaveBeenCalledWith(2));
    render(<>{result.current.modal}</>, { wrapper });
    expect(screen.getByText("1번을 지울까요?")).toBeInTheDocument();
  });
});
