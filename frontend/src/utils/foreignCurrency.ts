import type { ForeignCurrency } from "@/types";

/** 외화 통화 이름 — 백엔드 `app/constants/currencies.py`와 같은 순서·값(드리프트 가드가 값 집합을 대조한다). */
export const FOREIGN_CURRENCY_LABEL: Record<ForeignCurrency, string> = {
  USD: "미국 달러",
  JPY: "일본 엔",
  EUR: "유로",
  CNY: "중국 위안",
  GBP: "영국 파운드",
  VND: "베트남 동",
  THB: "태국 바트",
  TWD: "대만 달러",
  HKD: "홍콩 달러",
  SGD: "싱가포르 달러",
  PHP: "필리핀 페소",
  AUD: "호주 달러",
  CAD: "캐나다 달러",
  NZD: "뉴질랜드 달러",
  CHF: "스위스 프랑",
  MYR: "말레이시아 링깃",
  IDR: "인도네시아 루피아",
};

export const FOREIGN_CURRENCIES = Object.keys(FOREIGN_CURRENCY_LABEL) as ForeignCurrency[];

/** 금액 앞에 붙일 기호 — 다른 통화와 헷갈리지 않는 것만. 나머지는 통화 코드를 띄어 붙인다. */
const SYMBOL: Partial<Record<ForeignCurrency, string>> = {
  USD: "$",
  JPY: "¥",
  EUR: "€",
  GBP: "£",
  VND: "₫",
  THB: "฿",
  PHP: "₱",
};

export function isForeignCurrency(value: unknown): value is ForeignCurrency {
  return typeof value === "string" && value in FOREIGN_CURRENCY_LABEL;
}

/** "¥3,000"·"$12.5"·"HKD 300" — 소수는 있을 때만 둘째 자리까지. */
export function formatForeign(currency: ForeignCurrency, amount: string | number): string {
  const n = Number(amount);
  const digits = new Intl.NumberFormat("ko-KR", { maximumFractionDigits: 2 }).format(Number.isFinite(n) ? n : 0);
  const symbol = SYMBOL[currency];
  return symbol ? `${symbol}${digits}` : `${currency} ${digits}`;
}

/** 외화 금액·환율 입력 정리 — 숫자와 소수점 하나만, 소수는 `decimals`자리까지. */
export function sanitizeDecimal(raw: string, decimals: number): string {
  const cleaned = raw.replace(/,/g, "").replace(/[^\d.]/g, "");
  const [whole, ...rest] = cleaned.split(".");
  if (rest.length === 0) return whole;
  return `${whole}.${rest.join("").slice(0, decimals)}`;
}

/** 외화 금액 × 환율을 원 단위로 반올림한 원화 금액(서버 `whole_won`과 같은 반올림). 둘 중 하나가 없거나 0이면 "". */
export function wonFromForeign(foreignAmount: string, rate: string): string {
  const a = Number(foreignAmount);
  const r = Number(rate);
  if (!foreignAmount || !rate || !Number.isFinite(a) || !Number.isFinite(r) || a <= 0 || r <= 0) return "";
  const won = Math.round(a * r);
  return won > 0 ? String(won) : "";
}

/** 저장된 원화 금액과 외화 금액으로 되짚은 환율(수정 폼 표시용) — 소수 넷째 자리까지. */
export function impliedRate(wonAmount: string, foreignAmount: string): string {
  const w = Number(wonAmount);
  const a = Number(foreignAmount);
  if (!Number.isFinite(w) || !Number.isFinite(a) || w <= 0 || a <= 0) return "";
  return String(Math.round((w / a) * 10_000) / 10_000);
}

/** 통화마다 마지막으로 쓴 환율 — 이 기기에만(바깥 환율 API는 쓰지 않는다, 카드사 환율은 그날 영수증이 정확하다). */
const RATE_KEY = "nestlio:last-fx-rate";

function readRates(): Partial<Record<ForeignCurrency, string>> {
  try {
    const raw = window.localStorage.getItem(RATE_KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : null;
    if (typeof parsed !== "object" || parsed === null) return {};
    const out: Partial<Record<ForeignCurrency, string>> = {};
    for (const [key, value] of Object.entries(parsed)) {
      if (isForeignCurrency(key) && typeof value === "string" && /^\d+(\.\d+)?$/.test(value) && Number(value) > 0) {
        out[key] = value;
      }
    }
    return out;
  } catch {
    return {}; // 손상된 값·localStorage 접근 불가
  }
}

export function loadLastRate(currency: ForeignCurrency): string {
  return readRates()[currency] ?? "";
}

export function saveLastRate(currency: ForeignCurrency, rate: string): void {
  if (!/^\d+(\.\d+)?$/.test(rate) || Number(rate) <= 0) return;
  try {
    window.localStorage.setItem(RATE_KEY, JSON.stringify({ ...readRates(), [currency]: rate }));
  } catch {
    // 저장 못 해도 다음에 환율을 다시 적으면 될 뿐이다
  }
}

/** 마지막으로 외화를 적은 통화 — "외화로 냈어요"를 켜면 이 통화로 시작한다(없으면 USD). */
const CURRENCY_KEY = "nestlio:last-fx-currency";

export function loadLastCurrency(): ForeignCurrency {
  try {
    const raw = window.localStorage.getItem(CURRENCY_KEY);
    return isForeignCurrency(raw) ? raw : "USD";
  } catch {
    return "USD";
  }
}

export function saveLastCurrency(currency: ForeignCurrency): void {
  try {
    window.localStorage.setItem(CURRENCY_KEY, currency);
  } catch {
    // 무시
  }
}
