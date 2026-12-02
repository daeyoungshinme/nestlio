import { useMutation, useQueryClient } from "@tanstack/react-query";
import { PLAN_RELATED_KEYS } from "@/constants/queryKeys";
import { invalidateKeys } from "@/utils/queryClient";
import { toast } from "@/utils/toast";

/** 계획 항목 저장·삭제 뮤테이션 — 연간(AnnualPlanPanel)과 이번 달(useCashflowMonthActions)이 같은 모양이다.
 * 성공하면 연간계획·이번 달·대시보드까지 묶인 PLAN_RELATED_KEYS를 무효화하고(이번 달 뷰는 연간계획의 한 달 단면),
 * 호출자 콜백(모달 닫기)을 부른 뒤 토스트를 띄운다. `invalidate`는 다른 뮤테이션(할부·복사 등)이 같은 묶음을 쓰게 돌려준다. */
export function usePlanItemMutations<TSave, TDelete>(
  save: (payload: TSave) => Promise<unknown>,
  remove: (payload: TDelete) => Promise<unknown>,
  { onSaved, onDeleted }: { onSaved: () => void; onDeleted: () => void },
) {
  const queryClient = useQueryClient();
  const invalidate = () => invalidateKeys(queryClient, PLAN_RELATED_KEYS);

  const upsertMutation = useMutation({
    mutationFn: save,
    onSuccess: () => {
      invalidate();
      onSaved();
      toast("저장했습니다.", "success");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: remove,
    onSuccess: () => {
      invalidate();
      onDeleted();
      toast("삭제했습니다.", "success");
    },
  });

  return { upsertMutation, deleteMutation, invalidate };
}
