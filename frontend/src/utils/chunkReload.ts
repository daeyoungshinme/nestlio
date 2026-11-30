/** 배포 뒤 옛 탭이 이전 해시의 청크(lazy 라우트)를 불러오다 실패하면(vite:preloadError) 한 번 새로고침해 새 index.html과
 * 새 청크 이름을 받는다. 같은 탭에서 연달아 실패하면(새로고침해도 안 되는 진짜 오류) 다시 새로고침하지 않고 원래 오류를
 * 그대로 둔다 — 무한 새로고침 방지. 표시는 sessionStorage(탭 단위)에 남긴다. */
export const CHUNK_RELOAD_KEY = "nestlio:chunk-reload-at";
const RETRY_AFTER_MS = 60_000;

export function handlePreloadError(event: Event, now: number = Date.now(), reload: () => void = () => window.location.reload()) {
  let last: number | null = null;
  try {
    const raw = sessionStorage.getItem(CHUNK_RELOAD_KEY);
    last = raw ? Number(raw) : null;
    if (last !== null && now - last < RETRY_AFTER_MS) return;
    sessionStorage.setItem(CHUNK_RELOAD_KEY, String(now));
  } catch {
    return; // 저장소를 못 쓰면 반복 여부를 알 수 없다 — 새로고침하지 않는다
  }
  event.preventDefault();
  reload();
}

export function installChunkReload() {
  window.addEventListener("vite:preloadError", (event) => handlePreloadError(event));
}
