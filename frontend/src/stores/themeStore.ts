import { create } from "zustand";

/** `public/theme-init.js`(첫 페인트 전에 `.dark`를 붙이는 동기 스크립트)도 같은 키·값을 읽는다 — 바꾸면 같이 바꾼다. */
export const THEME_KEY = "nestlio:theme";
const DARK_QUERY = "(prefers-color-scheme: dark)";

/** 주소창·상태바 색(`<meta name="theme-color">`) — 라이트는 manifest의 브랜드 색, 다크는 배경(gray-950). */
export const THEME_COLOR = { light: "#7E14FF", dark: "#030712" } as const;

/** 저장값 없음 = 시스템 설정을 따른다. */
export type ThemeMode = "light" | "dark" | "system";

function readMode(): ThemeMode {
  const saved = localStorage.getItem(THEME_KEY);
  return saved === "dark" || saved === "light" ? saved : "system";
}

function systemDark(): boolean {
  return window.matchMedia(DARK_QUERY).matches;
}

function resolveDark(mode: ThemeMode): boolean {
  return mode === "system" ? systemDark() : mode === "dark";
}

interface ThemeState {
  mode: ThemeMode;
  isDark: boolean;
  setMode: (mode: ThemeMode) => void;
}

export const useThemeStore = create<ThemeState>((set) => {
  const mode = readMode();
  return {
    mode,
    isDark: resolveDark(mode),
    setMode: (next) => {
      if (next === "system") localStorage.removeItem(THEME_KEY);
      else localStorage.setItem(THEME_KEY, next);
      set({ mode: next, isDark: resolveDark(next) });
    },
  };
});

// "시스템 설정"이면 OS 다크모드 전환(저녁 자동 전환 등)을 바로 따른다.
window.matchMedia(DARK_QUERY).addEventListener?.("change", () => {
  if (useThemeStore.getState().mode === "system") useThemeStore.setState({ isDark: systemDark() });
});

/** `<html>`의 `.dark`와 theme-color 메타를 맞춘다(App이 isDark가 바뀔 때마다 부른다). */
export function applyTheme(isDark: boolean): void {
  document.documentElement.classList.toggle("dark", isDark);
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", isDark ? THEME_COLOR.dark : THEME_COLOR.light);
}
