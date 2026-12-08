import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ledgerServerFilters, useLedgerFilters } from "@/hooks/useLedgerFilters";
import type { CategoryOut, TransactionOut } from "@/types";

const cat = (id: number, c: Partial<CategoryOut> = {}) =>
  ({ id, name: `c${id}`, type: "variable", is_savings: false, sort_order: id, ...c }) as CategoryOut;

const FOOD = cat(1, { sort_order: 2 });
const RENT = cat(2, { type: "fixed", sort_order: 1 });
const SAVINGS = cat(3, { type: "fixed", is_savings: true });
const SALARY = cat(4, { type: "income" as CategoryOut["type"] });

let nextId = 1;
const tx = (category: CategoryOut, t: Partial<TransactionOut> = {}) =>
  ({
    id: nextId++,
    type: "expense",
    transaction_date: "2026-10-01",
    category,
    user: { id: "u1" },
    owner_user_id: "u1",
    ...t,
  }) as TransactionOut;

const items = [
  tx(FOOD, { transaction_date: "2026-10-02" }),
  // u1이 대신 기록했지만 실제로 쓴 사람은 u2
  tx(RENT, { transaction_date: "2026-10-01", owner_user_id: "u2" }),
  tx(SAVINGS, { transaction_date: "2026-10-03" }),
  tx(SALARY, { type: "income", transaction_date: "2026-10-05", owner_user_id: null }),
];

describe("useLedgerFilters", () => {
  it("기본은 전체를 최신 날짜순으로", () => {
    const { result } = renderHook(() => useLedgerFilters(items));
    expect(result.current.filteredTransactions.map((t) => t.transaction_date)).toEqual([
      "2026-10-05",
      "2026-10-03",
      "2026-10-02",
      "2026-10-01",
    ]);
  });

  it("지출 필터는 저축 거래를 빼고, 저축 필터는 저축만", () => {
    const { result } = renderHook(() => useLedgerFilters(items));

    act(() => result.current.onChangeTopFilter("expense"));
    expect(result.current.filteredTransactions.map((t) => t.category.id).sort()).toEqual([1, 2]);
    expect(result.current.showExpenseGroups).toBe(true);
    // 카테고리 칩은 지출·비저축 카테고리를 sort_order 순으로
    expect(result.current.categoryOptions.map((c) => c.id)).toEqual([2, 1]);

    act(() => result.current.onChangeTopFilter("savings"));
    expect(result.current.filteredTransactions.map((t) => t.category.id)).toEqual([3]);
    expect(result.current.categoryOptions).toEqual([]);
  });

  it("상위 필터를 바꾸면 하위 카테고리·지출유형 필터가 전체로 돌아간다", () => {
    const { result } = renderHook(() => useLedgerFilters(items));

    act(() => result.current.onChangeTopFilter("expense"));
    act(() => result.current.onChangeExpenseTypeFilter("fixed"));
    expect(result.current.filteredTransactions.map((t) => t.category.id)).toEqual([2]);
    act(() => result.current.onChangeCategoryFilter(2));
    expect(result.current.showExpenseGroups).toBe(false);

    act(() => result.current.onChangeTopFilter("income"));
    expect(result.current.categoryFilter).toBe("all");
    expect(result.current.expenseTypeFilter).toBe("all");
    expect(result.current.filteredTransactions.map((t) => t.category.id)).toEqual([4]);
  });

  it("사용자 필터는 기록자가 아니라 실제로 쓴 사람 기준이고 모든 구분에 걸리며 카테고리 칩도 좁힌다", () => {
    const { result } = renderHook(() => useLedgerFilters(items));

    act(() => result.current.onChangeUserFilter("u2"));
    expect(result.current.filteredTransactions.map((t) => t.category.id)).toEqual([2]);
    act(() => result.current.onChangeTopFilter("expense"));
    expect(result.current.categoryOptions.map((c) => c.id)).toEqual([2]);
  });

  it("'공통' 필터는 쓴 사람이 지정되지 않은 거래만", () => {
    const { result } = renderHook(() => useLedgerFilters(items));

    act(() => result.current.onChangeUserFilter("shared"));
    expect(result.current.filteredTransactions.map((t) => t.category.id)).toEqual([4]);
  });
});

describe("useLedgerFilters 금액·결제·출처", () => {
  const extra = [
    tx(FOOD, { amount: "12000.00", card_id: 7, account_id: 3, source: "manual" }),
    tx(FOOD, { amount: "-2000.00", card_id: 7, account_id: 3, source: "manual" }), // 환불
    tx(RENT, { amount: "550000.00", card_id: null, account_id: 3, source: "recurring" }),
    tx(FOOD, { amount: "3000.00", card_id: null, account_id: null, source: "import" }),
  ];

  it("금액 범위는 절댓값으로, 결제 계좌는 카드 결제도 포함, 출처는 그대로 거른다", () => {
    const { result } = renderHook(() => useLedgerFilters(extra));

    act(() => result.current.onChangeAmountRange("2000", "12000"));
    expect(result.current.filteredTransactions.map((t) => t.amount).sort()).toEqual(["-2000.00", "12000.00", "3000.00"]);
    expect(result.current.activeCount).toBe(1);

    act(() => result.current.onChangeAmountRange("", ""));
    act(() => result.current.onChangePaymentFilter("account:3"));
    expect(result.current.filteredTransactions).toHaveLength(3);
    act(() => result.current.onChangePaymentFilter("card:7"));
    expect(result.current.filteredTransactions).toHaveLength(2);

    act(() => result.current.onChangePaymentFilter("all"));
    act(() => result.current.onChangeSourceFilter("recurring"));
    expect(result.current.filteredTransactions.map((t) => t.amount)).toEqual(["550000.00"]);

    act(() => result.current.resetFilters());
    expect(result.current.isFiltered).toBe(false);
    expect(result.current.filteredTransactions).toHaveLength(4);
  });

  it("태그 필터는 그 태그가 붙은 거래만 — 태그가 없는 옛 캐시 응답은 걸리지 않는다", () => {
    const tagged = [
      tx(FOOD, { amount: "1000.00", tags: [{ id: 1, name: "여행" }, { id: 2, name: "가족" }] }),
      tx(RENT, { amount: "2000.00", tags: [{ id: 2, name: "가족" }] }),
      tx(FOOD, { amount: "3000.00", tags: [] }),
      tx(FOOD, { amount: "4000.00" }), // 옛 응답(tags 없음)
    ];
    const { result } = renderHook(() => useLedgerFilters(tagged));

    act(() => result.current.onChangeTagFilter(2));
    expect(result.current.filteredTransactions.map((t) => t.amount).sort()).toEqual(["1000.00", "2000.00"]);
    expect(result.current.activeCount).toBe(1);
    act(() => result.current.onChangeTagFilter(1));
    expect(result.current.filteredTransactions.map((t) => t.amount)).toEqual(["1000.00"]);
  });
});

describe("ledgerServerFilters", () => {
  const base = {
    topFilter: "all",
    categoryFilter: "all",
    expenseTypeFilter: "all",
    userFilter: "all",
    amountMin: "",
    amountMax: "",
    paymentFilter: "all",
    sourceFilter: "all",
    tagFilter: "all",
  } as const;

  it("전체면 아무것도 보내지 않는다", () => {
    expect(Object.values(ledgerServerFilters(base)).every((v) => v === undefined)).toBe(true);
  });

  it("화면 필터의 모든 축을 보낸다 — 서버가 500건으로 자르기 전에 거르게", () => {
    expect(
      ledgerServerFilters({
        ...base,
        topFilter: "expense",
        categoryFilter: 4,
        expenseTypeFilter: "fixed",
        userFilter: "shared",
        amountMin: "1000",
        paymentFilter: "card:7",
        sourceFilter: "recurring",
        tagFilter: 9,
      }),
    ).toMatchObject({
      type: "expense",
      savings: false,
      category_type: "fixed",
      category_id: 4,
      owner: "shared",
      min_amount: "1000",
      card_id: 7,
      source: "recurring",
      tag_id: 9,
    });
    expect(ledgerServerFilters({ ...base, topFilter: "savings", paymentFilter: "account:3" })).toMatchObject({
      type: undefined,
      savings: true,
      category_type: undefined,
      account_id: 3,
    });
    expect(ledgerServerFilters({ ...base, topFilter: "income" })).toMatchObject({ type: "income", savings: undefined });
  });
});
