import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import Toaster, { ACTION_TOAST_MS } from "@/components/Toaster";
import { toast } from "@/utils/toast";

describe("Toaster", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("액션 토스트는 마우스를 올리거나 버튼에 포커스가 있는 동안 닫히지 않는다", () => {
    render(<Toaster />);
    act(() => toast("삭제했습니다.", "success", { label: "되돌리기", onClick: vi.fn() }));
    const button = screen.getByRole("button", { name: "되돌리기" });

    act(() => button.focus());
    act(() => vi.advanceTimersByTime(ACTION_TOAST_MS * 2));
    expect(screen.getByText("삭제했습니다.")).toBeInTheDocument();

    act(() => button.blur());
    act(() => vi.advanceTimersByTime(ACTION_TOAST_MS - 1));
    expect(screen.getByText("삭제했습니다.")).toBeInTheDocument();
    fireEvent.mouseEnter(screen.getByRole("status"));
    act(() => vi.advanceTimersByTime(ACTION_TOAST_MS * 2));
    expect(screen.getByText("삭제했습니다.")).toBeInTheDocument();

    fireEvent.mouseLeave(screen.getByRole("status"));
    act(() => vi.advanceTimersByTime(ACTION_TOAST_MS));
    expect(screen.queryByText("삭제했습니다.")).toBeNull();
  });

  it("버튼을 누르면 동작을 실행하고 바로 닫는다", () => {
    const onClick = vi.fn();
    render(<Toaster />);
    act(() => toast("추가했습니다.", "success", { label: "취소", onClick }));
    fireEvent.click(screen.getByRole("button", { name: "취소" }));
    expect(onClick).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("추가했습니다.")).toBeNull();
  });
});
