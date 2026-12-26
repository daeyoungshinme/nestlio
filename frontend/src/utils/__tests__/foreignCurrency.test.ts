import { beforeEach, describe, expect, it } from "vitest";
import {
  formatForeign,
  impliedRate,
  loadLastCurrency,
  loadLastRate,
  sanitizeDecimal,
  saveLastRate,
  wonFromForeign,
} from "@/utils/foreignCurrency";

beforeEach(() => window.localStorage.clear());

describe("formatForeign", () => {
  it("uses a symbol for unambiguous currencies and the code otherwise", () => {
    expect(formatForeign("JPY", "3000.00")).toBe("¥3,000");
    expect(formatForeign("USD", "12.50")).toBe("$12.5");
    expect(formatForeign("HKD", "300")).toBe("HKD 300");
  });
});

describe("wonFromForeign", () => {
  it("rounds to whole won and is empty without both values", () => {
    expect(wonFromForeign("3000", "9.153")).toBe("27459");
    expect(wonFromForeign("12.5", "1388.6")).toBe("17358");
    expect(wonFromForeign("", "9")).toBe("");
    expect(wonFromForeign("10", "")).toBe("");
    expect(wonFromForeign("0", "9")).toBe("");
  });
});

describe("impliedRate", () => {
  it("derives the rate from stored won and foreign amounts", () => {
    expect(impliedRate("27459", "3000.00")).toBe("9.153");
    expect(impliedRate("0", "3000")).toBe("");
  });
});

describe("sanitizeDecimal", () => {
  it("keeps digits and one dot with limited decimals", () => {
    expect(sanitizeDecimal("1,234.567", 2)).toBe("1234.56");
    expect(sanitizeDecimal("12a.3.4", 4)).toBe("12.34");
    expect(sanitizeDecimal("500", 2)).toBe("500");
  });
});

describe("remembered rate", () => {
  it("keeps one rate per currency and ignores broken values", () => {
    saveLastRate("JPY", "9.1");
    saveLastRate("USD", "1400");
    saveLastRate("USD", "abc");
    expect(loadLastRate("JPY")).toBe("9.1");
    expect(loadLastRate("USD")).toBe("1400");
    window.localStorage.setItem("nestlio:last-fx-rate", "{broken");
    expect(loadLastRate("JPY")).toBe("");
  });

  it("starts with USD when no currency was remembered", () => {
    window.localStorage.setItem("nestlio:last-fx-currency", "KRW");
    expect(loadLastCurrency()).toBe("USD");
  });
});
