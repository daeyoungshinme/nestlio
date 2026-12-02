import { NON_CARD_PAYMENT_METHODS } from "@/constants/transactions";
import { saveLastPayment } from "@/utils/lastPayment";
import type { CardOut, PaymentMethod } from "@/types";

/** 거래 폼의 결제 칸 값·선택지·변경 규칙(순수 함수) — 상태는 `useTransactionForm`이 들고 있다.
 * "결제" 선택 하나가 카드(`card:id`)와 카드가 아닌 결제수단(`method:값`)을 함께 고른다. */

export const CARD_PREFIX = "card:";
export const METHOD_PREFIX = "method:";

interface PaymentFields {
  card_id: string;
  payment_method: PaymentMethod | "";
  account_id: string;
}

/** 결제 선택칸의 현재 값 — 카드가 있으면 카드, 없으면 결제수단. */
export function paymentSelectValue(values: PaymentFields): string {
  if (values.card_id) return `${CARD_PREFIX}${values.card_id}`;
  return values.payment_method ? `${METHOD_PREFIX}${values.payment_method}` : "";
}

/** 결제수단 선택지 — 카드 없이 신용/체크로 기록된 예전 거래는 그 값을 선택지에 남긴다. */
export function paymentMethodOptions(values: PaymentFields): readonly PaymentMethod[] {
  return values.payment_method && !values.card_id && !NON_CARD_PAYMENT_METHODS.includes(values.payment_method)
    ? [...NON_CARD_PAYMENT_METHODS, values.payment_method]
    : NON_CARD_PAYMENT_METHODS;
}

/** 결제 선택을 바꿨을 때 바뀌는 칸. 카드를 고르면 계좌를 그 카드의 결제계좌로 맞추고, 원래 카드로 되돌리면 저장된
 * 계좌로 돌린다(서버도 카드가 그대로면 저장된 계좌를 유지한다). 결제수단을 고르면 카드를 비운다. */
export function paymentChangeFields(
  raw: string,
  cardOptions: readonly CardOut[],
  initial: { card_id?: string; account_id?: string } | undefined,
): Partial<PaymentFields> {
  if (raw.startsWith(CARD_PREFIX)) {
    const cardId = raw.slice(CARD_PREFIX.length);
    const card = cardOptions.find((c) => String(c.id) === cardId);
    const accountId =
      cardId === (initial?.card_id ?? "")
        ? (initial?.account_id ?? "")
        : card?.payment_account_id
          ? String(card.payment_account_id)
          : "";
    return { card_id: cardId, account_id: accountId };
  }
  const method = raw.startsWith(METHOD_PREFIX) ? (raw.slice(METHOD_PREFIX.length) as PaymentMethod) : "";
  return { card_id: "", payment_method: method };
}

/** 카드를 빼고 저장해야 하는지 — 그 사이 비활성화·삭제된 카드면 true(새 거래엔 활성 카드만 지정할 수 있다 — 400).
 * 카드 목록을 아직 못 받았으면(`options === undefined`) 판단하지 않는다 — 빈 목록으로 보면 카드 없이 저장된다
 * (서버가 마지막으로 검증한다). */
export function isStaleCard(cardId: string | number | null | undefined, options: readonly CardOut[] | undefined): boolean {
  if (!cardId || options === undefined) return false;
  return !options.some((c) => String(c.id) === String(cardId));
}

const FAILED = Symbol("failed");

/** 저장이 성공한 뒤에만 그 사람의 마지막 결제·계좌를 기억한다(`onSubmit`이 `mutateAsync` Promise를 돌려줄 때).
 * 실패는 전역 뮤테이션 토스트가 알린다 — 여기서 거부를 받아 두지 않으면 "Uncaught (in promise)"로 샌다. */
export function rememberPaymentWhenSaved(saved: unknown, spender: string | undefined, payment: PaymentFields): void {
  void Promise.resolve(saved)
    .catch(() => FAILED)
    .then((result) => {
      if (result !== FAILED) {
        saveLastPayment(spender, {
          card_id: payment.card_id,
          payment_method: payment.payment_method,
          account_id: payment.account_id,
        });
      }
    });
}
