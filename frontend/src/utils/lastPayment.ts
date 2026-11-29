import { PAYMENT_METHOD_LABEL } from "@/constants/transactions";
import type { PaymentMethod } from "@/types";

/** 마지막으로 새 지출에 쓴 결제(카드 또는 결제수단)와 계좌 — 다음 새 지출의 기본값. 사람마다 따로(같은 기기를
 * 부부가 번갈아 쓸 수 있다). 서버에 두지 않는 건 기기·사람별 입력 습관일 뿐이라서다. */
export interface LastPayment {
  card_id: string;
  payment_method: PaymentMethod | "";
  account_id: string;
}

const storageKey = (userId: string) => `nestlio:last-payment:${userId}`;

function isPaymentMethod(value: unknown): value is PaymentMethod {
  return typeof value === "string" && value in PAYMENT_METHOD_LABEL;
}

export function loadLastPayment(userId: string | undefined): LastPayment | null {
  if (!userId) return null;
  try {
    const raw = window.localStorage.getItem(storageKey(userId));
    if (!raw) return null;
    const parsed: unknown = JSON.parse(raw);
    if (typeof parsed !== "object" || parsed === null) return null;
    const { card_id, payment_method, account_id } = parsed as Record<string, unknown>;
    return {
      card_id: typeof card_id === "string" && /^\d*$/.test(card_id) ? card_id : "",
      payment_method: isPaymentMethod(payment_method) ? payment_method : "",
      account_id: typeof account_id === "string" && /^\d*$/.test(account_id) ? account_id : "",
    };
  } catch {
    return null; // 손상된 값·localStorage 접근 불가(프라이빗 모드 등)
  }
}

export function saveLastPayment(userId: string | undefined, payment: LastPayment): void {
  if (!userId) return;
  try {
    window.localStorage.setItem(storageKey(userId), JSON.stringify(payment));
  } catch {
    // 저장 못 해도 다음 입력의 기본값이 없을 뿐이다
  }
}
