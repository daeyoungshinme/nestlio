import { beforeEach, describe, expect, it } from "vitest";
import { applyTheme, THEME_COLOR, useThemeStore } from "@/stores/themeStore";

describe("themeStore", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("setMode persists light/dark and clears the key for system", () => {
    useThemeStore.getState().setMode("dark");
    expect(useThemeStore.getState()).toMatchObject({ mode: "dark", isDark: true });
    expect(localStorage.getItem("nestlio:theme")).toBe("dark");

    useThemeStore.getState().setMode("system");
    // 테스트 setup의 matchMedia 스텁은 matches=false(시스템 라이트)
    expect(useThemeStore.getState()).toMatchObject({ mode: "system", isDark: false });
    expect(localStorage.getItem("nestlio:theme")).toBeNull();
  });

  it("applyTheme toggles the dark class and the theme-color meta", () => {
    const meta = document.createElement("meta");
    meta.name = "theme-color";
    document.head.appendChild(meta);

    applyTheme(true);
    expect(document.documentElement).toHaveClass("dark");
    expect(meta.content).toBe(THEME_COLOR.dark);

    applyTheme(false);
    expect(document.documentElement).not.toHaveClass("dark");
    expect(meta.content).toBe(THEME_COLOR.light);
    meta.remove();
  });
});
