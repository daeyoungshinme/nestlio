import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { ChevronLeft, Plus, Power, RotateCcw } from "lucide-react";
import { fetchRecurringAmountSuggestions } from "@/api/recurring";
import Button from "@/components/common/Button";
import CollapsibleGroup from "@/components/common/CollapsibleGroup";
import ConfirmModal from "@/components/common/ConfirmModal";
import EmptyState from "@/components/common/EmptyState";
import QueryBoundary from "@/components/common/QueryBoundary";
import Modal from "@/components/common/Modal";
import RowActionButtons from "@/components/common/RowActionButtons";
import RecurringForm, { buildRecurringPayload } from "@/components/transactions/RecurringForm";
import type { RecurringFormValues } from "@/components/transactions/RecurringForm";
import { useRecurringAll } from "@/hooks/useReferenceData";
import { useRecurringMutations } from "@/hooks/useRecurringMutations";
import { transactionTypeBadgeStyle } from "@/utils/colors";
import { formatKrw } from "@/utils/format";
import type { CategoryOut, RecurringAmountSuggestionOut, RecurringOut } from "@/types";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";

const FREQUENCY_LABEL: Record<RecurringOut["frequency"], string> = {
  weekly: "매주",
  monthly: "매월",
  yearly: "매년",
};

function scheduleLabel(item: RecurringOut): string {
  if (item.frequency === "monthly" && item.days_of_month && item.days_of_month.length > 0) {
    return `매월 ${item.days_of_month.join(", ")}일`;
  }
  return FREQUENCY_LABEL[item.frequency];
}

interface Props {
  categories: CategoryOut[];
  onClose: () => void;
}

function RecurringRow({
  item,
  onEdit,
  action,
  suggestion,
  onApplySuggestion,
  applying = false,
}: {
  item: RecurringOut;
  onEdit?: () => void;
  action: { label: string; icon: ReactNode; onClick: () => void };
  suggestion?: RecurringAmountSuggestionOut;
  onApplySuggestion?: () => void;
  applying?: boolean;
}) {
  return (
    <div className="py-3 flex items-center justify-between gap-3">
      <div className="min-w-0">
        <div className="flex items-center gap-2">
          <span
            className={`shrink-0 px-1.5 py-0.5 rounded-sm text-[11px] font-medium ${transactionTypeBadgeStyle(item.type)}`}
          >
            {item.type === "income" ? "수입" : "지출"}
          </span>
          <span className="text-sm font-medium text-gray-900 dark:text-gray-50 truncate">{item.name}</span>
          <span className="shrink-0 text-xs text-gray-400 dark:text-gray-500">{scheduleLabel(item)}</span>
        </div>
        <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
          {item.category.name} · {formatKrw(item.amount)}
          {item.amount_varies && " (예상)"} · 다음 예정일 {item.next_due_date}
        </p>
        {suggestion && onApplySuggestion && (
          <div className="mt-1.5 flex flex-wrap items-center gap-2">
            <span className="text-xs text-gray-600 dark:text-gray-300">
              최근 {suggestion.sample_count}번 실제 평균 {formatKrw(suggestion.suggested_amount)}
            </span>
            <Button size="sm" variant="outline" loading={applying} onClick={onApplySuggestion}>
              예상 금액으로
            </Button>
          </div>
        )}
      </div>
      <RowActionButtons
        onEdit={onEdit}
        onDelete={action.onClick}
        deleteLabel={action.label}
        deleteIcon={action.icon}
      />
    </div>
  );
}

export default function RecurringManageSheet({ categories, onClose }: Props) {
  const [formTarget, setFormTarget] = useState<"new" | RecurringOut | null>(null);
  const [deactivateTarget, setDeactivateTarget] = useState<RecurringOut | null>(null);

  const recurringQuery = useRecurringAll();
  // 금액이 매번 다른 반복거래의 예상 금액이 실제와 벌어지면 계획·남은 돈·자동 기록이 계속 어긋난다.
  const suggestionsQuery = useQuery({
    queryKey: QUERY_KEYS.recurringAmountSuggestions,
    queryFn: fetchRecurringAmountSuggestions,
  });
  const suggestions = useMemo(
    () => new Map((suggestionsQuery.data ?? []).map((s) => [s.recurring_id, s])),
    [suggestionsQuery.data],
  );

  const {
    createMutation,
    updateMutation,
    removeMutation: deactivateMutation,
    reactivateMutation,
  } = useRecurringMutations({
    messages: {
      create: "반복 내역을 등록했습니다.",
      update: "수정했습니다.",
      remove: "비활성화했습니다.",
      reactivate: "다시 활성화했습니다.",
    },
    onCreateSuccess: () => setFormTarget(null),
    onUpdateSuccess: () => setFormTarget(null),
    onRemoveSuccess: () => setDeactivateTarget(null),
  });

  const handleSubmit = (values: RecurringFormValues) => {
    const payload = buildRecurringPayload(values, categories);
    if (formTarget && formTarget !== "new") {
      updateMutation.mutate({ id: formTarget.id, payload });
    } else {
      createMutation.mutate(payload);
    }
  };

  const showingForm = formTarget !== null;
  const items = recurringQuery.data?.items;
  const activeItems = useMemo(() => (items ?? []).filter((item) => item.is_active), [items]);
  const inactiveItems = useMemo(() => (items ?? []).filter((item) => !item.is_active), [items]);

  return (
    <>
      <Modal
        onClose={onClose}
        title={showingForm ? (formTarget === "new" ? "반복 내역 추가" : "반복 내역 수정") : "반복 내역 관리"}
        size={showingForm ? "sm" : "md"}
        // 폼을 쓰는 중엔 바깥을 잘못 눌러도 입력이 사라지지 않게 닫지 않는다(목록일 땐 닫힘).
        closeOnBackdrop={!showingForm}
      >
        {showingForm ? (
          <div className="p-4 overflow-y-auto">
            <button
              type="button"
              onClick={() => setFormTarget(null)}
              className={`mb-3 flex items-center gap-1 ${TOUCH_TARGET_MIN_HEIGHT} text-sm text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-300`}
            >
              <ChevronLeft size={16} aria-hidden="true" /> 목록으로
            </button>
            <RecurringForm
              categories={categories}
              initial={formTarget === "new" ? undefined : formTarget}
              submitLabel={formTarget === "new" ? "추가" : "저장"}
              submitting={createMutation.isPending || updateMutation.isPending}
              onSubmit={handleSubmit}
              editing={formTarget !== "new"}
            />
          </div>
        ) : (
          <div className="p-4 space-y-3 overflow-y-auto">
            <Button size="sm" icon={<Plus size={14} />} onClick={() => setFormTarget("new")}>
              반복 내역 추가
            </Button>

            {/* 조회 실패를 "등록된 반복 내역이 없습니다"로 보여주면 중복 등록을 유발하므로 에러는 따로 표시한다. */}
            <QueryBoundary
              query={recurringQuery}
              compact
              errorMessage="반복 내역을 불러오지 못했어요"
              loadingFallback={<p className="text-sm text-gray-400 dark:text-gray-500 py-4 text-center">불러오는 중...</p>}
            >
              {(data) => (data.items.length === 0 ? <EmptyState title="등록된 반복 내역이 없습니다" compact /> : null)}
            </QueryBoundary>

            <div className="divide-y divide-gray-100 dark:divide-gray-800">
              {activeItems.map((item) => (
                <RecurringRow
                  key={item.id}
                  item={item}
                  onEdit={() => setFormTarget(item)}
                  suggestion={suggestions.get(item.id)}
                  onApplySuggestion={() => {
                    const suggestion = suggestions.get(item.id);
                    if (suggestion) updateMutation.mutate({ id: item.id, payload: { amount: suggestion.suggested_amount } });
                  }}
                  applying={updateMutation.isPending && updateMutation.variables?.id === item.id}
                  action={{
                    label: "비활성화",
                    icon: <Power size={16} />,
                    onClick: () => setDeactivateTarget(item),
                  }}
                />
              ))}
            </div>

            {inactiveItems.length > 0 && (
              <CollapsibleGroup
                defaultOpen={false}
                header={
                  <span className="text-sm font-semibold text-gray-500 dark:text-gray-400">
                    중지된 반복 내역 ({inactiveItems.length})
                  </span>
                }
              >
                <div className="divide-y divide-gray-100 dark:divide-gray-800 opacity-60">
                  {inactiveItems.map((item) => (
                    <RecurringRow
                      key={item.id}
                      item={item}
                      action={{
                        label: "재활성화",
                        icon: <RotateCcw size={16} />,
                        onClick: () => reactivateMutation.mutate(item.id),
                      }}
                    />
                  ))}
                </div>
              </CollapsibleGroup>
            )}
          </div>
        )}
      </Modal>

      {deactivateTarget && (
        <ConfirmModal
          message={`"${deactivateTarget.name}" 반복 내역을 비활성화할까요? 더 이상 새 내역이 자동 생성되지 않습니다.`}
          confirmLabel="비활성화"
          loading={deactivateMutation.isPending}
          onConfirm={() => deactivateMutation.mutate(deactivateTarget.id)}
          onCancel={() => setDeactivateTarget(null)}
        />
      )}
    </>
  );
}
