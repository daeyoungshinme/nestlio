/** 사용자·배우자 초대 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */

export interface UserOut {
  id: string;
  email: string;
  display_name: string;
}

export interface InviteOut {
  id: string;
  email: string;
  invited_by_id: string;
  created_at: string;
  expires_at: string;
  accepted_at: string | null;
  accept_url: string;
  email_sent: boolean | null;
}

export interface InviteAcceptIn {
  display_name: string;
}
