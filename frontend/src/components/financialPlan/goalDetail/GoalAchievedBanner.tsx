import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Archive, ArchiveRestore, PartyPopper } from "lucide-react";
import Button from "@/components/common/Button";
import ConfirmModal from "@/components/common/ConfirmModal";
import { archiveGoal, unarchiveGoal } from "@/api/goals";
import { ASSET_RELATED_KEYS, PLAN_RELATED_KEYS } from "@/constants/queryKeys";
import { ROUTES } from "@/constants/routes";
import { TOUCH_TARGET_COMPACT_MOBILE_ONLY } from "@/constants/uiSizes";
import { successCalloutClass, successCalloutTextClass } from "@/utils/colors";
import { formatDate } from "@/utils/format";
import { isGoalDone } from "@/utils/goalStatus";
import { invalidateKeys } from "@/utils/queryClient";
import { toast } from "@/utils/toast";
import type { FinancialGoalOut } from "@/types";

/** 다음 목표 만들기 — GoalsTab이 `?new=goal`을 소비해 새 목표 폼을 연다. */
export const NEW_GOAL_LINK = `${ROUTES.goals}?new=goal`;

const ARCHIVABLE_KINDS = new Set<FinancialGoalOut["kind"]>(["goal", "challenge"]);

const linkClass = `inline-flex items-center px-3 ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} rounded-lg border border-primary-300 dark:border-primary-700 text-sm font-medium text-primary-700 dark:text-primary-300 hover:bg-primary-50 dark:hover:bg-primary-950`;

/** 목표를 이룬 뒤의 흐름 — 축하하고, 보관(연결한 상품을 풀어 다음 목표에 쓸 수 있게)하거나 다음 목표를 만든다.
 * 순자산·통합 목표는 가구 기준 목표라 보관하지 않고 목표 금액을 올리라고 안내한다. 보관한 목표면 해제 버튼만. */
export default function GoalAchievedBanner({ goal }: { goal: FinancialGoalOut }) {
  const queryClient = useQueryClient();
  const archivable = ARCHIVABLE_KINDS.has(goal.kind);
  const hasFunding = goal.funding_sources.length > 0;
  const [confirming, setConfirming] = useState(false);
  const [releaseFunding, setReleaseFunding] = useState(true);
  // 자금원 연결이 풀리면 상품 행의 "목표" 배지·순자산 목표 진행 등도 바뀐다 — 자산 묶음(financialGoals 포함)을 무효화.
  // 목표 연동 상품의 월 계획(현금흐름·연간 계획의 "목표 연동" 행)도 바뀌므로 계획 묶음까지.
  const onDone = (message: string) => {
    invalidateKeys(queryClient, [...ASSET_RELATED_KEYS, ...PLAN_RELATED_KEYS]);
    toast(message, "success");
  };
  const archiveMutation = useMutation({
    mutationFn: (release: boolean) => archiveGoal(goal.id, { release_funding: release }),
    onSuccess: (_, release) => {
      setConfirming(false);
      onDone(release && hasFunding ? "보관했어요. 연결했던 상품은 다음 목표에 연결할 수 있어요." : "보관했어요.");
    },
  });
  const unarchiveMutation = useMutation({
    mutationFn: () => unarchiveGoal(goal.id),
    onSuccess: () => onDone("보관을 해제했어요."),
  });

  if (goal.archived_at !== null) {
    return (
      <div className="card flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-gray-600 dark:text-gray-300">
          보관한 목표예요{goal.achieved_on ? ` · ${formatDate(goal.achieved_on)}에 이뤘어요` : ""}.
        </p>
        <Button
          size="sm"
          variant="secondary"
          icon={<ArchiveRestore size={14} />}
          loading={unarchiveMutation.isPending}
          onClick={() => unarchiveMutation.mutate()}
        >
          보관 해제
        </Button>
      </div>
    );
  }

  if (!isGoalDone(goal)) return null;

  return (
    <div className={`rounded-xl p-4 space-y-3 ${successCalloutClass()}`}>
      <p className={`flex items-center gap-2 text-sm font-semibold ${successCalloutTextClass()}`}>
        <PartyPopper size={18} aria-hidden="true" />
        {goal.achieved_on ? `${formatDate(goal.achieved_on)}에 ` : ""}“{goal.name}” 목표를 이뤘어요! 함께 해냈어요.
      </p>
      <div className="flex flex-wrap gap-2">
        {archivable ? (
          <>
            <Button
              size="sm"
              icon={<Archive size={14} />}
              loading={archiveMutation.isPending && !confirming}
              onClick={() => (hasFunding ? setConfirming(true) : archiveMutation.mutate(false))}
            >
              보관하기
            </Button>
            <Link to={NEW_GOAL_LINK} className={linkClass}>
              다음 목표 만들기
            </Link>
          </>
        ) : (
          <Link to={ROUTES.goals} className={linkClass}>
            목표 목록에서 금액 올리기
          </Link>
        )}
      </div>
      {confirming && (
        <ConfirmModal
          danger={false}
          message={`“${goal.name}” 목표를 보관할까요? 진행금액은 지금 값으로 남아요.`}
          confirmLabel="보관하기"
          loading={archiveMutation.isPending}
          onConfirm={() => archiveMutation.mutate(releaseFunding)}
          onCancel={() => setConfirming(false)}
        >
          <label className="mt-3 flex items-start gap-2 text-sm text-gray-700 dark:text-gray-200">
            <input
              type="checkbox"
              className="mt-0.5"
              checked={releaseFunding}
              onChange={(e) => setReleaseFunding(e.target.checked)}
            />
            <span>
              연결한 상품 {goal.funding_sources.length}개 풀기 — 다음 목표에 연결할 수 있어요.
              <span className="block text-xs text-gray-500 dark:text-gray-400">보관을 해제해도 연결은 되살아나지 않아요.</span>
            </span>
          </label>
        </ConfirmModal>
      )}
    </div>
  );
}
