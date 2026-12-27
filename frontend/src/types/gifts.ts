/** 경조사 장부(`app/schemas/gift.py`). */

export type GiftDirection = "given" | "received";
export type GiftEventKind = "wedding" | "funeral" | "first_birthday" | "other";

interface GiftBaseIn {
  direction: GiftDirection;
  person_name: string;
  relation?: string | null;
  event_kind: GiftEventKind;
  event_date: string;
  amount: string;
  /** 누구 쪽 손님 — null은 공통 */
  side_user_id?: string | null;
  memo?: string | null;
}

/** 낸 돈만: 이미 적은 지출과 잇거나(`transaction_id`) 지출을 새로 적어 잇는다(`record_transaction` — 카테고리를 비우면 경조사비). */
export interface GiftCreateIn extends GiftBaseIn {
  transaction_id?: number | null;
  record_transaction?: boolean;
  category_id?: number | null;
}

/** `transaction_id`를 생략하면 연결 유지, null이면 연결 해제. */
export interface GiftUpdateIn extends GiftBaseIn {
  transaction_id?: number | null;
}

/** 받은 명단 한 줄 — 행사·날짜·누구 쪽 손님은 `GiftBulkIn`이 모든 줄에 같게. */
export interface GiftBulkRowIn {
  person_name: string;
  amount: string;
  relation?: string | null;
  memo?: string | null;
}

/** 결혼식 뒤 축의금 명단처럼 받은 돈 여러 건 — 하나라도 틀리면 아무것도 저장하지 않는다(422에 "N번째 줄"). */
export interface GiftBulkIn {
  event_kind: GiftEventKind;
  event_date: string;
  side_user_id?: string | null;
  rows: GiftBulkRowIn[];
}

export interface GiftBulkOut {
  created: number;
  total_amount: string;
}

export interface GiftOut {
  id: number;
  direction: GiftDirection;
  person_name: string;
  relation: string | null;
  event_kind: GiftEventKind;
  event_date: string;
  amount: string;
  side_user_id: string | null;
  memo: string | null;
  transaction_id: number | null;
  created_by_id: string;
  created_at: string;
  updated_at: string;
}

/** 사람별 합 — `balance`는 받은 합 − 낸 합(양수면 받은 만큼 아직 덜 돌려드림). */
export interface GiftPersonOut {
  name: string;
  relation: string | null;
  given_total: string;
  received_total: string;
  given_count: number;
  received_count: number;
  balance: string;
  last_event_date: string;
}

/** 지난 2주 안의 경조사 일정 중 장부에 낸 돈이 아직 없는 것 — 합계는 그 사람의 지금까지 기록 전부. */
export interface GiftPendingEventOut {
  event_id: number;
  title: string;
  date: string;
  person_name: string;
  event_kind: GiftEventKind;
  given_total: string;
  received_total: string;
  /** 그 사람에게 마지막으로 받은 금액(없으면 null) */
  last_received_amount?: string | null;
}

export interface GiftHistoryOut {
  name: string;
  given_total: string;
  received_total: string;
  records: GiftOut[];
}
