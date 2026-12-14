import { useId, useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { assignExpenseProject } from "@/api/expenseProjects";
import { fetchTransactions } from "@/api/transactions";
import Button from "@/components/common/Button";
import EmptyState from "@/components/common/EmptyState";
import FormInput from "@/components/common/FormInput";
import Modal from "@/components/common/Modal";
import QueryBoundary from "@/components/common/QueryBoundary";
import SkeletonCard from "@/components/common/SkeletonCard";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import { EXPENSE_PROJECT_RELATED_KEYS, QUERY_KEYS } from "@/constants/queryKeys";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { sumAmounts } from "@/utils/amount";
import { currentDateIso, shiftDateIso } from "@/utils/date";
import { formatDate, formatKrw } from "@/utils/format";
import { absAmount, isLinkedRefund, isRefund, netExpenseLabel } from "@/utils/refund";
import { invalidateKeys } from "@/utils/queryClient";
import { toast } from "@/utils/toast";
import type { ExpenseProjectOut } from "@/types";

/** 한 번에 그리는 후보 수 — 1년치를 다 그리면 휴대폰에서 버벅인다. 넘치면 검색어·기간으로 좁히게 안내한다. */
const MAX_VISIBLE = 200;
const RELEASE = "release";

/** 이미 적어 둔 지출을 골라 묶음 항목에 한 번에 넣는다(옮기기·풀기 포함). 선택은 지금 보이는 목록에만 적용된다 —
 * 검색을 바꿔 안 보이게 된 거래가 모르는 사이에 묶이지 않게. */
export default function ProjectAssignModal({ project, onClose }: { project: ExpenseProjectOut; onClose: () => void }) {
  const fieldId = useId();
  const queryClient = useQueryClient();
  const [defaultFrom] = useState(() => shiftDateIso(currentDateIso(), -365));
  const [defaultTo] = useState(currentDateIso);
  const [dateFrom, setDateFrom] = useState(defaultFrom);
  const [dateTo, setDateTo] = useState(defaultTo);
  const [search, setSearch] = useState("");
  const [showLinked, setShowLinked] = useState(false);
  const [selected, setSelected] = useState<ReadonlySet<number>>(new Set());
  const [target, setTarget] = useState("");
  const q = useDebouncedValue(search.trim(), 300);

  // 날짜를 지우면 서버가 이번 달로 채우므로 기본 기간으로 되돌려 보낸다.
  const filters = { date_from: dateFrom || defaultFrom, date_to: dateTo || defaultTo, q: q || undefined };
  const candidatesQuery = useQuery({
    queryKey: QUERY_KEYS.expenseProjectCandidates(filters),
    queryFn: () => fetchTransactions({ ...filters, type: "expense" }),
    placeholderData: keepPreviousData,
  });

  // 원 거래가 남아 있는 환불은 원 거래를 따라 옮겨지므로(따로 옮기면 서버가 409) 후보에서 뺀다.
  const matches = (candidatesQuery.data?.items ?? []).filter(
    (tx) => !tx.category.is_savings && !isLinkedRefund(tx) && (showLinked || !tx.expense_project_item),
  );
  const visible = matches.slice(0, MAX_VISIBLE);
  const chosen = visible.filter((tx) => selected.has(tx.id));
  const allChosen = visible.length > 0 && chosen.length === visible.length;

  const assignMutation = useMutation({
    mutationFn: assignExpenseProject,
    onSuccess: ({ updated }, { item_id }) => {
      invalidateKeys(queryClient, EXPENSE_PROJECT_RELATED_KEYS);
      setSelected(new Set());
      toast(item_id === null ? `${updated}건을 묶음에서 풀었어요.` : `${updated}건을 묶었어요.`, "success");
    },
  });

  const toggle = (id: number) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (!next.delete(id)) next.add(id);
      return next;
    });

  return (
    <Modal onClose={onClose} title="거래 묶기" size="lg">
      <div className="px-6 pt-6 overflow-y-auto space-y-3">
        <div className="grid grid-cols-2 gap-2">
          <FormInput id={`${fieldId}-from`} label="시작일" type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
          <FormInput id={`${fieldId}-to`} label="종료일" type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
        </div>
        <FormInput
          id={`${fieldId}-q`}
          label="메모·카테고리·금액 검색"
          type="search"
          value={search}
          maxLength={100}
          placeholder="예: 웨딩, 드레스"
          onChange={(e) => setSearch(e.target.value)}
        />
        <div className="flex flex-wrap items-center justify-between gap-x-4">
          <label className={`flex items-center gap-2 ${TOUCH_TARGET_MIN_HEIGHT} text-sm text-gray-700 dark:text-gray-300`}>
            <input type="checkbox" className="h-4 w-4" checked={showLinked} onChange={(e) => setShowLinked(e.target.checked)} />
            이미 묶은 거래도 보기
          </label>
          {visible.length > 0 && (
            <label className={`flex items-center gap-2 ${TOUCH_TARGET_MIN_HEIGHT} text-sm text-gray-700 dark:text-gray-300`}>
              <input
                type="checkbox"
                className="h-4 w-4"
                checked={allChosen}
                onChange={() => setSelected(allChosen ? new Set() : new Set(visible.map((tx) => tx.id)))}
              />
              보이는 {visible.length}건 모두 선택
            </label>
          )}
        </div>

        <p className="text-xs text-gray-500 dark:text-gray-400">지출에 기록한 환불은 그 지출을 따라 함께 옮겨져요.</p>

        <QueryBoundary
          query={candidatesQuery}
          compact
          errorMessage="거래를 불러오지 못했어요."
          loadingFallback={<SkeletonCard rows={4} />}
        >
          {() =>
            visible.length === 0 ? (
              <EmptyState compact title="맞는 지출이 없어요" description="기간이나 검색어를 바꿔 보세요." />
            ) : (
              <ul
                className={`divide-y divide-gray-100 dark:divide-gray-800 ${candidatesQuery.isPlaceholderData ? "opacity-60" : ""}`}
                aria-busy={candidatesQuery.isPlaceholderData}
              >
                {visible.map((tx) => (
                  <li key={tx.id}>
                    <label className={`flex items-center gap-3 py-2 ${TOUCH_TARGET_MIN_HEIGHT} cursor-pointer`}>
                      <input
                        type="checkbox"
                        className="h-4 w-4 shrink-0"
                        checked={selected.has(tx.id)}
                        onChange={() => toggle(tx.id)}
                      />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm text-gray-900 dark:text-gray-50">
                          {tx.description || tx.category.name}
                        </span>
                        <span className="block truncate text-xs text-gray-500 dark:text-gray-400">
                          {[
                            isRefund(tx) && "환불",
                            formatDate(tx.transaction_date),
                            tx.category.name,
                            tx.expense_project_item &&
                              `${tx.expense_project_item.project_name} › ${tx.expense_project_item.name}`,
                          ]
                            .filter(Boolean)
                            .join(" · ")}
                        </span>
                      </span>
                      <span className="shrink-0 text-sm font-semibold tabular-nums text-gray-900 dark:text-gray-50">
                        {isRefund(tx) && "+"}
                        {formatKrw(absAmount(tx.amount))}
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
            )
          }
        </QueryBoundary>
        {matches.length > MAX_VISIBLE && (
          <p className="text-xs text-gray-500 dark:text-gray-400">
            {matches.length}건 중 최근 {MAX_VISIBLE}건만 보여요. 기간이나 검색어로 좁혀 주세요.
          </p>
        )}

        <div className="sticky bottom-0 -mx-6 px-6 py-3 space-y-2 bg-white dark:bg-gray-900 border-t border-gray-200 dark:border-gray-700">
          <label htmlFor={`${fieldId}-target`} className={`block font-medium ${LABEL_SM}`}>
            고른 {chosen.length}건 · {netExpenseLabel(sumAmounts(chosen, (tx) => tx.amount))}
          </label>
          <div className="flex gap-2">
            <select
              id={`${fieldId}-target`}
              className={`${INPUT_SM} flex-1 min-w-0`}
              value={target}
              onChange={(e) => setTarget(e.target.value)}
            >
              <option value="">넣을 항목 선택</option>
              {project.is_active &&
                project.items.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              <option value={RELEASE}>묶음에서 풀기</option>
            </select>
            <Button
              disabled={chosen.length === 0 || target === "" || candidatesQuery.isPlaceholderData}
              loading={assignMutation.isPending}
              onClick={() =>
                assignMutation.mutate({
                  transaction_ids: chosen.map((tx) => tx.id),
                  item_id: target === RELEASE ? null : Number(target),
                })
              }
            >
              적용
            </Button>
          </div>
        </div>
      </div>
    </Modal>
  );
}
