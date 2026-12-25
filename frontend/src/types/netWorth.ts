/** 순자산·growlio 반영 실패 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */

export interface NetWorthBreakdownOut {
  accounts_total: string;
  savings_total: string;
  loans_total: string;
  net_worth: string;
}

export interface NetWorthSnapshotOut {
  year_month: string;
  accounts_total: string;
  savings_total: string;
  loans_total: string;
  net_worth: string;
}

export interface NetWorthOut {
  current: NetWorthBreakdownOut;
  history: NetWorthSnapshotOut[];
}

export interface NetWorthGrowlioUnlinkedOut {
  bank_total: string;
  investment_total: string;
  real_estate_total: string;
  real_estate_loan_total: string;
  net_total: string;
  item_count: number;
}

/** growlio 반영을 자동으로 포기한 저축·투자 입출금(GET /net-worth/growlio-pushes/failed) — 자산 화면 경고. */
export interface GrowlioPushFailedOut {
  id: number;
  product_name: string | null;
  transaction_type: "DEPOSIT" | "WITHDRAWAL";
  amount: string;
  transaction_date: string;
  last_error: string | null;
}

export interface GrowlioPushRetryOut {
  sent: boolean;
}
