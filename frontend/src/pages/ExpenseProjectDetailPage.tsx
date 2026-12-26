import { useState } from "react";
import { Archive, ArchiveRestore, ArrowLeft, FolderHeart, ListPlus, Plus } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  archiveExpenseProject,
  deleteExpenseProject,
  fetchExpenseProject,
  unarchiveExpenseProject,
  updateExpenseProject,
} from "@/api/expenseProjects";
import Button from "@/components/common/Button";
import CollapsibleGroup from "@/components/common/CollapsibleGroup";
import EmptyState from "@/components/common/EmptyState";
import QueryBoundary from "@/components/common/QueryBoundary";
import RowActionButtons from "@/components/common/RowActionButtons";
import SkeletonCard from "@/components/common/SkeletonCard";
import ProjectAssignModal from "@/components/expenseProjects/ProjectAssignModal";
import ProjectBudgetBar from "@/components/expenseProjects/ProjectBudgetBar";
import ProjectFormModal from "@/components/expenseProjects/ProjectFormModal";
import TransactionListItem from "@/components/transactions/TransactionListItem";
import { EXPENSE_PROJECT_RELATED_KEYS, QUERY_KEYS } from "@/constants/queryKeys";
import { ROUTES } from "@/constants/routes";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { useConfirmDelete } from "@/hooks/useConfirmDelete";
import { useAccounts, useCategories, useSavingsProducts, useUsers } from "@/hooks/useReferenceData";
import { useTransactionActions } from "@/hooks/useTransactionActions";
import { useAuthStore } from "@/stores/authStore";
import { currentDateIso } from "@/utils/date";
import { getHttpStatus } from "@/utils/error";
import { itemCountLabel, projectOwnerRows, unbudgetedSpent } from "@/utils/expenseProjects";
import { invalidateKeys } from "@/utils/queryClient";
import { netExpenseLabel } from "@/utils/refund";
import { toast } from "@/utils/toast";
import type { ExpenseProjectDetailOut, ExpenseProjectIn } from "@/types";
import { formatForeign } from "@/utils/foreignCurrency";

/** 지출 묶음 하나 — 전체 기간 총액·예산, 누가 냈는지, 항목별 소계와 거래. 부부가 같은 화면을 본다. */
export default function ExpenseProjectDetailPage() {
  const projectId = Number(useParams().id);
  const validId = Number.isInteger(projectId) && projectId > 0;
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [modal, setModal] = useState<"edit" | "assign" | null>(null);
  const meId = useAuthStore((s) => s.userId) ?? undefined;

  const projectQuery = useQuery({
    queryKey: QUERY_KEYS.expenseProject(projectId),
    queryFn: () => fetchExpenseProject(projectId),
    enabled: validId,
  });
  // 배우자가 지웠거나 잘못된 주소 — 다시 시도해도 없으므로 오류 화면 대신 안내한다.
  const notFound = !validId || (projectQuery.data === undefined && getHttpStatus(projectQuery.error) === 404);
  const categoriesQuery = useCategories();
  const accountsQuery = useAccounts();
  const savingsProductsQuery = useSavingsProducts();
  const { data: users } = useUsers();
  const txActions = useTransactionActions({
    categories: categoriesQuery.data,
    accounts: accountsQuery.data,
    savingsProducts: savingsProductsQuery.data,
    users,
    currentUserId: meId,
  });

  const refresh = () => invalidateKeys(queryClient, EXPENSE_PROJECT_RELATED_KEYS);
  const updateMutation = useMutation({
    mutationFn: (payload: ExpenseProjectIn) => updateExpenseProject(projectId, payload),
    onSuccess: () => {
      refresh();
      setModal(null);
      toast("지출 묶음을 수정했습니다.", "success");
    },
  });
  const archiveMutation = useMutation({
    mutationFn: (archive: boolean) => (archive ? archiveExpenseProject(projectId) : unarchiveExpenseProject(projectId)),
    onSuccess: ({ is_active }) => {
      refresh();
      toast(is_active ? "보관을 해제했습니다." : "보관했습니다. 합계와 거래는 그대로 남아요.", "success");
    },
  });
  const { openDelete, modal: deleteModal } = useConfirmDelete<ExpenseProjectDetailOut>({
    remove: deleteExpenseProject,
    message: (project) => `"${project.name}" 묶음을 삭제할까요?`,
    onDeleted: () => {
      // 목록만 새로 받는다 — 묶음 전체를 무효화하면 아직 열려 있는 이 상세가 다시 조회돼 404가 난다.
      void queryClient.invalidateQueries({ queryKey: QUERY_KEYS.expenseProjects });
      toast("지출 묶음을 삭제했습니다.", "success");
      navigate(ROUTES.expenseProjects, { replace: true });
    },
  });

  if (notFound) {
    return (
      <div className="card">
        <EmptyState icon={FolderHeart} title="지출 묶음을 찾을 수 없어요" description="삭제됐거나 잘못된 주소예요." compact />
        <div className="flex justify-center">
          <Link to={ROUTES.expenseProjects} className="text-sm text-primary-600 dark:text-primary-400 hover:underline">
            지출 묶음 목록으로
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <Link
        to={ROUTES.expenseProjects}
        className={`inline-flex items-center gap-1 ${TOUCH_TARGET_MIN_HEIGHT} text-sm text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200`}
      >
        <ArrowLeft size={16} aria-hidden="true" />
        지출 묶음 목록
      </Link>

      <QueryBoundary
        queries={[projectQuery, categoriesQuery, accountsQuery, savingsProductsQuery]}
        errorMessage="지출 묶음을 불러오지 못했어요."
        loadingFallback={<SkeletonCard rows={6} />}
      >
        {() => {
          const project = projectQuery.data!;
          return (
            <div className="space-y-4">
              <div className="card space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="text-sm text-gray-500 dark:text-gray-400 break-words">
                      {project.name}
                      {!project.is_active && " (보관됨)"}
                    </p>
                    <p className="mt-1 text-2xl font-bold text-gray-900 dark:text-gray-50">{netExpenseLabel(project.total_spent)}</p>
                    {/* 외화로 낸 지출의 통화별 합 — 원화 총액에 이미 들어 있다(영속 캐시의 옛 응답엔 칸이 없다) */}
                    {(project.foreign_totals ?? []).length > 0 && (
                      <p className="mt-0.5 text-xs text-gray-500 dark:text-gray-400">
                        외화로 낸 돈{" "}
                        {(project.foreign_totals ?? []).map((t) => formatForeign(t.currency, t.amount)).join(" · ")}
                      </p>
                    )}
                  </div>
                  <RowActionButtons
                    onEdit={() => setModal("edit")}
                    // 거래가 있으면 서버가 거절한다(409) — 눌러도 막힌 이유를 모르게 두지 않고 보관을 권한다.
                    onDelete={() =>
                      project.has_transactions
                        ? toast(
                            "거래가 묶여 있어 삭제할 수 없어요. 다 쓴 묶음은 보관해 두거나, 거래를 먼저 풀어 주세요.",
                            "info",
                          )
                        : openDelete(project)
                    }
                    editLabel="묶음 수정"
                    deleteLabel="묶음 삭제"
                  />
                </div>
                <ProjectBudgetBar
                  spent={project.total_spent}
                  budget={project.total_budget}
                  unbudgeted={unbudgetedSpent(project.items)}
                />
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" icon={<ListPlus size={14} />} onClick={() => setModal("assign")}>
                    거래 묶기
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    icon={project.is_active ? <Archive size={14} /> : <ArchiveRestore size={14} />}
                    loading={archiveMutation.isPending}
                    onClick={() => archiveMutation.mutate(project.is_active)}
                  >
                    {project.is_active ? "보관" : "보관 해제"}
                  </Button>
                </div>
              </div>

              {project.owners.length > 0 && (
                <section aria-label="누가 냈는지" className="card space-y-2">
                  <p className="text-xs text-gray-500 dark:text-gray-400">누가 냈는지</p>
                  <dl className="space-y-1.5 text-sm">
                    {projectOwnerRows(project.owners, meId).map((row) => (
                      <div key={row.key} className="flex justify-between gap-3">
                        <dt className="min-w-0 truncate text-gray-700 dark:text-gray-300">{row.label}</dt>
                        <dd className="shrink-0 font-semibold tabular-nums text-gray-900 dark:text-gray-50">
                          {netExpenseLabel(row.amount)}
                        </dd>
                      </div>
                    ))}
                  </dl>
                </section>
              )}

              {project.items.map((item) => {
                const transactions = project.transactions.filter((tx) => tx.expense_project_item?.id === item.id);
                return (
                  <section key={item.id} aria-label={item.name}>
                    <CollapsibleGroup
                      defaultOpen={false}
                      header={
                        <>
                          <span className="truncate text-sm font-medium text-gray-900 dark:text-gray-50">{item.name}</span>
                          <span className="shrink-0 text-xs text-gray-500 dark:text-gray-400">{itemCountLabel(item)}</span>
                        </>
                      }
                      amount={netExpenseLabel(item.spent)}
                      summary={<ProjectBudgetBar spent={item.spent} budget={item.budget_amount} />}
                    >
                      {transactions.map((tx) => (
                        <TransactionListItem
                          key={tx.id}
                          tx={tx}
                          onEdit={txActions.openEdit}
                          showDate
                          showUser
                          users={users}
                          hideProjectBadge
                        />
                      ))}
                      {project.is_active && (
                        <Button
                          size="sm"
                          variant="secondary"
                          icon={<Plus size={14} />}
                          onClick={() => txActions.openCreate(currentDateIso(), item.id)}
                        >
                          {item.name} 지출 추가
                        </Button>
                      )}
                    </CollapsibleGroup>
                  </section>
                );
              })}

              {modal === "edit" && (
                <ProjectFormModal
                  project={project}
                  submitting={updateMutation.isPending}
                  onSubmit={(payload) => updateMutation.mutate(payload)}
                  onClose={() => setModal(null)}
                />
              )}
              {modal === "assign" && <ProjectAssignModal project={project} onClose={() => setModal(null)} />}
            </div>
          );
        }}
      </QueryBoundary>
      {txActions.modals}
      {deleteModal}
    </div>
  );
}
