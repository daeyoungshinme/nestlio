import { describe, expect, it } from "vitest";
import { canRecordGift, giftPrefillOf, groupGiftsByYear, matchesGiftName, owedAmount } from "@/utils/gifts";
import type { GiftOut, TransactionOut } from "@/types";

function tx(overrides: Partial<TransactionOut> = {}, category: Partial<TransactionOut["category"]> = {}): TransactionOut {
  return {
    id: 5,
    type: "expense",
    amount: "100000",
    transaction_date: "2026-12-20",
    description: "민준 결혼식",
    savings_product_id: null,
    owner_user_id: "u-partner",
    refund_of_id: null,
    category: { name: "경조사비", is_savings: false, ...category },
    ...overrides,
  } as TransactionOut;
}

describe("canRecordGift", () => {
  it("경조사 카테고리의 지출만", () => {
    expect(canRecordGift(tx())).toBe(true);
    expect(canRecordGift(tx({}, { name: "식비" }))).toBe(false);
    expect(canRecordGift(tx({ type: "income" }))).toBe(false);
    expect(canRecordGift(tx({ amount: "-100000" }))).toBe(false);
    expect(canRecordGift(tx({}, { is_savings: true }))).toBe(false);
  });

  it("채울 값은 그 거래의 금액·날짜·메모·쓴 사람", () => {
    expect(giftPrefillOf(tx())).toEqual({
      transaction_id: 5,
      amount: "100000",
      event_date: "2026-12-20",
      memo: "민준 결혼식",
      side_user_id: "u-partner",
    });
  });
});

describe("경조사 표시 헬퍼", () => {
  it("덜 드린 금액은 받은 쪽이 많을 때만", () => {
    expect(owedAmount({ balance: "50000" })).toBe(50000);
    expect(owedAmount({ balance: "-50000" })).toBe(0);
  });

  it("이름 찾기는 공백·대소문자를 가리지 않는다", () => {
    expect(matchesGiftName("Kim  Minjun", "kim minjun")).toBe(true);
    expect(matchesGiftName("김민준", "서연")).toBe(false);
  });

  it("최근 해부터 묶는다", () => {
    const gifts = [{ event_date: "2026-05-01" }, { event_date: "2026-01-01" }, { event_date: "2025-12-01" }] as GiftOut[];
    expect(groupGiftsByYear(gifts).map((g) => [g.year, g.gifts.length])).toEqual([
      ["2026", 2],
      ["2025", 1],
    ]);
  });
});
