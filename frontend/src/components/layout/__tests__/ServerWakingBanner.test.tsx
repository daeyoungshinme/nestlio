import { act, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import ServerWakingBanner from "@/components/layout/ServerWakingBanner";
import { onRequestEnd, resetServerWakingForTest } from "@/utils/serverWaking";

describe("ServerWakingBanner", () => {
  beforeEach(() => resetServerWakingForTest());

  it("깨우는 중 이벤트에 따라 나타났다 사라진다", () => {
    render(<ServerWakingBanner />);
    expect(screen.queryByRole("status")).toBeNull();

    act(() => onRequestEnd(undefined, 503, 0));
    expect(screen.getByRole("status")).toHaveTextContent("서버를 깨우는 중이에요");

    act(() => onRequestEnd(undefined, 200, 0));
    expect(screen.queryByRole("status")).toBeNull();
  });
});
