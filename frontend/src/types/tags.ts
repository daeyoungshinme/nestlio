/** 거래 태그 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */

/** 거래 태그. 따로 만들지 않고 거래를 저장할 때 이름으로 만든다. */
export interface TagOut {
  id: number;
  name: string;
}

/** 설정 › 태그 목록 — 붙은 거래 수(환불 제외). */
export interface TagListItemOut extends TagOut {
  transaction_count: number;
  /** 붙은 반복거래 수(끈 것 포함) — 삭제·합치기가 함께 떼고 옮긴다 */
  recurring_count: number;
}

export interface TagRenameIn {
  name: string;
}

export interface TagAssignIn {
  transaction_ids: number[];
  name: string;
  action: "add" | "remove";
}

export interface TagAssignOut {
  /** 실제로 바뀐 거래 수(이미 붙어 있거나 없던 거래는 세지 않는다) */
  updated: number;
  tag: TagOut;
}

export interface TagMergeIn {
  target_id: number;
}

/** 기간 안 태그별 합(`GET /tags/summary`). 한 거래에 태그가 여럿이면 각 태그에 모두 더한다. */
export interface TagSummaryOut extends TagOut {
  /** 지출 순액(환불 차감, 저축·투자 제외 — 음수일 수 있다) */
  expense: string;
  savings: string;
  income: string;
  /** 붙은 거래 수(환불 제외) */
  transaction_count: number;
}
