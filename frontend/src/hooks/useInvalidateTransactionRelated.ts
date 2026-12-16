import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  createTransaction,
  deleteTransaction,
  fetchTransactionDuplicate,
  fetchUpcomingRecurringMatch,
  restoreDeletedTransaction,
} from "@/api/transactions";
import { TRANSACTION_RELATED_KEYS } from "@/constants/queryKeys";
import { useRecurringMutations } from "@/hooks/useRecurringMutations";
import { formatDate, formatKrw } from "@/utils/format";
import { invalidateKeys } from "@/utils/queryClient";
import { toast } from "@/utils/toast";
import type { TransactionOut } from "@/types";

/** Invalidates every cache a transaction create/update/delete/import can affect
 * (TRANSACTION_RELATED_KEYS). Shared by every transaction create/update/delete entry
 * point (list, day modal, import) so they don't drift. */
export function useInvalidateTransactionRelated() {
  const queryClient = useQueryClient();
  return () => invalidateKeys(queryClient, TRANSACTION_RELATED_KEYS);
}

/** "2026.08.10에 민지님이 적은 "고깃집" 45,000원" — 겹친 쪽 거래를 한 줄로. */
function describeExisting(tx: TransactionOut): string {
  const by = {
    manual: `${tx.user.display_name}님이 적은`,
    import: "가져온",
    recurring: "반복 거래로 기록된",
  }[tx.source];
  return `${formatDate(tx.transaction_date)}에 ${by} "${tx.description || tx.category.name}" ${formatKrw(tx.amount)}`;
}

/** 거래 추가 mutation — 대시보드 빠른 추가, 거래내역 페이지, 현금흐름계획 "가계부에 추가"가 공유한다.
 * 연관 캐시 무효화와 실패 토스트는 여기서 하고, 모달 닫기·성공 토스트(문구/되돌리기 버튼이 화면마다
 * 다름)는 호출부의 `onCreated`가 맡는다. 곧 자동으로 기록될 반복 내역을 먼저 적은 것 같으면 이번 회차를 건너뛸지 묻는다. 배우자·가져오기·반복거래가 이미 적은 돈 같으면 저장 뒤에 한 번 알린다 —
 * 보조 안내라 조회에 실패하면 조용히 넘어가고, 그냥 두면 가계부의 "두 번 적은 것 같은 내역"에 남는다. */
export function useCreateTransaction(onCreated: (created: TransactionOut) => void) {
  const invalidateAll = useInvalidateTransactionRelated();
  const restore = useRestoreDeletedTransaction();
  const removeCreated = useMutation({
    mutationFn: (id: number) => deleteTransaction(id),
    onSuccess: (_, id) => {
      invalidateAll();
      toast("방금 적은 내역을 지웠어요.", "success", { label: "되돌리기", onClick: () => restore.mutate(id) });
    },
  });
  const { skipMutation } = useRecurringMutations({
    onSkipSuccess: (item) =>
      toast(
        item.is_active
          ? `이번 회차는 자동으로 적지 않을게요. 다음 예정일은 ${formatDate(item.next_due_date)}이에요.`
          : "마지막 회차를 건너뛰어 반복 내역이 끝났어요.",
        "success",
      ),
  });
  const warnIfDuplicate = async (createdId: number) => {
    try {
      const pair = await fetchTransactionDuplicate(createdId);
      if (!pair) {
        const upcoming = await fetchUpcomingRecurringMatch(createdId);
        if (!upcoming) return;
        toast(
          `${formatDate(upcoming.due_date)}에 자동으로 적힐 같은 내역이 있어요: "${upcoming.name}"`,
          "info",
          {
            label: "이번 회차 건너뛰기",
            onClick: () => skipMutation.mutate({ id: upcoming.recurring_id, dueDate: upcoming.due_date }),
          },
        );
        return;
      }
      const existing = pair.first.id === createdId ? pair.second : pair.first;
      toast(`이미 있는 내역 같아요. ${describeExisting(existing)}`, "info", {
        label: "방금 것 지우기",
        onClick: () => removeCreated.mutate(createdId),
      });
    } catch {
      // 바로 "취소"해 이미 지운 거래(404)이거나 조회 실패 — 저장은 끝났으니 알리지 않는다
    }
  };
  return useMutation({
    mutationFn: createTransaction,
    onSuccess: (created) => {
      invalidateAll();
      onCreated(created);
      void warnIfDuplicate(created.id);
    },
  });
}

/** 지운 거래 되돌리기 — 삭제 토스트의 "되돌리기"와 설정 › 최근 삭제한 거래가 공유한다. 같은 id로 다시 생기고
 * 저축상품 잔액도 다시 반영되므로 거래 묶음 전체를 무효화한다. 비우고 되돌린 참조가 있으면 그 안내를 띄운다. */
export function useRestoreDeletedTransaction() {
  const invalidateAll = useInvalidateTransactionRelated();
  return useMutation({
    mutationFn: restoreDeletedTransaction,
    onSuccess: ({ warnings }) => {
      invalidateAll();
      toast(warnings.length > 0 ? `내역을 되돌렸어요. ${warnings.join(" ")}` : "내역을 되돌렸어요.", "success");
    },
  });
}
