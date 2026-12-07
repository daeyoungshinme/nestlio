// 첫 페인트 전에 다크모드를 적용한다 — React가 뜬 뒤에야 `.dark`를 붙이면 다크모드 사용자에게 흰 화면이 한 번 번쩍인다.
// CSP(script-src 'self')가 인라인 스크립트를 막아 별도 파일로 둔다. 키·값·색은 src/stores/themeStore.ts와 같아야 한다.
(function () {
  try {
    var saved = localStorage.getItem("nestlio:theme");
    var dark = saved === "dark" || (saved !== "light" && window.matchMedia("(prefers-color-scheme: dark)").matches);
    if (!dark) return;
    document.documentElement.classList.add("dark");
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", "#030712");
  } catch {
    // localStorage 접근이 막힌 환경 — 라이트로 그리고 App이 다시 맞춘다.
  }
})();
