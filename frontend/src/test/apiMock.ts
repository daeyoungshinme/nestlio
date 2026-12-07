/**
 * 페이지 테스트용 `@/api/client` 목 — API 모듈을 하나씩 `vi.mock`하지 않고 URL로 응답을 고른다.
 *
 * ```ts
 * vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);
 * import { mockApi, resetApiMock } from "@/test/apiMock";
 * beforeEach(() => { resetApiMock(); mockApi({ "/settings": settings, "/users": [me] }); });
 * ```
 *
 * - GET은 경로(쿼리 제외)로 찾는다. 값이 함수면 `params`를 받아 응답을 만들고, `Error`면 실패로 돌려준다.
 * - 등록하지 않은 GET은 404로 실패한다 — 화면은 그 카드만 에러 상태로 그리고, 테스트는 안 쓴 엔드포인트를 몰라도 된다.
 * - 쓰기(POST·PUT·PATCH·DELETE)는 `"POST /경로"` 키로 응답을 줄 수 있고(없으면 `{}`), 호출은 `apiWrites`에 쌓인다.
 */
import { vi } from "vitest";

type Params = Record<string, unknown> | undefined;
type Responder = unknown | ((params: Params, data?: unknown) => unknown);

const routes = new Map<string, Responder>();

export const apiWrites: { method: string; url: string; data: unknown }[] = [];

/** 서버가 낸 HTTP 오류처럼 보이는 값 — `extractErrorMessage`가 `detail`을 꺼낸다. */
export function httpError(status: number, detail = "요청을 처리하지 못했습니다."): Error {
  return Object.assign(new Error(`HTTP ${status}`), { isAxiosError: true, response: { status, data: { detail } } });
}

export function mockApi(table: Record<string, Responder>): void {
  for (const [key, value] of Object.entries(table)) routes.set(key, value);
}

export function resetApiMock(): void {
  routes.clear();
  apiWrites.length = 0;
}

async function respond(key: string, params: Params, data?: unknown): Promise<unknown> {
  if (!routes.has(key)) {
    if (key.startsWith("GET ")) throw httpError(404, `${key} 목이 없습니다.`);
    return {};
  }
  const responder = routes.get(key);
  const value = typeof responder === "function" ? (responder as (p: Params, d?: unknown) => unknown)(params, data) : responder;
  const resolved = await value;
  if (resolved instanceof Error) throw resolved;
  return resolved;
}

type Config = { params?: Record<string, unknown> } | undefined;

const get = (url: string, config?: Config) => respond(`GET ${url}`, config?.params);

function write(method: string) {
  return (url: string, data?: unknown, config?: Config) => {
    apiWrites.push({ method, url, data });
    return respond(`${method} ${url}`, config?.params, data);
  };
}

const post = write("POST");
const put = write("PUT");
const patch = write("PATCH");
const del = (url: string, config?: Config) => write("DELETE")(url, undefined, config);

/** `vi.mock("@/api/client", ...)`의 팩토리가 돌려줄 모듈 모양(`api/client.ts`의 export와 같은 이름). */
export const apiClientMock = {
  apiGet: vi.fn(get),
  apiPost: vi.fn(post),
  apiPut: vi.fn(put),
  apiPatch: vi.fn(patch),
  apiDelete: vi.fn(del),
  api: {
    get: (url: string, config?: Config) => get(url, config).then((data) => ({ data })),
    post: (url: string, data?: unknown, config?: Config) => post(url, data, config).then((d) => ({ data: d })),
    put: (url: string, data?: unknown, config?: Config) => put(url, data, config).then((d) => ({ data: d })),
    delete: (url: string, config?: Config) => del(url, config).then((d) => ({ data: d })),
  },
  prewarmServer: vi.fn(),
  WRITE_WAKE_POLL_MS: 2_000,
};
