import { APP_EVENTS } from "@/constants/events";

/** "서버를 깨우는 중" 판정 — Render 무료 백엔드는 15분 미사용 시 잠들어 첫 API 요청이 30~60초 걸린다.
 * 정적 프론트는 바로 뜨므로, 그동안 화면 위에 안내 배너(`ServerWakingBanner`)를 띄운다.
 *
 * - 마지막 응답 뒤 `SLEEP_AFTER_MS`가 지났거나(또는 아직 응답을 받은 적이 없을 때) 요청이 `SLOW_MS`를 넘기면 깨우는 중.
 *   이미 깨어 있는 서버의 느린 요청(growlio 동기화 등)엔 띄우지 않는다.
 * - 응답 없음·게이트웨이 502/503/504(rewrite가 백엔드를 못 기다림)도 깨우는 중. 단 브라우저가 오프라인이면 서버 탓이
 *   아니라 띄우지 않는다. 앱이 직접 낸 502/503(growlio·Gmail·인증 서버 장애 — 본문에 JSON `detail`)은 서버가 깨어 있다는
 *   뜻이라 깨우는 중이 아니다(`isGatewayFailure`).
 * - 서버가 실제로 응답하면(성공이든 4xx든) 내린다. */
export const SLOW_MS = 3_000;
export const SLEEP_AFTER_MS = 14 * 60 * 1000;
const GATEWAY_STATUSES = new Set([502, 503, 504]);

let lastResponseAt: number | null = null;
let waking = false;

export interface ServerWakingDetail {
  waking: boolean;
}

function setWaking(next: boolean) {
  if (waking === next) return;
  waking = next;
  window.dispatchEvent(new CustomEvent<ServerWakingDetail>(APP_EVENTS.serverWaking, { detail: { waking: next } }));
}

export function isServerWaking(): boolean {
  return waking;
}

/** 잠들었을 법한가 — 아직 응답을 받은 적이 없거나 마지막 응답 뒤 `SLEEP_AFTER_MS`가 지났다. 쓰기 요청은 이때 먼저
 * 서버가 깨어났는지 확인한다(api/client.ts) — 잠든 서버에 보낸 POST가 타임아웃돼도 서버는 깨어난 뒤 처리할 수 있어,
 * 사용자가 다시 저장하면 두 번 들어간다. */
export function mightBeAsleep(now: number = Date.now()): boolean {
  return lastResponseAt === null || now - lastResponseAt > SLEEP_AFTER_MS;
}

/** 앱(FastAPI 전역 예외 핸들러)이 낸 오류 본문인가 — `{"detail": ...}`. 게이트웨이 오류 페이지엔 없다. */
function hasAppDetail(data: unknown): boolean {
  return typeof data === "object" && data !== null && "detail" in data;
}

/** 게이트웨이가 잠든 백엔드를 못 기다려 낸 실패인가(재시도·깨우는 중 대상). */
export function isGatewayFailure(status: number | undefined, data?: unknown): boolean {
  return status !== undefined && GATEWAY_STATUSES.has(status) && !hasAppDetail(data);
}

/** 요청 시작 — 잠들었을 법하면 `SLOW_MS` 뒤 배너를 띄우는 타이머를 돌려준다(응답 때 `clearTimeout`). */
export function onRequestStart(now: number = Date.now()): ReturnType<typeof setTimeout> | undefined {
  if (!mightBeAsleep(now)) return undefined;
  return setTimeout(() => setWaking(true), SLOW_MS);
}

/** 응답(또는 실패) — status가 없으면 네트워크 오류·타임아웃. `data`는 응답 본문(앱 오류인지 가른다). */
export function onRequestEnd(
  timer: ReturnType<typeof setTimeout> | undefined,
  status: number | undefined,
  data?: unknown,
  now: number = Date.now(),
) {
  if (timer !== undefined) clearTimeout(timer);
  if (status === undefined) {
    // 오프라인이면 서버가 아니라 기기 문제다 — 배너를 띄우지 않는다.
    setWaking(!(typeof navigator !== "undefined" && navigator.onLine === false));
    return;
  }
  if (isGatewayFailure(status, data)) {
    setWaking(true);
    return;
  }
  lastResponseAt = now;
  setWaking(false);
}

/** 테스트 전용 — 모듈 상태 초기화. */
export function resetServerWakingForTest() {
  lastResponseAt = null;
  waking = false;
}
