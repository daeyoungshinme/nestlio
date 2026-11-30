import axios, { AxiosError } from "axios";
import type { AxiosResponse, InternalAxiosRequestConfig } from "axios";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { APP_EVENTS } from "@/constants/events";

const refreshSession = vi.fn();
vi.mock("@/lib/supabase", () => ({
  supabase: {
    auth: {
      getSession: vi.fn(async () => ({ data: { session: { access_token: "old-token" } } })),
      onAuthStateChange: vi.fn(),
      refreshSession: (...args: unknown[]) => refreshSession(...args),
    },
  },
}));
const toast = vi.fn();
vi.mock("@/utils/toast", () => ({ toast: (...args: unknown[]) => toast(...args) }));

const { api, WRITE_WAKE_POLL_MS } = await import("@/api/client");
const { SLOW_MS, isServerWaking, onRequestEnd, resetServerWakingForTest } = await import("@/utils/serverWaking");

type Responder = (config: InternalAxiosRequestConfig) => { status: number; data?: unknown };

/** 실제 네트워크 없이 인터셉터 체인만 돌리기 위한 어댑터 — 상태코드가 2xx가 아니면 axios의
 * settle처럼 response를 실은 AxiosError로 reject한다. */
function useAdapter(respond: Responder) {
  api.defaults.adapter = async (config) => {
    const { status, data } = respond(config);
    const response = { status, statusText: "", headers: {}, config, data } as AxiosResponse;
    if (status >= 200 && status < 300) return response;
    throw new AxiosError(`status ${status}`, undefined, config, undefined, response);
  };
}

const authHeader = (config: InternalAxiosRequestConfig) => String(config.headers.Authorization ?? "");

describe("api client interceptors", () => {
  let sessionExpired: ReturnType<typeof vi.fn<(event: Event) => void>>;

  beforeEach(() => {
    sessionExpired = vi.fn<(event: Event) => void>();
    window.addEventListener(APP_EVENTS.sessionExpired, sessionExpired);
    window.history.pushState({}, "", "/dashboard");
    // 방금 깨어 있는 서버로 시작 — 쓰기 전 깨움 확인은 아래 전용 테스트에서만 본다.
    resetServerWakingForTest();
    onRequestEnd(undefined, 200);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers();
    window.removeEventListener(APP_EVENTS.sessionExpired, sessionExpired);
    refreshSession.mockReset();
    toast.mockReset();
  });

  it("refreshes the session once for concurrent 401s and replays every queued request", async () => {
    let resolveRefresh!: (v: unknown) => void;
    refreshSession.mockReturnValue(new Promise((r) => (resolveRefresh = r)));
    useAdapter((config) =>
      authHeader(config) === "Bearer new-token" ? { status: 200, data: { url: config.url } } : { status: 401 },
    );

    const first = api.get("/a");
    const second = api.get("/b");
    await vi.waitFor(() => expect(refreshSession).toHaveBeenCalledTimes(1));
    resolveRefresh({ data: { session: { access_token: "new-token" } } });

    const [a, b] = await Promise.all([first, second]);
    expect([a.data.url, b.data.url]).toEqual(["/a", "/b"]);
    expect(refreshSession).toHaveBeenCalledTimes(1);
    expect(sessionExpired).not.toHaveBeenCalled();
  });

  it("logs out when the refresh yields no session", async () => {
    refreshSession.mockResolvedValue({ data: { session: null } });
    useAdapter(() => ({ status: 401 }));

    await expect(api.get("/a")).rejects.toBeInstanceOf(AxiosError);
    expect(sessionExpired).toHaveBeenCalledTimes(1);
  });

  it("logs out immediately on the removed-spouse 403 without trying to refresh", async () => {
    useAdapter(() => ({ status: 403, data: { detail: "가구에서 제외된 계정입니다. 다시 로그인해 주세요." } }));

    await expect(api.get("/a")).rejects.toBeInstanceOf(AxiosError);
    expect(refreshSession).not.toHaveBeenCalled();
    expect(sessionExpired).toHaveBeenCalledTimes(1);
  });

  it("does not log out on other 403s, and leaves 5xx toasts to the caller", async () => {
    useAdapter((config) => (config.url === "/forbidden" ? { status: 403, data: { detail: "권한 없음" } } : { status: 500 }));

    await expect(api.get("/forbidden")).rejects.toBeInstanceOf(AxiosError);
    await expect(api.post("/boom")).rejects.toBeInstanceOf(AxiosError);
    expect(sessionExpired).not.toHaveBeenCalled();
    expect(toast).not.toHaveBeenCalled();
  });

  it("retries a gateway 502 with a fresh timeout per attempt, but not an app 502 that carries detail", async () => {
    vi.useFakeTimers();
    let calls = 0;
    const timeouts: (number | undefined)[] = [];
    useAdapter((config) => {
      calls += 1;
      timeouts.push(config.timeout);
      return calls < 3 ? { status: 502, data: "<html>Bad Gateway</html>" } : { status: 200, data: "ok" };
    });
    const gateway = api.get("/slow");
    await vi.runAllTimersAsync();
    expect((await gateway).data).toBe("ok");
    expect(calls).toBe(3);
    expect(timeouts).toEqual([15_000, 15_000, 15_000]); // shouldResetTimeout — 줄어든 남은 시간으로 바로 포기하지 않는다

    calls = 0;
    useAdapter(() => {
      calls += 1;
      return { status: 502, data: { detail: "growlio 서버에 연결할 수 없어요" } };
    });
    const appError = api.get("/growlio");
    const rejected = expect(appError).rejects.toBeInstanceOf(AxiosError);
    await vi.runAllTimersAsync();
    await rejected;
    expect(calls).toBe(1);
  });

  it("waits for /healthz before sending a write while the server may be asleep, and sends it once", async () => {
    vi.useFakeTimers();
    resetServerWakingForTest(); // 아직 응답을 받은 적 없음 = 잠들었을 법함
    let health = 0;
    vi.spyOn(axios, "get").mockImplementation(async () => {
      health += 1;
      if (health < 3) throw new AxiosError("timeout", "ECONNABORTED");
      return { status: 200, data: { ok: true } };
    });
    const posted: string[] = [];
    useAdapter((config) => {
      posted.push(String(config.url));
      return { status: 201, data: {} };
    });

    const write = api.post("/transactions", { amount: "1000" });
    await vi.advanceTimersByTimeAsync(WRITE_WAKE_POLL_MS);
    expect(posted).toEqual([]); // 아직 깨우는 중 — 보내지 않았다
    await vi.advanceTimersByTimeAsync(WRITE_WAKE_POLL_MS);
    await write;
    expect(health).toBe(3);
    expect(posted).toEqual(["/transactions"]);

    // 방금 깨어났으면 다음 쓰기는 기다리지 않는다
    await api.post("/transactions", { amount: "2000" });
    expect(health).toBe(3);
  });

  it("shows the waking banner while a write waits for /healthz, and clears it once the server answers", async () => {
    vi.useFakeTimers();
    resetServerWakingForTest();
    let awake = false;
    vi.spyOn(axios, "get").mockImplementation(async () => {
      if (!awake) throw new AxiosError("timeout", "ECONNABORTED");
      return { status: 200, data: { ok: true } };
    });
    useAdapter(() => ({ status: 201, data: {} }));

    const write = api.post("/transactions", { amount: "1000" });
    await vi.advanceTimersByTimeAsync(SLOW_MS + 1);
    expect(isServerWaking()).toBe(true); // 다른 GET이 없어도 저장 대기 중에 배너가 뜬다
    awake = true;
    await vi.advanceTimersByTimeAsync(WRITE_WAKE_POLL_MS);
    await write;
    expect(isServerWaking()).toBe(false);
  });

  it("logs out once even when the removed-spouse 403 arrives on a gateway retry", async () => {
    vi.useFakeTimers();
    let calls = 0;
    useAdapter(() => {
      calls += 1;
      return calls === 1
        ? { status: 503, data: "" }
        : { status: 403, data: { detail: "가구에서 제외된 계정입니다. 다시 로그인해 주세요." } };
    });
    const req = api.get("/a");
    const rejected = expect(req).rejects.toBeInstanceOf(AxiosError);
    await vi.runAllTimersAsync();
    await rejected;
    expect(sessionExpired).toHaveBeenCalledTimes(1);
    expect(toast).toHaveBeenCalledTimes(1);
  });
});
