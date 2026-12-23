import { afterEach, describe, expect, it } from "vitest";
import {
  holidayRuleSuggestions,
  loadDismissedHolidayRule,
  saveDismissedHolidayRule,
  suggestedHolidayRule,
} from "@/utils/holidayRuleSuggestion";
import type { RecurringOut } from "@/types";

const base = {
  id: 1,
  type: "expense",
  frequency: "monthly",
  is_active: true,
  end_date: null,
  next_due_date: "2026-08-25",
  holiday_rule: "none",
  account_id: 11,
  card_id: null,
  payment_method: "transfer",
} as unknown as RecurringOut;

afterEach(() => window.localStorage.clear());

describe("suggestedHolidayRule", () => {
  it("통장 이체 지출은 다음 평일, 통장으로 들어오는 수입은 전 평일", () => {
    expect(suggestedHolidayRule(base)).toBe("next");
    expect(suggestedHolidayRule({ ...base, payment_method: null })).toBe("next");
    expect(suggestedHolidayRule({ ...base, type: "income" })).toBe("prev");
    expect(suggestedHolidayRule({ ...base, frequency: "yearly" })).toBe("next");
  });

  it("카드·현금·통장 없음·매주·끝났거나 이미 정한 것은 권하지 않는다", () => {
    expect(suggestedHolidayRule({ ...base, card_id: 5 })).toBeNull();
    expect(suggestedHolidayRule({ ...base, payment_method: "credit_card" })).toBeNull();
    expect(suggestedHolidayRule({ ...base, payment_method: "debit_card" })).toBeNull();
    expect(suggestedHolidayRule({ ...base, payment_method: "cash" })).toBeNull();
    expect(suggestedHolidayRule({ ...base, account_id: null })).toBeNull();
    expect(suggestedHolidayRule({ ...base, frequency: "weekly" })).toBeNull();
    expect(suggestedHolidayRule({ ...base, is_active: false })).toBeNull();
    expect(suggestedHolidayRule({ ...base, end_date: "2026-08-01" })).toBeNull();
    expect(suggestedHolidayRule({ ...base, holiday_rule: "prev" })).toBeNull();
    expect(suggestedHolidayRule({ ...base, holiday_rule: undefined })).toBeNull(); // 옛 응답
  });
});

describe("holidayRuleSuggestions", () => {
  it("넘긴 것은 빼고, 넘긴 목록은 이 기기에 남는다", () => {
    const items = [base, { ...base, id: 2, type: "income" } as RecurringOut];
    saveDismissedHolidayRule(new Set([1]));

    expect(holidayRuleSuggestions(items, loadDismissedHolidayRule())).toEqual([{ item: items[1], rule: "prev" }]);
  });

  it("손상된 저장값은 없는 것으로 본다", () => {
    window.localStorage.setItem("nestlio:holidayRuleNudgeDismissed", "{");
    expect(loadDismissedHolidayRule().size).toBe(0);
  });
});
