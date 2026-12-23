import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { QueryKey } from "@tanstack/react-query";
import {
  createRecurring,
  deactivateRecurring,
  reactivateRecurring,
  recordRecurringEarly,
  skipNextRecurring,
  unskipRecurring,
  updateRecurring,
} from "@/api/recurring";
import { deleteTransaction } from "@/api/transactions";
import { QUERY_KEYS, TRANSACTION_RELATED_KEYS } from "@/constants/queryKeys";
import { useCrudMutations } from "@/hooks/useCrudMutations";
import { currentDateIso } from "@/utils/date";
import { formatDate, formatKrw } from "@/utils/format";
import { nextPostDate } from "@/utils/recurringSchedule";
import { invalidateKeys } from "@/utils/queryClient";
import { toast } from "@/utils/toast";
import type { HolidayRule, RecurringCreateIn, RecurringOut, RecurringRecordIn, RecurringUpdateIn } from "@/types";

/** 반복 내역이 바뀌면 함께 낡는 캐시 — 캘린더의 recurring_due 배지(모든 월), 현금흐름계획의
 * 연결 배지(`recurring_active`)·예산(이번 달과 연간 모두 — 연동 항목 금액이 반복내역을 read-through), 이를 읽는 대시보드 코칭. 호출부마다 고르던 것을 여기로 고정한다. */
const RECURRING_RELATED_KEYS: QueryKey[] = [
  QUERY_KEYS.recurring,
  QUERY_KEYS.eventsAll,
  QUERY_KEYS.cashflowPlanAll,
  QUERY_KEYS.annualPlanAll,
  QUERY_KEYS.dashboardAll,
  // 반복거래를 저장하며 새 태그가 생긴다 — 자동완성·설정 › 태그 목록
  QUERY_KEYS.tags,
];

interface Options {
  messages?: { create?: string; update?: string; remove?: string; reactivate?: string };
  onCreateSuccess?: (item: RecurringOut) => void;
  onUpdateSuccess?: (item: RecurringOut) => void;
  onRemoveSuccess?: () => void;
  onReactivateSuccess?: (item: RecurringOut) => void;
  onSkipSuccess?: (item: RecurringOut) => void;
  onRecordSuccess?: () => void;
}

/** 반복 내역(RecurringExpense) 생성/수정/비활성화/재활성화/회차 건너뛰기·되살리기·미리 적기 mutation을 캡슐화한다.
 * "반복 내역 관리" 시트와 현금흐름계획의 "반복내역으로 등록" 흐름이 각자 페이로드 변환과
 * invalidate/toast 로직을 따로 구현하던 것을 하나로 모았다 — 페이로드 변환 자체는
 * `RecurringForm`의 `buildRecurringPayload`를 함께 쓴다. 재활성화는 useCrudMutations의
 * create/update/remove 3종 고정 계약에 맞지 않아 별도 mutation으로 손으로 추가한다. */
export function useRecurringMutations({
  messages,
  onCreateSuccess,
  onUpdateSuccess,
  onRemoveSuccess,
  onReactivateSuccess,
  onSkipSuccess,
  onRecordSuccess,
}: Options = {}) {
  const { createMutation, updateMutation, removeMutation, invalidate } = useCrudMutations<
    RecurringCreateIn,
    RecurringUpdateIn,
    RecurringOut
  >({
    invalidateKeys: RECURRING_RELATED_KEYS,
    api: { create: createRecurring, update: updateRecurring, remove: deactivateRecurring },
    messages,
    onCreateSuccess,
    onUpdateSuccess,
    onRemoveSuccess,
  });

  const reactivateMutation = useMutation({
    mutationFn: reactivateRecurring,
    onSuccess: (item) => {
      invalidate();
      if (messages?.reactivate) toast(messages.reactivate, "success");
      onReactivateSuccess?.(item);
    },
  });

  const unskipMutation = useMutation({
    mutationFn: ({ id, dueDate }: { id: number; dueDate: string }) => unskipRecurring(id, { due_date: dueDate }),
    onSuccess: (item) => {
      invalidate();
      const when = nextPostDate(item) > currentDateIso() ? "그날" : "다음 자동 기록 때";
      toast(`${formatDate(nextPostDate(item))} 회차를 되살렸어요. ${when} 가계부에 적혀요.`, "success");
    },
  });

  const skipMutation = useMutation({
    mutationFn: ({ id, dueDate }: { id: number; dueDate: string }) => skipNextRecurring(id, { due_date: dueDate }),
    onSuccess: (item, variables) => {
      invalidate();
      toast(
        item.is_active
          ? `이번 회차를 건너뛰었어요. 다음 예정일은 ${formatDate(nextPostDate(item))}이에요.`
          : "마지막 회차를 건너뛰어 반복 내역이 끝났어요.",
        "success",
        { label: "되돌리기", onClick: () => unskipMutation.mutate(variables) },
      );
      onSkipSuccess?.(item);
    },
  });

  const queryClient = useQueryClient();
  const invalidateWithTransactions = () => {
    invalidate();
    invalidateKeys(queryClient, TRANSACTION_RELATED_KEYS);
  };

  /** 미리 적은 것 되돌리기 — 거래를 지우고 넘긴 회차를 되살린다. 거래만 지워진 채 실패해도 관리 시트에서 되살릴 수 있다. */
  const undoRecordMutation = useMutation({
    mutationFn: async ({ txId, id, dueDate }: { txId: number; id: number; dueDate: string }) => {
      await deleteTransaction(txId);
      return unskipRecurring(id, { due_date: dueDate });
    },
    onSuccess: (item) => toast(`되돌렸어요. ${formatDate(nextPostDate(item))}에 자동으로 적혀요.`, "success"),
    onSettled: invalidateWithTransactions,
  });

  const recordMutation = useMutation({
    /** `postDate`는 그 회차가 적혔을 날(주말·공휴일이면 옮긴 날) — 안내 문구에만 쓴다 */
    mutationFn: ({ id, payload }: { id: number; payload: RecurringRecordIn; postDate?: string }) =>
      recordRecurringEarly(id, payload),
    onSuccess: (tx, { id, payload, postDate }) => {
      invalidateWithTransactions();
      toast(
        `${tx.description} ${formatKrw(tx.amount)}을 적었어요. ${formatDate(postDate ?? payload.due_date)}에는 또 적지 않아요.`,
        "success",
        {
          label: "되돌리기",
          onClick: () => undoRecordMutation.mutate({ txId: tx.id, id, dueDate: payload.due_date }),
        },
      );
      onRecordSuccess?.();
    },
  });

  /** 여러 반복 내역의 주말·공휴일 규칙을 한꺼번에 — 일부가 실패해도 성공한 것은 남으니 어느 쪽이든 다시 받는다 */
  const holidayRuleMutation = useMutation({
    mutationFn: (changes: { id: number; rule: HolidayRule }[]) =>
      Promise.all(changes.map(({ id, rule }) => updateRecurring(id, { holiday_rule: rule }))),
    onSuccess: (updated) =>
      toast(`${updated.length}건이 주말·공휴일이면 평일로 옮겨 적혀요. 다음 회차부터예요.`, "success"),
    onSettled: () => invalidate(),
  });

  return {
    createMutation,
    updateMutation,
    removeMutation,
    reactivateMutation,
    skipMutation,
    unskipMutation,
    recordMutation,
    holidayRuleMutation,
  };
}
