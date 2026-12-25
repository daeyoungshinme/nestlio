/** 연말정산 — 카드 공제·연금·주택·의료비 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */

/** 연말정산 점검용 사람별 총급여("0" = 미입력)·자녀 수. */
export interface CardDeductionProfileOut {
  user_id: string;
  display_name: string;
  salary: string;
  children: number;
}

export interface CardDeductionProfileItemIn {
  user_id: string;
  salary: string;
  children: number;
}

export interface CardDeductionProfilesIn {
  items: CardDeductionProfileItemIn[];
}

export interface CardDeductionExcludedOut {
  category_name: string;
  amount: string;
}

/** 명의자별 사용 누계 — cash(현금·이체 등)와 excluded(공제 제외로 추정한 카드 결제)는 예상액에 안 들어간다. */
export interface CardDeductionUsageOut {
  credit: string;
  debit: string;
  cash: string;
  excluded_total: string;
  excluded: CardDeductionExcludedOut[];
}

export interface CardDeductionEstimateOut {
  threshold: string;
  remaining_to_threshold: string;
  limit: string;
  deduction: string;
  next_method: "credit" | "debit" | "any";
  credit_room: string;
}

export interface CardDeductionPersonOut extends CardDeductionProfileOut {
  usage: CardDeductionUsageOut;
  estimate: CardDeductionEstimateOut | null;
}

export interface CardDeductionOut {
  year: number;
  rule_registered: boolean;
  as_of: string;
  people: CardDeductionPersonOut[];
  unassigned: CardDeductionUsageOut;
}

/** refund·extra_refund는 지방소득세를 포함해 줄어드는 세금(추정) — 총급여를 모르면 null. */
export interface PensionCreditEstimateOut {
  credited: string;
  room: string;
  pension_room: string;
  refund: string | null;
  extra_refund: string | null;
}

export interface PensionCreditPersonOut {
  user_id: string;
  display_name: string;
  pension_paid: string;
  irp_paid: string;
  estimate: PensionCreditEstimateOut | null;
}

export interface PensionCreditOut {
  year: number;
  rule_registered: boolean;
  can_still_pay: boolean;
  has_products: boolean;
  people: PensionCreditPersonOut[];
  unassigned: string;
}

/** deduction은 돌려받는 세금이 아니라 소득에서 빼 주는 금액. subscription_eligible은 총급여를 모르면 null. */
export interface HousingDeductionEstimateOut {
  subscription_eligible: boolean | null;
  deduction: string;
  limit: string;
  subscription_room: string;
  extra_deduction: string;
}

export interface HousingDeductionPersonOut {
  user_id: string;
  display_name: string;
  subscription_paid: string;
  jeonse_repaid: string;
  estimate: HousingDeductionEstimateOut | null;
}

export interface HousingDeductionOut {
  year: number;
  rule_registered: boolean;
  can_still_pay: boolean;
  has_subscription: boolean;
  has_jeonse: boolean;
  people: HousingDeductionPersonOut[];
  unassigned: string;
}

/** refund는 지방소득세를 포함해 줄어드는 세금(추정). */
export interface MedicalCreditEstimateOut {
  threshold: string;
  remaining_to_threshold: string;
  refund: string;
}

/** 이 사람이 낸 의료비 — own_paid는 본인 것, family_paid는 배우자·공통 것. 총급여를 모르면 estimate가 null. */
export interface MedicalCreditPersonOut {
  user_id: string;
  display_name: string;
  own_paid: string;
  family_paid: string;
  estimate: MedicalCreditEstimateOut | null;
}

export interface MedicalCreditCategoryOut {
  category_name: string;
  amount: string;
}

export interface MedicalCreditOut {
  year: number;
  rule_registered: boolean;
  can_still_pay: boolean;
  people: MedicalCreditPersonOut[];
  unassigned: string;
  categories: MedicalCreditCategoryOut[];
}

/** 연말정산 간소화 대조 항목 — 신용카드 / 체크카드·현금영수증 / 의료비 / 연금저축·IRP. */
export type TaxSimplifiedField = "credit" | "debit_cash" | "medical" | "pension";
/** 간소화 − 앱이 1만 원 넘게 크면 `app_short`(앱에 덜 적힘), 작으면 `app_over`. */
export type TaxSimplifiedDirection = "match" | "app_short" | "app_over";

/** 한 사람·한 해의 홈택스 간소화 금액 — `PUT /settings/tax-simplified`. null은 아직 안 적은 항목. */
export interface TaxSimplifiedIn {
  year: number;
  user_id: string;
  credit?: string | null;
  debit_cash?: string | null;
  medical?: string | null;
  pension?: string | null;
}

/** `debit_cash`의 앱 값은 현금·이체를 모두 더한 최대치(현금영수증 여부를 몰라서). */
export interface TaxSimplifiedItemOut {
  key: TaxSimplifiedField;
  simplified: string | null;
  app: string;
  /** 간소화 − 앱(간소화를 안 적었으면 null) */
  diff: string | null;
  direction: TaxSimplifiedDirection | null;
}

/** 명의 카드별 그해 공제 대상 사용액(카드 공제 점검과 같은 제외 기준). */
export interface TaxSimplifiedCardOut {
  card_id: number;
  name: string;
  spent: string;
}

export interface TaxSimplifiedPersonOut {
  user_id: string;
  display_name: string;
  entered: boolean;
  items: TaxSimplifiedItemOut[];
  cards: TaxSimplifiedCardOut[];
}

/** 연말정산 간소화 대조 — `GET /dashboard/tax-simplified`. */
export interface TaxSimplifiedOut {
  year: number;
  as_of: string;
  people: TaxSimplifiedPersonOut[];
  /** 명의자 없는 카드로 쓴 돈(어느 쪽 대조에도 안 들어감) */
  unassigned_card_spent: string;
}
