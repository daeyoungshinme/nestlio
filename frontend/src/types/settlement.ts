/** 부부 정산 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */

/** 이 태그로 합친다 — 원래 태그는 지워진다. */
/** 고른 거래들에 태그 하나를 붙이거나 뗀다(최대 500건) — 하나라도 못 바꾸면 아무것도 안 바뀐다. */
/** 부부 정산 — from이 to에게 amount를 보내면 그 달 정산이 끝난다. */
export interface SettlementTransferOut {
  from_user_id: string;
  to_user_id: string;
  amount: string;
}

/** "정산했어요"를 누를 때의 금액 — 그 뒤 거래가 바뀌면 `SettlementOut.remaining`에 차액. */
export interface SettlementSettledOut extends SettlementTransferOut {
  settled_at: string;
  settled_by_user_id: string | null;
}

/** 정산 근거 거래 — 누가 냈고(payer) 누가 얼마를 갚을지(owed_by). 공통이면 절반, 개인 지출이면 전액(환불이면 음수). */
export interface SettlementItemOut {
  transaction_id: number;
  transaction_date: string;
  description: string | null;
  category_name: string;
  amount: string;
  /** 쓴 사람(null = 공통) */
  owner_user_id: string | null;
  payer_user_id: string;
  owed_by_user_id: string;
  owed_amount: string;
}

/** 명의자 없는 계좌·카드 하나 — 그걸로 낸 지출은 공동 돈으로 보고 정산하지 않는다. */
export interface SettlementJointSourceOut {
  kind: "account" | "card";
  id: number;
  name: string;
  count: number;
  amount: string;
}

/** 공통 지출 중 그 사람이 부담하는 % (두 사람 합 100) */
export interface SettlementShareOut {
  user_id: string;
  pct: number;
}

export interface SettlementOut {
  year_month: string;
  /** 가구가 두 사람일 때만 — 아니면 나머지는 비어 있다 */
  available: boolean;
  transfer: SettlementTransferOut | null;
  items: SettlementItemOut[];
  /** 카드·계좌를 안 적어 누가 냈는지 모르는 공통 지출(정산에서 빠진다) */
  unknown_count: number;
  unknown_amount: string;
  /** 명의자 없는 계좌·카드로 낸 지출(정산에서 빠진다) — 금액 큰 순 */
  joint_sources: SettlementJointSourceOut[];
  /** 그 달 공통 지출 부담 비율(기본 반반) */
  shares: SettlementShareOut[];
  /** 그 비율을 정한 달(YYYY-MM) — null이면 정한 적 없음(반반) */
  share_since: string | null;
  settled: SettlementSettledOut | null;
  /** 정산한 뒤 그 달 거래가 바뀌어 더 보낼 돈 */
  remaining: SettlementTransferOut | null;
}

/** 공통 지출 부담 비율을 그 달부터 바꾼다 — user_id의 부담 %, 상대는 100 - pct */
export interface SettlementShareIn {
  year_month: string;
  user_id: string;
  pct: number;
}

/** 화면이 본 금액으로 "정산했어요" — 지금 계산과 다르면 409 */
export interface SettlementSettleIn {
  year_month: string;
  from_user_id: string;
  to_user_id: string;
  amount: string;
}
