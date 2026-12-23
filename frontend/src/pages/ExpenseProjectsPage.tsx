import { useState } from "react";
import { ArrowLeft, FolderHeart, Plus } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { createExpenseProject } from "@/api/expenseProjects";
import Button from "@/components/common/Button";
import CollapsibleGroup from "@/components/common/CollapsibleGroup";
import EmptyState from "@/components/common/EmptyState";
import QueryBoundary from "@/components/common/QueryBoundary";
import ProjectBudgetBar from "@/components/expenseProjects/ProjectBudgetBar";
import ProjectFormModal from "@/components/expenseProjects/ProjectFormModal";
import { unbudgetedSpent } from "@/utils/expenseProjects";
import { EXPENSE_PROJECT_RELATED_KEYS } from "@/constants/queryKeys";
import { expenseProjectLink, ROUTES } from "@/constants/routes";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { useCrudMutations } from "@/hooks/useCrudMutations";
import { useExpenseProjects } from "@/hooks/useReferenceData";
import { netExpenseLabel } from "@/utils/refund";
import type { ExpenseProjectIn, ExpenseProjectOut } from "@/types";

function ProjectCard({ project }: { project: ExpenseProjectOut }) {
  return (
    <Link
      to={expenseProjectLink(project.id)}
      className="card block space-y-2 hover:bg-gray-50 dark:hover:bg-gray-800 transition-colors"
    >
      <div className="flex items-baseline justify-between gap-3">
        <span className="min-w-0 truncate text-sm font-medium text-gray-900 dark:text-gray-50">{project.name}</span>
        <span className="shrink-0 text-base font-semibold tabular-nums text-gray-900 dark:text-gray-50">
          {netExpenseLabel(project.total_spent)}
        </span>
      </div>
      <ProjectBudgetBar spent={project.total_spent} budget={project.total_budget} unbudgeted={unbudgetedSpent(project.items)} />
      <p className="text-xs text-gray-500 dark:text-gray-400">
        항목 {project.items.length}개 · 거래 {project.transaction_count}건
      </p>
    </Link>
  );
}

/** 지출 묶음 목록 — 결혼 준비처럼 여러 달에 걸친 지출을 모아 부부가 함께 본다. 주 메뉴에 없고 가계부 상단에서 들어온다. */
export default function ExpenseProjectsPage() {
  const navigate = useNavigate();
  const [showForm, setShowForm] = useState(false);
  const projectsQuery = useExpenseProjects();
  const { createMutation } = useCrudMutations<ExpenseProjectIn, never, ExpenseProjectOut>({
    invalidateKeys: EXPENSE_PROJECT_RELATED_KEYS,
    api: { create: createExpenseProject },
    messages: { create: "지출 묶음을 만들었습니다." },
    onCreateSuccess: (project) => navigate(expenseProjectLink(project.id)),
  });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <Link
          to={ROUTES.transactions}
          className={`inline-flex items-center gap-1 ${TOUCH_TARGET_MIN_HEIGHT} text-sm text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200`}
        >
          <ArrowLeft size={16} aria-hidden="true" />
          가계부
        </Link>
        <Button size="sm" icon={<Plus size={14} />} onClick={() => setShowForm(true)}>
          새 묶음
        </Button>
      </div>

      <QueryBoundary query={projectsQuery} errorMessage="지출 묶음을 불러오지 못했어요.">
        {(projects) => {
          const active = projects.filter((p) => p.is_active);
          const archived = projects.filter((p) => !p.is_active);
          return (
            <div className="space-y-3">
              {active.length === 0 && (
                <EmptyState
                  icon={FolderHeart}
                  title="진행 중인 지출 묶음이 없어요"
                  description="결혼 준비처럼 여러 달에 걸친 지출을 한곳에 모아 볼 수 있어요."
                />
              )}
              {active.map((project) => (
                <ProjectCard key={project.id} project={project} />
              ))}
              {archived.length > 0 && (
                <CollapsibleGroup
                  defaultOpen={false}
                  header={<span className="text-sm text-gray-500 dark:text-gray-400">보관함 {archived.length}개</span>}
                >
                  {archived.map((project) => (
                    <ProjectCard key={project.id} project={project} />
                  ))}
                </CollapsibleGroup>
              )}
            </div>
          );
        }}
      </QueryBoundary>

      {showForm && (
        <ProjectFormModal
          submitting={createMutation.isPending}
          onSubmit={(payload) => createMutation.mutate(payload)}
          onClose={() => setShowForm(false)}
        />
      )}
    </div>
  );
}
