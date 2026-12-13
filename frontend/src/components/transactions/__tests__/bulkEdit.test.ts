import { describe, expect, it } from "vitest";
import { bulkEditCandidates, bulkEditChanges, EMPTY_BULK_EDIT } from "@/components/transactions/bulkEdit";
import type { CategoryOut, TransactionOut } from "@/types";

const FOOD = { id: 1, name: "식비", kind: "expense", is_savings: false } as CategoryOut;
const RENT = { id: 2, name: "주거비", kind: "expense", is_savings: false } as CategoryOut;
const SAVING = { id: 3, name: "저축", kind: "expense", is_savings: true } as CategoryOut;
const SALARY = { id: 4, name: "급여", kind: "income", is_savings: false } as CategoryOut;

function tx(id: number, extra: Partial<TransactionOut> = {}): TransactionOut {
  return {
    id,
    type: "expense",
    amount: "10000",
    category: FOOD,
    owner_user_id: "u-1",
    card_id: null,
    account_id: null,
    savings_product_id: null,
    refund_of_id: null,
    refunded_amount: "0",
    ...extra,
  } as TransactionOut;
}

const ids = (list: TransactionOut[]) => list.map((t) => t.id);

describe("bulkEditChanges", () => {
  it("그대로 두는 칸은 보내지 않고 공통은 null로 보낸다", () => {
    expect(bulkEditChanges(EMPTY_BULK_EDIT)).toEqual({});
    expect(bulkEditChanges({ category: "2", owner: "shared", payment: "card:7" })).toEqual({
      category_id: 2,
      owner_user_id: null,
      card_id: 7,
    });
    expect(bulkEditChanges({ category: "", owner: "u-2", payment: "account:5" })).toEqual({
      owner_user_id: "u-2",
      account_id: 5,
    });
  });
});

describe("bulkEditCandidates", () => {
  it("아무것도 안 골랐으면 연결된 환불만 뺀다", () => {
    const list = [tx(1), tx(2, { amount: "-3000", refund_of_id: 1 }), tx(3, { amount: "-3000" })];
    expect(ids(bulkEditCandidates(list, {}, undefined))).toEqual([1, 3]);
  });

  it("이미 그 값인 거래와 구분이 다른 거래를 뺀다", () => {
    const list = [tx(1), tx(2, { category: RENT }), tx(3, { type: "income", category: SALARY })];
    expect(ids(bulkEditCandidates(list, { category_id: 2 }, RENT))).toEqual([1]);
  });

  it("저축상품 거래는 일반 카테고리로, 묶음·상환·환불된 지출은 저축으로 바꿀 수 없다", () => {
    const list = [
      tx(1),
      tx(2, { savings_product_id: 9, category: SAVING }),
      tx(3, { loan_id: 4 }),
      tx(4, { refunded_amount: "3000" }),
      tx(5, { expense_project_item: { id: 1 } as TransactionOut["expense_project_item"] }),
    ];
    expect(ids(bulkEditCandidates(list, { category_id: 2 }, RENT))).toEqual([1, 3, 4, 5]);
    expect(ids(bulkEditCandidates(list, { category_id: 3 }, SAVING))).toEqual([1]);
  });

  it("카드는 지출에만, 계좌는 카드로 냈거나 다른 계좌인 거래만", () => {
    const list = [
      tx(1, { card_id: 7, account_id: 5 }),
      tx(2, { account_id: 5 }),
      tx(3, { type: "income", category: SALARY }),
    ];
    expect(ids(bulkEditCandidates(list, { card_id: 7 }, undefined))).toEqual([2]);
    expect(ids(bulkEditCandidates(list, { account_id: 5 }, undefined))).toEqual([1, 3]);
  });
});
