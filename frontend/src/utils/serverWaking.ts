import { APP_EVENTS } from "@/constants/events";

/** "서버를 깨우는 중" 판정 — Render 무료 백엔드는 15분 미사용 시 잠들어 첫 API 요청이 30~60초 걸린다.
 * 정적 프론트는 바로 뜨므로, 그동안 화면 위에 안내 배너(`ServerWakingBanner`)를 띄운다.
 *
 * - 마지막 응답 뒤 `SLEEP_AFTER_MS`가 지났거나(또는 아직 응답을 받은 적이 없을 때) 요청이 `SLOW_MS`를 넘기면 깨우는 중.
 *   이미 깨어 있는 서버의 느린 요청(growlio 동기화 등)엔 띄우지 않는다.
 * - 응답 없음·502/503/504(게이트웨이가 백엔드를 못 기다림)도 깨우는 중.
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

/** 요청 시작 — 잠들었을 법하면 `SLOW_MS` 뒤 배너를 띄우는 타이머를 돌려준다(응답 때 `clearTimeout`). */
export function onRequestStart(now: number = Date.now()): ReturnType<typeof setTimeout> | undefined {
  const maybeAsleep = lastResponseAt === null || now - lastResponseAt > SLEEP_AFTER_MS;
  if (!maybeAsleep) return undefined;
  return setTimeout(() => setWaking(true), SLOW_MS);
}

/** 응답(또는 실패) — status가 없으면 네트워크 오류·타임아웃. */
export function onRequestEnd(timer: ReturnType<typeof setTimeout> | undefined, status: number | undefined, now = Date.now()) {
  if (timer !== undefined) clearTimeout(timer);
  if (status === undefined || GATEWAY_STATUSES.has(status)) {
    setWaking(true);
    return;
  }
  lastResponseAt = now;
  setWaking(false);
}

export function isGatewayStatus(status: number | undefined): boolean {
  return status !== undefined && GATEWAY_STATUSES.has(status);
}

/** 테스트 전용 — 모듈 상태 초기화. */
export function resetServerWakingForTest() {
  lastResponseAt = null;
  waking = false;
}
