import { useState } from "react";
import { Link } from "react-router-dom";
import { Archive, Plus, ShoppingBag, Target, Trophy } from "lucide-react";
import Button from "@/components/common/Button";
import CollapsibleGroup from "@/components/common/CollapsibleGroup";
import CollapsibleHint from "@/components/common/CollapsibleHint";
import ConfirmModal from "@/components/common/ConfirmModal";
import EmptyState from "@/components/common/EmptyState";
import QueryBoundary from "@/components/common/QueryBoundary";
import Tabs from "@/components/common/Tabs";
import GoalFormModal from "@/components/financialPlan/GoalFormModal";
import GoalListCard from "@/components/financialPlan/GoalListCard";
import GoalSectionHeader from "@/components/financialPlan/GoalSectionHeader";
import { EMPTY_GOAL_DRAFT, draftFromGoal, toPayload, type Draft } from "@/components/financialPlan/goalDraft";
import { repeatDraft, repeatResultLine } from "@/components/financialPlan/challengeRepeat";
import { createGoal, deleteGoal, refreshGrowlioGoalSnapshot, updateGoal } from "@/api/goals";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { planViewLink, ROUTES } from "@/constants/routes";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { useConsumeSearchParam } from "@/hooks/useConsumeSearchParam";
import { useCrudMutations } from "@/hooks/useCrudMutations";
import {
  useAccounts,
  useCategories,
  useGoals,
  useLoans,
  useMe,
  useSavingsProducts,
  useUsers,
} from "@/hooks/useReferenceData";
import { toDateIso } from "@/utils/date";
import { celebrateIfCrossed } from "@/utils/goalMilestone";
import { isGoalDone } from "@/utils/goalStatus";
import { GOAL_SORT_LABELS, pinHouseholdGoalsFirst, sortGoals, type GoalSortLabel } from "@/utils/goalSort";
import type { FinancialGoalOut } from "@/types";

/** 끝난 챌린지 "다시 하기" — 그 챌린지로 채운 새 챌린지 폼. */
type RepeatTarget = { repeatOf: FinancialGoalOut };
type FormTarget = "new-goal" | FinancialGoalOut | RepeatTarget;

function isRepeatTarget(target: FormTarget | null): target is RepeatTarget {
  return target !== null && typeof target === "object" && "repeatOf" in target;
}

/** 수정 모달 제목 — 목표 유형마다 다르다. */
function goalFormTitle(formTarget: FormTarget): string {
  if (formTarget === "new-goal") return "목표 추가";
  if (isRepeatTarget(formTarget)) return "챌린지 다시 하기";
  if (formTarget.kind === "challenge") return "챌린지 수정";
  if (formTarget.kind === "net_worth") return "순자산 목표 수정";
  if (formTarget.kind === "combined") return "통합 목표 수정";
  return "재무목표 수정";
}

/** 목표 탭 — 장기목표/챌린지를 함께 관리한다. 현금흐름 계획(가계 전체 달력월 기준 수입·지출
 * 계획)과는 별개의 독립 탭이다: 개별 목표는 각자 다른 기간(목표일)을 기준으로 한 "전체 목표
 * 설정 → 월별 계획 → 월별 달성 확인" 루프를 갖기 때문(.claude/rules/frontend-plan-goals.md 참고). */
export default function GoalsTab() {
  const [formTarget, setFormTarget] = useState<FormTarget | null>(null);
  // 목표 상세의 "다시 하기"(?repeat=<id>) — 목표 목록이 오면 그 챌린지로 폼을 연다.
  const [repeatId, setRepeatId] = useState<number | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<number | null>(null);
  const [sortOption, setSortOption] = useState<GoalSortLabel>("우선순위순");
  // 목표 상세의 "다음 목표 만들기"(?new=goal)는 새 목표 폼을 바로 연다.
  useConsumeSearchParam("new", (value) => {
    if (value === "goal") setFormTarget("new-goal");
  });
  useConsumeSearchParam("repeat", (value) => {
    const id = Number(value);
    if (Number.isInteger(id) && id > 0) setRepeatId(id);
  });

  const goalsQuery = useGoals();
  const { data: savingsProducts } = useSavingsProducts();
  const { data: accounts } = useAccounts();
  const { data: loans } = useLoans();
  const { data: users } = useUsers();
  const { data: me } = useMe();
  // 렌더 중 new Date()는 비순수 호출이라(oxlint) 화면을 연 시점을 한 번만 잡는다(동기화 오래됨 판정용).
  const [openedAt] = useState(() => new Date());
  const today = toDateIso(openedAt);
  const repeatFromLink =
    repeatId !== null
      ? (goalsQuery.data ?? []).find((g) => g.id === repeatId && g.kind === "challenge")
      : undefined;
  const repeatOf = isRepeatTarget(formTarget) ? formTarget.repeatOf : (repeatFromLink ?? null);
  // 상한 챌린지를 다시 할 때만 — 지금 쓰는 카테고리만 묶어 채운다(새로 묶는 건 활성만, 서버 400).
  const repeatsCap = repeatOf?.challenge_metric === "category_cap";
  const { data: expenseCategories } = useCategories("expense", { enabled: repeatsCap });
  const { createMutation, updateMutation, removeMutation: deleteMutation, invalidate } = useCrudMutations({
    // 목표 연동이 바뀌면 저축상품의 linked_goal_id/linked_goal_name(자산·계획 탭 배지)도 바뀌므로 저축상품
    // 관련 쿼리도 함께 무효화한다(savingsProducts는 계획·연간계획 키의 공통 프리픽스). 대시보드 본문의 목표
    // 페이스·잉여자금 코칭도 목표를 읽는다.
    invalidateKeys: [
      QUERY_KEYS.financialGoals,
      QUERY_KEYS.savingsProducts,
      QUERY_KEYS.dashboardBootstrap,
      QUERY_KEYS.dashboardAll,
    ],
    api: { create: createGoal, update: updateGoal, remove: deleteGoal },
    messages: { create: "추가했습니다.", update: "저장했습니다.", remove: "삭제했습니다." },
    onCreateSuccess: (goal) => {
      setFormTarget(null);
      setRepeatId(null);
      // 통합 목표를 막 만들었으면 내 growlio 목표 값을 바로 불러와 합계에 넣는다(배우자 값은 배우자가 앱을 열 때).
      // 실패(growlio 미설정·접속 실패)해도 목표는 이미 저장됐으니 조용히 넘어간다 — 다음 화면 로드 때 다시 시도한다.
      if (goal.kind === "combined") {
        refreshGrowlioGoalSnapshot()
          .then(() => invalidate())
          .catch(() => undefined);
      }
    },
    onUpdateSuccess: () => setFormTarget(null),
    onRemoveSuccess: () => setDeleteTarget(null),
  });

  return (
    <QueryBoundary query={goalsQuery}>
      {(data) => {
        const isSaving = createMutation.isPending || updateMutation.isPending;
        const priorityOrderedGoals = data.slice().sort((a, b) => a.priority - b.priority);
        // 보관한 목표(archived_at)는 맨 아래 "보관함"으로, 달성했지만 아직 보관하지 않은 목표는 "달성한 목표"로
        // 분리한다 — 완료된 항목이 계속 쌓여 목록을 채우는 것을 막기 위함. 달성 판정은 상세 배너와 같은 isGoalDone.
        const archivedGoals = priorityOrderedGoals.filter((g) => g.archived_at !== null);
        const unarchived = priorityOrderedGoals.filter((g) => g.archived_at === null);
        const activeGoalsByPriority = unarchived.filter((g) => !isGoalDone(g));
        const achievedGoals = unarchived.filter(isGoalDone);
        const activeGoals = pinHouseholdGoalsFirst(sortGoals(activeGoalsByPriority, sortOption));

        const handleSubmit = (draft: Draft) => {
          const oldPct =
            formTarget !== null && typeof formTarget === "object" && !isRepeatTarget(formTarget)
              ? Number(formTarget.progress_pct)
              : 0;
          if (formTarget === "new-goal" || repeatOf !== null) {
            createMutation.mutate(toPayload(draft), { onSuccess: (goal) => celebrateIfCrossed(oldPct, goal) });
          } else if (formTarget && !isRepeatTarget(formTarget)) {
            updateMutation.mutate(
              { id: formTarget.id, payload: toPayload(draft) },
              { onSuccess: (goal) => celebrateIfCrossed(oldPct, goal) },
            );
          }
        };

        const renderGoalCard = (goal: FinancialGoalOut) => (
          <GoalListCard
            key={goal.id}
            goal={goal}
            meId={me?.id ?? null}
            openedAt={openedAt}
            onEdit={() => setFormTarget(goal)}
            onDelete={() => setDeleteTarget(goal.id)}
            onRepeat={() => setFormTarget({ repeatOf: goal })}
            onSaved={invalidate}
          />
        );

        // 다시 하기는 상한 챌린지면 카테고리 목록이 온 뒤에 연다(초안은 폼이 열릴 때 한 번만 읽힌다).
        const repeat =
          repeatOf !== null && (!repeatsCap || expenseCategories !== undefined)
            ? repeatDraft(
                repeatOf,
                today,
                new Set((expenseCategories ?? []).filter((c) => !c.is_savings).map((c) => String(c.id))),
              )
            : null;
        const modalInitial =
          repeatOf !== null
            ? (repeat?.draft ?? null)
            : formTarget === "new-goal"
              ? EMPTY_GOAL_DRAFT
              : formTarget !== null
                ? draftFromGoal(formTarget as FinancialGoalOut)
                : null;
        const closeForm = () => {
          setFormTarget(null);
          setRepeatId(null);
        };
        return (
          <div className="space-y-6">
            <div className="flex items-center justify-between gap-2">
              <Link
                to={planViewLink("연간")}
                className="text-xs text-gray-500 dark:text-gray-400 hover:text-primary dark:hover:text-primary-400"
              >
                올해 저축 계획·실적은 연간 탭에서 →
              </Link>
              {/* 함께 사기 목록 — 큰 물건은 거기서 "목표로 만들기"로 이 화면에 온다 */}
              <Link
                to={ROUTES.wishlist}
                className={`shrink-0 flex items-center gap-1.5 px-3 ${TOUCH_TARGET_MIN_HEIGHT} text-sm font-medium text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-700 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-800 transition-colors`}
              >
                <ShoppingBag size={16} aria-hidden="true" />
                함께 사기
              </Link>
            </div>

            <GoalSectionHeader
              title="목표"
              description={
                <CollapsibleHint summary="목표금액·목표일을 정하면 월별 계획이 자동으로 나뉘어요.">
                  저축·투자 상품이나 계좌를 연동하면 이번 달 달성 여부까지 거래내역으로 자동 확인돼요. 부부가 짧게 도전하는
                  챌린지도 목표 추가 시 유형으로 선택할 수 있어요. 통합 목표로 장기 목표와 부부 각자의 growlio 투자목표를 하나로
                  묶어 볼 수 있어요.
                </CollapsibleHint>
              }
              action={
                <Button size="sm" icon={<Plus size={14} />} onClick={() => setFormTarget("new-goal")}>
                  목표 추가
                </Button>
              }
            />

            {data.length === 0 ? (
              <EmptyState
                icon={Target}
                title="등록된 재무목표가 없어요"
                description="위 버튼으로 첫 재무목표나 챌린지를 만들어보세요"
                compact
              />
            ) : (
              <div className="space-y-3">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <p className="text-xs text-gray-500 dark:text-gray-400">총 {data.length}개</p>
                  {activeGoals.length > 1 && (
                    <Tabs tabs={GOAL_SORT_LABELS} activeTab={sortOption} onChange={setSortOption} variant="pill" />
                  )}
                </div>

                {activeGoals.length > 0 ? (
                  <div className="space-y-2">{activeGoals.map(renderGoalCard)}</div>
                ) : (
                  <p className="text-xs text-gray-500 dark:text-gray-400 py-1">
                    진행 중인 목표가 없어요. 모든 목표를 달성했어요! 🎉
                  </p>
                )}

                {achievedGoals.length > 0 && (
                  <CollapsibleGroup
                    header={
                      <span className="flex items-center gap-1.5 text-sm font-semibold text-gray-700 dark:text-gray-300">
                        <Trophy size={14} className="text-primary-500" />
                        달성한 목표
                      </span>
                    }
                    amount={`${achievedGoals.length}개`}
                    defaultOpen={false}
                  >
                    {achievedGoals.map(renderGoalCard)}
                  </CollapsibleGroup>
                )}

                {archivedGoals.length > 0 && (
                  <CollapsibleGroup
                    header={
                      <span className="flex items-center gap-1.5 text-sm font-semibold text-gray-500 dark:text-gray-400">
                        <Archive size={14} aria-hidden="true" />
                        보관함
                      </span>
                    }
                    amount={`${archivedGoals.length}개`}
                    defaultOpen={false}
                  >
                    {archivedGoals.map(renderGoalCard)}
                  </CollapsibleGroup>
                )}
              </div>
            )}

            {modalInitial && (
              <GoalFormModal
                initial={modalInitial}
                title={repeatOf !== null ? "챌린지 다시 하기" : goalFormTitle(formTarget!)}
                submitLabel={repeatOf !== null ? "만들기" : formTarget === "new-goal" ? "추가" : "저장"}
                submitting={isSaving}
                savingsProducts={savingsProducts ?? []}
                accounts={accounts ?? []}
                loans={loans ?? []}
                existingGoal={repeatOf === null && typeof formTarget === "object" ? (formTarget as FinancialGoalOut) : null}
                lockKind={repeatOf !== null}
                notice={
                  repeatOf !== null && repeat ? (
                    <div className="space-y-0.5 text-xs text-gray-500 dark:text-gray-400">
                      <p>{repeatResultLine(repeatOf)}</p>
                      {repeat.droppedCategories > 0 && (
                        <p>쓰지 않는 카테고리 {repeat.droppedCategories}개는 빼고 채웠어요.</p>
                      )}
                    </div>
                  ) : undefined
                }
                canCreateNetWorth={!(goalsQuery.data ?? []).some((g) => g.kind === "net_worth")}
                canCreateCombined={!(goalsQuery.data ?? []).some((g) => g.kind === "combined")}
                goals={goalsQuery.data ?? []}
                users={users ?? []}
                onClose={closeForm}
                onSubmit={handleSubmit}
              />
            )}

            {deleteTarget !== null && (
              <ConfirmModal
                message="삭제할까요?"
                loading={deleteMutation.isPending}
                onConfirm={() => deleteMutation.mutate(deleteTarget)}
                onCancel={() => setDeleteTarget(null)}
              />
            )}
          </div>
        );
      }}
    </QueryBoundary>
  );
}
