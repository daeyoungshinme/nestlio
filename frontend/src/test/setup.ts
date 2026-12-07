import "@testing-library/jest-dom/vitest";

// jsdom은 matchMedia를 구현하지 않는다 - themeStore의 시스템 다크모드 감지가 참조하므로 최소 스텁을 채운다.
if (typeof window !== "undefined" && !window.matchMedia) {
  window.matchMedia = (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  }) as unknown as MediaQueryList;
}

// jsdom엔 ResizeObserver가 없다 — Tabs의 활성 표시·useScrollFadeMask가 쓴다(페이지 테스트가 실제 Tabs를 그린다).
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
} as unknown as typeof ResizeObserver;

// jsdom엔 scrollIntoView가 없다 — 딥링크(?section=·?date=)로 들어온 화면이 그 위치로 스크롤한다.
if (typeof Element !== "undefined") Element.prototype.scrollIntoView ??= () => {};
