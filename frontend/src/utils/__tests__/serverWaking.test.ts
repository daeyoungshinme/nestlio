import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { APP_EVENTS } from "@/constants/events";
import {
  SLEEP_AFTER_MS,
  SLOW_MS,
  isGatewayFailure,
  isServerWaking,
  mightBeAsleep,
  onRequestEnd,
  onRequestStart,
  resetServerWakingForTest,
} from "@/utils/serverWaking";

describe("serverWaking", () => {
  const events: boolean[] = [];
  const listener = (e: Event) => events.push((e as CustomEvent<{ waking: boolean }>).detail.waking);

  beforeEach(() => {
    vi.useFakeTimers();
    resetServerWakingForTest();
    events.length = 0;
    window.addEventListener(APP_EVENTS.serverWaking, listener);
  });
  afterEach(() => {
    window.removeEventListener(APP_EVENTS.serverWaking, listener);
    vi.useRealTimers();
  });

  it("첫 요청이 느리면 깨우는 중, 응답이 오면 내린다", () => {
    const timer = onRequestStart(0);
    vi.advanceTimersByTime(SLOW_MS);
    expect(isServerWaking()).toBe(true);

    onRequestEnd(timer, 200, undefined, 40_000);
    expect(isServerWaking()).toBe(false);
    expect(events).toEqual([true, false]);
  });

  it("방금 응답한 서버의 느린 요청엔 띄우지 않고, 오래 쉬었으면 다시 띄운다", () => {
    onRequestEnd(onRequestStart(0), 200, undefined, 1_000);

    expect(onRequestStart(2_000)).toBeUndefined();
    const later = onRequestStart(1_000 + SLEEP_AFTER_MS + 1);
    expect(later).toBeDefined();
    vi.advanceTimersByTime(SLOW_MS);
    expect(isServerWaking()).toBe(true);
  });

  it("네트워크 오류·게이트웨이 502/503/504는 깨우는 중, 앱의 4xx는 깨어난 것", () => {
    onRequestEnd(undefined, undefined, undefined, 0);
    expect(isServerWaking()).toBe(true);
    onRequestEnd(undefined, 502, "<html>Bad Gateway</html>", 0);
    expect(isServerWaking()).toBe(true);
    onRequestEnd(undefined, 404, { detail: "없음" }, 0);
    expect(isServerWaking()).toBe(false);
    expect(events).toEqual([true, false]); // 상태가 바뀔 때만 알린다
  });

  it("앱이 직접 낸 502/503(본문에 detail)은 게이트웨이 실패가 아니라 깨어 있는 것", () => {
    expect(isGatewayFailure(502, { detail: "growlio 응답 없음" })).toBe(false);
    expect(isGatewayFailure(503, "")).toBe(true);
    expect(isGatewayFailure(500, "")).toBe(false);

    onRequestEnd(undefined, undefined, undefined, 0);
    onRequestEnd(undefined, 503, { detail: "인증 서버에 연결할 수 없어요" }, 1_000);
    expect(isServerWaking()).toBe(false);
    expect(mightBeAsleep(2_000)).toBe(false);
    expect(mightBeAsleep(1_000 + SLEEP_AFTER_MS + 1)).toBe(true);
  });

  it("오프라인이면 응답 없음을 서버 탓으로 보지 않는다", () => {
    const onLine = vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
    onRequestEnd(undefined, undefined, undefined, 0);
    expect(isServerWaking()).toBe(false);
    onLine.mockRestore();
  });
});
