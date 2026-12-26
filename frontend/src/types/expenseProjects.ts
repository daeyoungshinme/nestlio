/** 지출 묶음 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */
import type { ForeignCurrency, TransactionOut } from "@/types/transactions";

export interface ExpenseProjectItemIn {
  id?: number | null;
  name: string;
  budget_amount?: string;
}

export interface ExpenseProjectIn {
  name: string;
  items: ExpenseProjectItemIn[];
}

export interface ExpenseProjectAssignIn {
  transaction_ids: number[];
  /** null이면 묶음에서 푼다 */
  item_id: number | null;
}

export interface ExpenseProjectAssignOut {
  updated: number;
}

export interface ExpenseProjectItemOut {
  id: number;
  name: string;
  budget_amount: string;
  spent: string;
  transaction_count: number;
  /** 환불만 묶여 건수가 0이어도 true — 이 항목·묶음 삭제는 서버가 409로 막는다 */
  has_transactions: boolean;
}

export interface ExpenseProjectOut {
  id: number;
  name: string;
  is_active: boolean;
  total_budget: string;
  total_spent: string;
  transaction_count: number;
  has_transactions: boolean;
  items: ExpenseProjectItemOut[];
}

export interface ExpenseProjectOwnerOut {
  /** 실제로 쓴 사람, null = 공통 */
  owner_user_id: string | null;
  display_name: string;
  amount: string;
}

/** 외화로 낸 지출의 통화별 합(여행 묶음의 "¥42,000 · $120"). */
export interface ExpenseProjectForeignTotalOut {
  currency: ForeignCurrency;
  amount: string;
}

export interface ExpenseProjectDetailOut extends ExpenseProjectOut {
  owners: ExpenseProjectOwnerOut[];
  /** 외화로 낸 지출이 없으면 빈 목록. 옛 캐시·구버전 응답에는 없다 */
  foreign_totals?: ExpenseProjectForeignTotalOut[];
  transactions: TransactionOut[];
}
