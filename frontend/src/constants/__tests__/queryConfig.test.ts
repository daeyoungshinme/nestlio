import { describe, expect, it } from "vitest";
import { shouldPersistQueryKey } from "@/constants/queryConfig";
import { QUERY_KEYS } from "@/constants/queryKeys";

describe("shouldPersistQueryKey", () => {
  it("한 달 거래 목록은 남기고 검색어가 걸린 목록은 뺀다", () => {
    const month = { date_from: "2026-08-01", date_to: "2026-08-31" };
    expect(shouldPersistQueryKey(QUERY_KEYS.transactions({ ...month, q: undefined }))).toBe(true);
    expect(shouldPersistQueryKey(QUERY_KEYS.transactions({ ...month, q: "커피" }))).toBe(false);
    expect(shouldPersistQueryKey(QUERY_KEYS.transactions({ scope: "all", q: "커피" }))).toBe(false);
  });

  it("영속 대상이 아닌 키는 남기지 않는다", () => {
    expect(shouldPersistQueryKey(QUERY_KEYS.accounts)).toBe(true);
    expect(shouldPersistQueryKey(QUERY_KEYS.recurring)).toBe(false);
  });
});
