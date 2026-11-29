import { useMutation, useQueryClient } from "@tanstack/react-query";
import { createTransaction, restoreDeletedTransaction } from "@/api/transactions";
import { TRANSACTION_RELATED_KEYS } from "@/constants/queryKeys";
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

/** 거래 추가 mutation — 대시보드 빠른 추가, 거래내역 페이지, 현금흐름계획 "가계부에 추가"가 공유한다.
 * 연관 캐시 무효화와 실패 토스트는 여기서 하고, 모달 닫기·성공 토스트(문구/되돌리기 버튼이 화면마다
 * 다름)는 호출부의 `onCreated`가 맡는다. */
export function useCreateTransaction(onCreated: (created: TransactionOut) => void) {
  const invalidateAll = useInvalidateTransactionRelated();
  return useMutation({
    mutationFn: createTransaction,
    onSuccess: (created) => {
      invalidateAll();
      onCreated(created);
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
