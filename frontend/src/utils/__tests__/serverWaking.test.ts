import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { APP_EVENTS } from "@/constants/events";
import {
  SLEEP_AFTER_MS,
  SLOW_MS,
  isServerWaking,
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

    onRequestEnd(timer, 200, 40_000);
    expect(isServerWaking()).toBe(false);
    expect(events).toEqual([true, false]);
  });

  it("방금 응답한 서버의 느린 요청엔 띄우지 않고, 오래 쉬었으면 다시 띄운다", () => {
    onRequestEnd(onRequestStart(0), 200, 1_000);

    expect(onRequestStart(2_000)).toBeUndefined();
    const later = onRequestStart(1_000 + SLEEP_AFTER_MS + 1);
    expect(later).toBeDefined();
    vi.advanceTimersByTime(SLOW_MS);
    expect(isServerWaking()).toBe(true);
  });

  it("네트워크 오류·게이트웨이 502/503/504는 깨우는 중, 앱의 4xx는 깨어난 것", () => {
    onRequestEnd(undefined, undefined, 0);
    expect(isServerWaking()).toBe(true);
    onRequestEnd(undefined, 502, 0);
    expect(isServerWaking()).toBe(true);
    onRequestEnd(undefined, 404, 0);
    expect(isServerWaking()).toBe(false);
    expect(events).toEqual([true, false]); // 상태가 바뀔 때만 알린다
  });
});
