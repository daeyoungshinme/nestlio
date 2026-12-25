/** 반복 내역 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */
import type { CategoryOut } from "@/types/categories";
import type { TagOut } from "@/types/tags";
import type { PaymentMethod, TransactionType } from "@/types/transactions";

export type RecurringFrequency = "weekly" | "monthly" | "yearly";

export interface RecurringOut {
  id: number;
  name: string;
  category_id: number;
  amount: string;
  /** 금액이 매번 다르면 amount는 예상 금액이다. 구버전 응답에는 없을 수 있다 */
  amount_varies?: boolean;
  type: TransactionType;
  frequency: RecurringFrequency;
  day_of_month: number | null;
  days_of_month: number[] | null;
  start_date: string;
  end_date: string | null;
  reminder_days_before: number;
  next_due_date: string;
  /** 회차가 주말·공휴일일 때 옮겨 적는 규칙. 구버전 응답에는 없을 수 있다 */
  holiday_rule?: HolidayRule;
  /** 다음 회차가 실제로 적히는 날(옮기지 않으면 next_due_date). 구버전 응답에는 없을 수 있다 */
  next_post_date?: string;
  /** 되살릴 수 있는 건너뛴 회차. 구버전 응답에는 없을 수 있다 */
  skipped_due_date?: string | null;
  is_active: boolean;
  savings_product_id: number | null;
  loan_id?: number | null;
  /** 자동 생성 거래에 넘기는 결제 칸 — 카드가 있으면 계좌·결제수단은 카드의 결제계좌·종류로 저장된다. */
  account_id: number | null;
  card_id: number | null;
  /** 쓴 사람(null = 공통) */
  owner_user_id: string | null;
  payment_method: PaymentMethod | null;
  /** 자동 생성 거래에 붙일 태그(이름순) */
  tags: TagOut[];
  category: CategoryOut;
}

/** 회차가 주말·공휴일이면 — 그대로 / 다음 평일(자동이체) / 전 평일(월급) */
export type HolidayRule = "none" | "next" | "prev";

export interface RecurringListOut {
  items: RecurringOut[];
  upcoming: RecurringOut[];
}

/** 금액이 매번 다른 반복거래의 예상 금액을 최근 실제 금액 평균으로 바꾸자는 제안. */
export interface RecurringAmountSuggestionOut {
  recurring_id: number;
  name: string;
  /** 지금 예상 금액 */
  amount: string;
  /** 최근 확인된 실제 금액 평균(원 단위) */
  suggested_amount: string;
  /** 평균에 쓴 건수 */
  sample_count: number;
}

/** 매달 손으로 적고 있어 반복 내역으로 등록할 만한 것 — 등록 폼을 이 값으로 채운다. */
export interface RecurringCandidateOut {
  name: string;
  type: TransactionType;
  category_id: number;
  category_name: string;
  /** `amount_varies`면 최근 세 번 평균 */
  amount: string;
  amount_varies: boolean;
  day_of_month: number;
  month_count: number;
  /** 등록하면 처음 기록될 날 */
  start_date: string;
  card_id: number | null;
  account_id: number | null;
  payment_method: PaymentMethod | null;
  owner_user_id: string | null;
  savings_product_id: number | null;
  loan_id: number | null;
  tags: TagOut[];
}

export interface RecurringCreateIn {
  name: string;
  category_id: number;
  amount: string;
  amount_varies?: boolean;
  type: TransactionType;
  frequency: RecurringFrequency;
  days_of_month?: number[] | null;
  start_date: string;
  end_date?: string | null;
  reminder_days_before?: number;
  savings_product_id?: number | null;
  loan_id?: number | null;
  account_id?: number | null;
  card_id?: number | null;
  owner_user_id?: string | null;
  payment_method?: PaymentMethod | null;
  tags?: string[] | null;
  /** 시작일이 지났을 때 지난 회차도 적을지(기본 false — 오늘 이후 첫 회차부터) */
  backfill?: boolean;
  holiday_rule?: HolidayRule;
}

/** 회차 건너뛰기·되살리기 — 화면이 본 회차(서버의 다음 기한·건너뛴 회차와 다르면 409) */
export interface RecurringSkipIn {
  due_date: string;
}

/** 다음 회차 미리 적기 — 실제 낸 날짜(오늘까지)·금액 */
export interface RecurringRecordIn extends RecurringSkipIn {
  amount: string;
  transaction_date: string;
}

export interface RecurringUpdateIn {
  name?: string;
  category_id?: number;
  amount?: string;
  amount_varies?: boolean;
  type?: TransactionType;
  frequency?: RecurringFrequency;
  days_of_month?: number[] | null;
  start_date?: string;
  end_date?: string | null;
  reminder_days_before?: number;
  savings_product_id?: number | null;
  loan_id?: number | null;
  account_id?: number | null;
  card_id?: number | null;
  owner_user_id?: string | null;
  payment_method?: PaymentMethod | null;
  /** 생략하거나 null이면 기존 태그 유지, []이면 모두 뗀다 */
  tags?: string[] | null;
  holiday_rule?: HolidayRule;
}
