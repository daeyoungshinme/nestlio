import { afterEach, describe, expect, it, vi } from "vitest";
import { CHUNK_RELOAD_KEY, handlePreloadError } from "@/utils/chunkReload";

describe("handlePreloadError", () => {
  afterEach(() => sessionStorage.clear());

  it("옛 청크를 못 불러오면 한 번 새로고침하고, 1분 안에 또 실패하면 그대로 둔다", () => {
    const reload = vi.fn();
    const first = new Event("vite:preloadError", { cancelable: true });
    handlePreloadError(first, 1_000, reload);
    expect(reload).toHaveBeenCalledTimes(1);
    expect(first.defaultPrevented).toBe(true);
    expect(sessionStorage.getItem(CHUNK_RELOAD_KEY)).toBe("1000");

    const again = new Event("vite:preloadError", { cancelable: true });
    handlePreloadError(again, 30_000, reload);
    expect(reload).toHaveBeenCalledTimes(1);
    expect(again.defaultPrevented).toBe(false);

    handlePreloadError(new Event("vite:preloadError", { cancelable: true }), 1_000 + 61_000, reload);
    expect(reload).toHaveBeenCalledTimes(2);
  });
});
