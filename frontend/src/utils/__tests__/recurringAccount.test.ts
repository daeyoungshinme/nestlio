import { describe, expect, it } from "vitest";
import { account } from "@/test/fixtures";
import type { CardWithUsageOut, RecurringOut } from "@/types";
import { needsAccount } from "@/utils/recurringAccount";

const ACCOUNTS = [{ account: account({ id: 1 }), balance: "0" }];
const CARDS = [{ card: { id: 5 } } as CardWithUsageOut];
const item = (overrides: Partial<RecurringOut>) =>
  ({
    is_active: true,
    account_id: null,
    card_id: null,
    payment_method: null,
    end_date: null,
    next_due_date: "2026-12-20",
    ...overrides,
  }) as RecurringOut;

describe("needsAccount", () => {
  it.each([
    [{}, true],
    [{ payment_method: "transfer" as const }, true],
    [{ account_id: 99 }, true], // 비활성이 된 계좌
    [{ card_id: 99 }, true], // 비활성이 된 카드
    [{ account_id: 1 }, false],
    [{ card_id: 5 }, false],
    [{ card_id: 99, account_id: 1 }, false], // 카드는 꺼졌어도 결제계좌로 기록된다
    [{ payment_method: "cash" as const }, false],
    [{ is_active: false }, false],
    [{ end_date: "2026-12-01" }, false], // 기간이 끝난 것
  ])("%o → %s", (overrides, expected) => {
    expect(needsAccount(item(overrides), ACCOUNTS, CARDS)).toBe(expected);
  });
});
