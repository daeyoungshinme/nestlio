import { CARD_PREFIX } from "@/components/transactions/transactionPayment";
import { SHARED_OWNER_FILTER } from "@/types/ledgerFilters";
import { hasRefunds, isLinkedRefund, isRefund } from "@/utils/refund";
import type { BulkEditIn, CategoryOut, TransactionOut } from "@/types";

/** "한꺼번에 고치기"의 선택값과 후보 규칙(순수 함수). 빈 문자열은 "그대로 두기". 서버
 * `transaction_bulk_edit_service`와 같은 기준으로 바꿀 수 없는 거래를 미리 뺀다 — 하나라도 안 되면 서버가 전부 거부한다. */

export const ACCOUNT_PREFIX = "account:";

export interface BulkEditValues {
  category: string;
  /** 사용자 id 또는 "shared"(공통) */
  owner: string;
  /** `card:id` 또는 `account:id` */
  payment: string;
}

export const EMPTY_BULK_EDIT: BulkEditValues = { category: "", owner: "", payment: "" };

export type BulkEditChanges = Omit<BulkEditIn, "transaction_ids">;

/** 고른 값 → 보낼 칸. "그대로 두기"인 칸은 넣지 않는다(쓴 사람은 null이 공통이라 생략과 구분한다). */
export function bulkEditChanges({ category, owner, payment }: BulkEditValues): BulkEditChanges {
  const changes: BulkEditChanges = {};
  if (category) changes.category_id = Number(category);
  if (owner) changes.owner_user_id = owner === SHARED_OWNER_FILTER ? null : owner;
  if (payment.startsWith(CARD_PREFIX)) changes.card_id = Number(payment.slice(CARD_PREFIX.length));
  if (payment.startsWith(ACCOUNT_PREFIX)) changes.account_id = Number(payment.slice(ACCOUNT_PREFIX.length));
  return changes;
}

function categoryAllowed(tx: TransactionOut, category: CategoryOut): boolean {
  if (tx.type !== category.kind) return false;
  // 저축상품은 저축 카테고리에만, 지출 묶음·대출 상환·환불은 저축이 아닌 지출에만 둘 수 있다
  if (!category.is_savings) return tx.savings_product_id === null;
  return !tx.expense_project_item && !tx.loan_id && !hasRefunds(tx) && !isRefund(tx);
}

function wouldChange(tx: TransactionOut, changes: BulkEditChanges): boolean {
  return (
    (changes.category_id !== undefined && tx.category.id !== changes.category_id) ||
    (changes.owner_user_id !== undefined && tx.owner_user_id !== changes.owner_user_id) ||
    (changes.card_id !== undefined && tx.card_id !== changes.card_id) ||
    (changes.account_id !== undefined && (tx.card_id !== null || tx.account_id !== changes.account_id))
  );
}

/** 지금 고른 값으로 바꿀 수 있고 실제로 바뀌는 거래. 아무것도 안 골랐으면 바꿀 수 있는 거래 전부. 원 거래가 남은 환불은 원
 * 거래를 따라가므로(따로 바꾸면 409) 언제나 뺀다. */
export function bulkEditCandidates(
  transactions: readonly TransactionOut[],
  changes: BulkEditChanges,
  category: CategoryOut | undefined,
): TransactionOut[] {
  const nothingPicked = Object.keys(changes).length === 0;
  return transactions.filter(
    (tx) =>
      !isLinkedRefund(tx) &&
      (nothingPicked || wouldChange(tx, changes)) &&
      (!category || categoryAllowed(tx, category)) &&
      (changes.card_id === undefined || tx.type === "expense"),
  );
}
