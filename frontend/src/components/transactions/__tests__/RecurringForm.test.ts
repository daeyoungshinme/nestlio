import { describe, expect, it } from "vitest";
import { buildRecurringPayload } from "@/components/transactions/RecurringForm";
import type { RecurringFormValues } from "@/components/transactions/RecurringForm";
import type { CategoryOut } from "@/types";

const categories = [
  { id: 1, name: "식비", is_savings: false },
  { id: 9, name: "저축", is_savings: true },
] as unknown as CategoryOut[];

const base: RecurringFormValues = {
  amount_varies: false,
  name: "적금",
  category_id: "9",
  amount: "500000",
  type: "expense",
  frequency: "monthly",
  days_of_month: [],
  start_date: "2026-07-05",
  end_date: "",
  reminder_days_before: "3",
  savings_product_id: "4",
  loan_id: "",
  card_id: "",
  account_id: "",
  payment_method: "",
  owner_user_id: "",
  tags: [],
  backfill: false,
  holiday_rule: "none",
};

// 주말·공휴일 규칙 — 칸이 없던 옛 응답으로 연 수정 폼(null)은 보내지 않아 서버가 그대로 둔다.
describe("buildRecurringPayload holiday_rule", () => {
  it("sends the chosen rule and omits it when unknown", () => {
    expect(buildRecurringPayload({ ...base, holiday_rule: "next" }, categories).holiday_rule).toBe("next");
    expect(buildRecurringPayload({ ...base, holiday_rule: null }, categories)).not.toHaveProperty("holiday_rule");
  });
});

// 지난 회차도 적기는 켰을 때만 보낸다 — 수정(PUT) 스키마에는 이 칸이 없다.
describe("buildRecurringPayload backfill", () => {
  it("sends backfill only when it is on", () => {
    expect(buildRecurringPayload(base, categories)).not.toHaveProperty("backfill");
    expect(buildRecurringPayload({ ...base, backfill: true }, categories).backfill).toBe(true);
  });
});

// 저축 카테고리 반복거래만 상품을 보낸다 — 카테고리를 바꾼 뒤 남은 상품 id가 따라가면 서버가 400을 낸다.
describe("buildRecurringPayload", () => {
  it("sends the savings product for a savings-category expense", () => {
    expect(buildRecurringPayload(base, categories).savings_product_id).toBe(4);
  });

  it("drops the product when the category is not a savings category", () => {
    expect(buildRecurringPayload({ ...base, category_id: "1" }, categories).savings_product_id).toBeNull();
  });

  it("sends null when no product is chosen", () => {
    expect(buildRecurringPayload({ ...base, savings_product_id: "" }, categories).savings_product_id).toBeNull();
  });
});

// 결제 칸 — 자동 생성 거래가 계좌 잔액·부부별 집계에 들어가게 함께 보낸다.
describe("buildRecurringPayload payment fields", () => {
  const rent = { ...base, category_id: "1", savings_product_id: "" };

  it("sends card, account, method and owner for an expense", () => {
    const payload = buildRecurringPayload(
      { ...rent, card_id: "3", account_id: "7", payment_method: "debit_card", owner_user_id: "u-1" },
      categories,
    );
    expect(payload).toMatchObject({ card_id: 3, account_id: 7, payment_method: "debit_card", owner_user_id: "u-1" });
  });

  it("sends nulls for empty choices (공통, no card)", () => {
    expect(buildRecurringPayload(rent, categories)).toMatchObject({
      card_id: null,
      account_id: null,
      payment_method: null,
      owner_user_id: null,
    });
  });

  it("keeps only the account for income", () => {
    const payload = buildRecurringPayload(
      { ...rent, type: "income", card_id: "3", account_id: "7", payment_method: "credit_card" },
      categories,
    );
    expect(payload).toMatchObject({ card_id: null, payment_method: null, account_id: 7 });
  });

  it("sends tags, and omits them when the form never knew them (null)", () => {
    expect(buildRecurringPayload({ ...base, tags: ["집"] }, categories).tags).toEqual(["집"]);
    expect(buildRecurringPayload({ ...base, tags: [] }, categories).tags).toEqual([]);
    expect(buildRecurringPayload({ ...base, tags: null }, categories)).not.toHaveProperty("tags");
  });
});

// 대출 상환 — 저축·수입으로 바꾼 뒤 남은 대출 id가 따라가면 서버가 400을 낸다.
describe("buildRecurringPayload loan link", () => {
  it("sends the loan only for non-savings expenses", () => {
    const rent = { ...base, category_id: "1", savings_product_id: "", loan_id: "5" };
    expect(buildRecurringPayload(rent, categories).loan_id).toBe(5);
    expect(buildRecurringPayload({ ...rent, type: "income" }, categories).loan_id).toBeNull();
    expect(buildRecurringPayload({ ...rent, category_id: "9" }, categories).loan_id).toBeNull();
  });
});
