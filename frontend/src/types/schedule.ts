/** 일정·할일 — app/schemas를 손으로 옮긴 타입(목록은 `index.ts`가 다시 내보낸다). */
import type { GiftEventKind } from "@/types/gifts";
import type { RecurringOut } from "@/types/recurring";
import type { UserOut } from "@/types/users";

export type EventFrequency = "once" | "weekly" | "monthly" | "yearly";

export interface EventOut {
  id: number;
  title: string;
  description: string | null;
  location: string | null;
  all_day: boolean;
  start_at: string;
  end_at: string | null;
  frequency: EventFrequency;
  recurrence_end_date: string | null;
  reminder_minutes_before: number | null;
  creator: UserOut;
  /** 담당자 - null이면 공동(두 사람 모두 담당) */
  assignee: UserOut | null;
  completed_at: string | null;
  occurrence_start: string;
  /** 그 회차가 끝나는 시각(끝을 안 정했으면 null, 옛 응답이면 없음). 종일 일정은 끝나는 날 00:00 */
  occurrence_end?: string | null;
  /** 경조사 일정이면 누구의 어떤 행사인지(둘 다 있거나 둘 다 null, 옛 응답이면 없음) */
  gift_person_name?: string | null;
  gift_event_kind?: GiftEventKind | null;
}

export interface RecurringOccurrenceOut {
  recurring_id: number;
  date: string;
}

export interface EventListOut {
  items: EventOut[];
  /** 조회 범위에 회차가 있는 반복 거래(다음 기한이 범위 앞이어도 담긴다) */
  recurring_due: RecurringOut[];
  /** 범위 안의 회차 날짜(다음 기한부터) — 캘린더는 이 날짜로 표시한다 */
  recurring_occurrences: RecurringOccurrenceOut[];
}

export interface EventCreateIn {
  title: string;
  description?: string | null;
  location?: string | null;
  all_day?: boolean;
  start_at: string;
  end_at?: string | null;
  frequency?: EventFrequency;
  recurrence_end_date?: string | null;
  reminder_minutes_before?: number | null;
  assignee_id?: string | null;
  /** 경조사 일정 — 둘 다 보내거나 둘 다 null, 한 번짜리 일정만. 수정에서 둘 다 생략하면 서버가 그대로 둔다. */
  gift_person_name?: string | null;
  gift_event_kind?: GiftEventKind | null;
}

export type EventUpdateIn = EventCreateIn;

export type TodoFrequency = "once" | "weekly" | "monthly" | "yearly";

export type TodoStatus = "open" | "done";

export interface TodoCompletionOut {
  user: UserOut;
  completed_at: string;
}

export type TodoPriority = "urgent" | "high" | "normal" | "low";

export interface TodoOut {
  id: number;
  title: string;
  memo: string | null;
  due_date: string | null;
  frequency: TodoFrequency;
  creator: UserOut;
  /** 담당자 - null이면 공동(두 사람 모두 담당) */
  assignee: UserOut | null;
  /** 각자 완료 - 켜져 있으면 completions(사람별 체크)에 전원이 있어야 completed_at이 채워진다. */
  each_completes: boolean;
  completions: TodoCompletionOut[];
  /** 우선순위 - 정렬·배지는 utils/todos.ts(sortOpenTodos, TODO_PRIORITY_LABEL). */
  priority: TodoPriority;
  completed_at: string | null;
  completer: UserOut | null;
  created_at: string;
}

export interface TodoCreateIn {
  title: string;
  memo?: string | null;
  due_date?: string | null;
  frequency?: TodoFrequency;
  assignee_id?: string | null;
  each_completes?: boolean;
  priority?: TodoPriority;
}

export type TodoUpdateIn = TodoCreateIn;
