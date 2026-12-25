/** 계좌·잔액 맞추기·결제카드·통장 구성·growlio 계좌 가져오기 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */
import type { LoanOut } from "@/types/loans";
import type { SavingsProductOut } from "@/types/savings";

export type AccountType = "bank" | "cash";

/** 부부 통장 구성에서의 용도 — 백엔드 `app/constants/account_roles.py`. 라벨은 `constants/accounts.ts`. */
export type AccountRole = "salary" | "fixed" | "living" | "allowance" | "other";

export interface AccountOut {
  id: number;
  name: string;
  account_type: AccountType;
  initial_balance: string;
  is_active: boolean;
  sort_order: number;
  growlio_account_id: string | null;
  last_synced_at: string | null;
  owner_user_id: string | null;
  role: AccountRole | null;
}

export interface AccountWithBalanceOut {
  account: AccountOut;
  /** 미래 날짜로 미리 적은 내역까지 든 잔액 */
  balance: string;
  /** 오늘까지의 내역만 본 잔액. 영속 캐시에 남은 옛 응답엔 없다 — `utils/balanceCheck.todayBalance`로 읽는다. */
  today_balance?: string;
}

/** "잔액 맞추기" 한 줄 — `balance`는 오늘까지의 거래로 계산한 잔액(미래 날짜로 적은 거래 제외). */
export interface BalanceCheckOut {
  account_id: number;
  account_name: string;
  balance: string;
  checked_at: string | null;
}

export interface BalanceCheckItemIn {
  account_id: number;
  actual_balance: string;
}

export interface BalanceCheckIn {
  items: BalanceCheckItemIn[];
}

export interface AccountCreateIn {
  name: string;
  account_type: AccountType;
  initial_balance: string;
  owner_user_id?: string | null;
  role?: AccountRole | null;
}

export interface AccountUpdateIn {
  name: string;
  account_type: AccountType;
  /** 오늘 잔액. 생략하면 그대로 — 폼을 연 사이 적힌 거래를 옛 잔액으로 지우지 않게 고쳤을 때만 보낸다. */
  current_balance?: string | null;
  owner_user_id?: string | null;
  /** 생략하면 기존 용도 유지 */
  role?: AccountRole | null;
}

export type CardType = "credit" | "debit";

/** 결제카드 — 가계부에서 고르면 거래의 계좌·결제수단을 결제계좌·종류로 채운다(백엔드가 덮어씀). */
export interface CardOut {
  id: number;
  name: string;
  card_type: CardType;
  payment_account_id: number | null;
  payment_account: AccountOut | null;
  owner_user_id: string | null;
  /** 혜택을 받으려면 한 달에 쓸 금액(실적), 없으면 null */
  monthly_target: string | null;
  is_active: boolean;
  sort_order: number;
}

export interface CardWithUsageOut {
  card: CardOut;
  /** 결제계좌 없이 기록된 이 카드의 거래 수 */
  unlinked_transaction_count: number;
  /** 이 카드로 쓴 돈(환불 차감) — 이번 달은 오늘까지 */
  spent_this_month: string;
  spent_last_month: string;
}

export interface CardCreateIn {
  name: string;
  card_type: CardType;
  payment_account_id?: number | null;
  owner_user_id?: string | null;
  /** 수정에서 생략하면 그대로, null이면 지운다 */
  monthly_target?: string | null;
}

export interface CardUpdateIn extends CardCreateIn {
  /** 결제계좌 없이 기록된 지난 거래에도 결제계좌를 채운다 */
  apply_to_unlinked?: boolean;
}

/** growlio 계좌 가져오기 요청 — 계좌·저축/투자·부동산 가져오기가 백엔드의 같은 GrowlioImportIn을 쓴다. */
export interface GrowlioImportIn {
  growlio_account_ids: string[];
}

/** 통장 구성 추천의 칸 하나(각자 월급·용돈 통장, 공동 고정비·생활비 통장). */
export type AccountStructureSlotStatus = "ok" | "missing" | "optional" | "duplicate";

export interface AccountRefOut {
  id: number;
  name: string;
}

export interface AccountStructureSlotOut {
  role: AccountRole;
  label: string;
  owner_user_id: string | null;
  owner_name: string | null;
  accounts: AccountRefOut[];
  status: AccountStructureSlotStatus;
  hint: string | null;
}

/** 공동 수입으로 먼저 채우고 남아 두 사람이 나눠 낼 몫. */
export interface AccountStructureSharedOut {
  fixed: string;
  living: string;
  savings: string;
  shared_income: string;
}

/** 한 사람이 그 달 각 통장으로 보낼 금액 — remaining이 음수면 부족. */
export interface AccountStructureMemberOut {
  user_id: string;
  display_name: string;
  income: string;
  ratio_pct: number;
  fixed: string;
  living: string;
  savings: string;
  allowance: string;
  shared_total: string;
  remaining: string;
}

export interface EmergencyFundGapOut {
  balance: string;
  target: string;
  target_months: number;
  shortfall: string;
}

/** 수입 비율의 근거 — 그 달 수입 계획 / 직전 3개월 실제 수입 평균 / 똑같이. */
export type IncomeBasis = "plan" | "recent_average" | "equal";

export interface AccountStructureOut {
  year_month: string;
  basis: IncomeBasis;
  shared: AccountStructureSharedOut;
  members: AccountStructureMemberOut[];
  slots: AccountStructureSlotOut[];
  emergency_fund: EmergencyFundGapOut | null;
  notes: string[];
}

export interface GrowlioAccountOut {
  id: string;
  name: string;
  asset_type: string;
  current_value_krw: number;
  as_of: string | null;
}

export interface GrowlioSyncFailureOut {
  id: number;
  name: string;
  reason: string;
}

export interface GrowlioSyncAllOut {
  synced_count: number;
  failed: GrowlioSyncFailureOut[];
}

export interface GrowlioRealEstateOut {
  id: string;
  name: string;
  address: string | null;
  property_type: string | null;
  market_value_krw: number;
  mortgage_balance_krw: number;
  net_equity_krw: number;
  purchase_price_krw: number | null;
  purchase_date: string | null;
  as_of: string | null;
}

export interface RealEstateImportResultOut {
  savings_product: SavingsProductOut;
  loan: LoanOut | null;
}
