import type { GiftDirection, GiftEventKind, GiftOut, GiftPersonOut, TransactionOut } from "@/types";
import { absAmount, isRefund } from "@/utils/refund";
import { formatDate, formatKrw } from "@/utils/format";

export const GIFT_DIRECTION_LABEL: Record<GiftDirection, string> = { given: "낸 돈", received: "받은 돈" };
export const GIFT_EVENT_KIND_LABEL: Record<GiftEventKind, string> = {
  wedding: "결혼식",
  funeral: "장례식",
  first_birthday: "돌잔치",
  other: "기타",
};
/** 금액 칸 아래 빠른 칩(원). */
export const GIFT_QUICK_AMOUNTS = ["50000", "100000", "200000"] as const;
/** 가계부에도 적을 때 기본 카테고리 이름(서버 `gift_ledger_service.DEFAULT_CATEGORY_NAME`). */
export const GIFT_DEFAULT_CATEGORY_NAME = "경조사비";

/** 거래 수정 폼이 "경조사 장부에 적기"를 보일지 — 이름에 "경조사"가 든 카테고리의 지출(저축·환불 제외).
 * 서버는 저축 아닌 지출·환불 아님만 보고(400) 카테고리 이름은 보지 않는다 — 이건 버튼을 아무 지출에나 띄우지 않으려는 것. */
export function canRecordGift(tx: TransactionOut): boolean {
  return (
    tx.type === "expense" &&
    !isRefund(tx) &&
    !tx.category.is_savings &&
    tx.savings_product_id === null &&
    tx.category.name.includes("경조사")
  );
}

/** 지출에서 연 경조사 폼에 채울 값 — 메모는 거래 메모, 누구 쪽 손님은 쓴 사람. */
export function giftPrefillOf(tx: TransactionOut) {
  return {
    transaction_id: tx.id,
    amount: absAmount(tx.amount),
    event_date: tx.transaction_date,
    memo: tx.description,
    side_user_id: tx.owner_user_id,
  };
}

/** "2026.05.09 결혼식 · 받음 100,000원" — 지난 기록 한 줄. */
export function giftRecordLine(gift: GiftOut): string {
  const verb = gift.direction === "received" ? "받음" : "냄";
  return `${formatDate(gift.event_date)} ${GIFT_EVENT_KIND_LABEL[gift.event_kind]} · ${verb} ${formatKrw(gift.amount)}`;
}

/** 받은 만큼 아직 덜 돌려드린 금액(원) — 없으면 0. */
export function owedAmount(person: Pick<GiftPersonOut, "balance">): number {
  return Math.max(0, Number(person.balance));
}

/** 최근 해부터 연도별로 묶는다(기록은 서버가 최근 순으로 준다). */
export function groupGiftsByYear(gifts: GiftOut[]): { year: string; gifts: GiftOut[] }[] {
  const groups: { year: string; gifts: GiftOut[] }[] = [];
  for (const gift of gifts) {
    const year = gift.event_date.slice(0, 4);
    const last = groups[groups.length - 1];
    if (last?.year === year) last.gifts.push(gift);
    else groups.push({ year, gifts: [gift] });
  }
  return groups;
}

/** 사람 검색 — 서버 `name_key`처럼 공백을 정리하고 대소문자를 무시한다. */
export function matchesGiftName(name: string, query: string): boolean {
  const key = (value: string) => value.trim().replace(/\s+/g, " ").toLocaleLowerCase();
  return key(name).includes(key(query));
}
