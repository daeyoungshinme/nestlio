/** 알림함 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */

export interface NotificationReactionOut {
  user_id: string;
  display_name: string;
  emoji: string;
  message: string | null;
  created_at: string;
}

/** 알림 종류 — 백엔드 schemas/notification.py NotifType과 같은 값(apiDrift.check.ts가 가드). "other"는 모르는 옛 값의 폴백. */
export type NotifType =
  | "email_weekly"
  | "email_monthly"
  | "threshold_alert"
  | "goal_milestone"
  | "challenge_success"
  | "event_reminder"
  | "event_change"
  | "goal_cheer"
  | "savings_pace_reminder"
  | "partner_saving"
  | "allowance_alert"
  | "settlement_reminder"
  | "insurance_renewal"
  | "recurring_reminder"
  | "savings_maturity"
  | "loan_maturity"
  | "low_balance"
  | "deduction_deadline"
  | "loan_paid_off"
  | "partner_daily_spending"
  | "todo"
  | "transaction_question"
  | "transaction_answer"
  | "big_expense"
  | "google_reauth"
  | "app_error"
  | "year_review"
  | "gift_event_upcoming"
  | "cap_challenge_warning"
  | "wish_item"
  | "wish_item_vote"
  | "other";

export interface NotificationOut {
  id: number;
  notif_type: NotifType;
  related_type: string | null;
  related_id: number | null;
  year_month: string | null;
  sent_at: string;
  detail: string | null;
  is_read: boolean;
  reactions: NotificationReactionOut[];
  /** 경조사 전날 알림만 — 그 일정의 지금 사람 이름(지운 일정이면 null) */
  gift_person_name?: string | null;
}

export interface NotificationListOut {
  items: NotificationOut[];
  unread_count: number;
}
