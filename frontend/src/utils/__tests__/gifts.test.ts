import { describe, expect, it } from "vitest";
import {
  canRecordGift,
  giftEventWhen,
  giftPrefillOf,
  giftTotalsLine,
  groupGiftsByYear,
  guessGiftEventKind,
  matchesGiftName,
  owedAmount,
} from "@/utils/gifts";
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

describe("경조사 일정 헬퍼", () => {
  it("일정 제목으로 경조사 종류를 짐작한다", () => {
    expect(guessGiftEventKind("민준이 결혼식")).toBe("wedding");
    expect(guessGiftEventKind("서연 부친상 조문")).toBe("funeral");
    expect(guessGiftEventKind("하준 돌잔치")).toBe("first_birthday");
    expect(guessGiftEventKind("병원")).toBeNull();
  });

  it("행사가 며칠 전인지 말한다", () => {
    expect(giftEventWhen("2026-07-15", "2026-07-15")).toBe("오늘");
    expect(giftEventWhen("2026-07-14", "2026-07-15")).toBe("어제");
    expect(giftEventWhen("2026-07-13", "2026-07-15")).toBe("그제");
    expect(giftEventWhen("2026-07-05", "2026-07-15")).toBe("10일 전");
  });

  it("주고받은 합을 한 줄로", () => {
    expect(giftTotalsLine({ given_total: "50000", received_total: "100000" })).toBe(
      "지금까지 낸 돈 50,000원 · 받은 돈 100,000원",
    );
    expect(giftTotalsLine({ given_total: "0", received_total: "0" })).toBe("장부에 처음 적는 분이에요");
  });
});
