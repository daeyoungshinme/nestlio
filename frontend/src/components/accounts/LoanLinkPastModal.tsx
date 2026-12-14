import { useId, useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { linkPastRepayments } from "@/api/loans";
import { fetchTransactions } from "@/api/transactions";
import Button from "@/components/common/Button";
import EmptyState from "@/components/common/EmptyState";
import FormInput from "@/components/common/FormInput";
import Modal from "@/components/common/Modal";
import QueryBoundary from "@/components/common/QueryBoundary";
import SkeletonCard from "@/components/common/SkeletonCard";
import { defaultDeductionYear } from "@/components/review/cardDeductionAdvice";
import { QUERY_KEYS, TRANSACTION_RELATED_KEYS } from "@/constants/queryKeys";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { sumAmounts } from "@/utils/amount";
import { currentDateIso, currentYearMonth } from "@/utils/date";
import { formatDate, formatKrw } from "@/utils/format";
import { isRefund } from "@/utils/refund";
import { invalidateKeys } from "@/utils/queryClient";
import { toast } from "@/utils/toast";
import type { LoanOut } from "@/types";

/** 한 번에 그리는 후보 수 — ProjectAssignModal과 같은 이유. */
const MAX_VISIBLE = 200;

/** 이미 적어 둔 상환 거래를 골라 대출에 연결만 한다 — 잔액은 바뀌지 않는다(`loan_repayment_service.link_past`). 연말정산의
 * 전세대출 상환액이 이 연결을 센다. 기간은 정산할 해(1~2월이면 지난해) 1월 1일부터. 선택은 지금 보이는 목록에만 적용된다. */
export default function LoanLinkPastModal({ loan, onClose }: { loan: LoanOut; onClose: () => void }) {
  const fieldId = useId();
  const queryClient = useQueryClient();
  const [defaultFrom] = useState(() => `${defaultDeductionYear(currentYearMonth())}-01-01`);
  const [defaultTo] = useState(currentDateIso);
  const [dateFrom, setDateFrom] = useState(defaultFrom);
  const [dateTo, setDateTo] = useState(defaultTo);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<ReadonlySet<number>>(new Set());
  const q = useDebouncedValue(search.trim(), 300);

  // 날짜를 지우면 서버가 이번 달로 채우므로 기본 기간으로 되돌려 보낸다.
  const filters = { date_from: dateFrom || defaultFrom, date_to: dateTo || defaultTo, q: q || undefined };
  const candidatesQuery = useQuery({
    queryKey: QUERY_KEYS.loanLinkCandidates(filters),
    queryFn: () => fetchTransactions({ ...filters, type: "expense" }),
    placeholderData: keepPreviousData,
  });
  const matches = (candidatesQuery.data?.items ?? []).filter(
    (tx) => !tx.category.is_savings && !isRefund(tx) && tx.loan_id == null,
  );
  const visible = matches.slice(0, MAX_VISIBLE);
  const chosen = visible.filter((tx) => selected.has(tx.id));
  const allChosen = visible.length > 0 && chosen.length === visible.length;

  const linkMutation = useMutation({
    mutationFn: (ids: number[]) => linkPastRepayments(loan.id, ids),
    onSuccess: ({ updated }) => {
      invalidateKeys(queryClient, TRANSACTION_RELATED_KEYS);
      setSelected(new Set());
      toast(`${updated}건을 ${loan.name}에 연결했어요.`, "success");
    },
  });

  const toggle = (id: number) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (!next.delete(id)) next.add(id);
      return next;
    });

  return (
    <Modal onClose={onClose} title="지난 상환 연결" size="lg">
      <div className="px-6 pt-6 overflow-y-auto space-y-3">
        <p className="text-sm text-gray-700 dark:text-gray-300">
          {loan.name}을(를) 갚은 거래를 골라 주세요. 연결만 하고 대출 잔액은 바꾸지 않아요.
        </p>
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
          placeholder="예: 대출, 이자"
          onChange={(e) => setSearch(e.target.value)}
        />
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

        <QueryBoundary
          query={candidatesQuery}
          compact
          errorMessage="거래를 불러오지 못했어요."
          loadingFallback={<SkeletonCard rows={4} />}
        >
          {() =>
            visible.length === 0 ? (
              <EmptyState compact title="연결할 지출이 없어요" description="기간이나 검색어를 바꿔 보세요. 이미 연결한 거래는 나오지 않아요." />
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
                          {formatDate(tx.transaction_date)} · {tx.category.name}
                        </span>
                      </span>
                      <span className="shrink-0 text-sm font-semibold tabular-nums text-gray-900 dark:text-gray-50">
                        {formatKrw(tx.amount)}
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

        <div className="sticky bottom-0 -mx-6 px-6 py-3 flex items-center justify-between gap-3 bg-white dark:bg-gray-900 border-t border-gray-200 dark:border-gray-700">
          <p className="text-sm text-gray-700 dark:text-gray-300">
            고른 {chosen.length}건 · {formatKrw(sumAmounts(chosen, (tx) => tx.amount))}
          </p>
          <Button
            disabled={chosen.length === 0 || candidatesQuery.isPlaceholderData}
            loading={linkMutation.isPending}
            onClick={() => linkMutation.mutate(chosen.map((tx) => tx.id))}
          >
            연결
          </Button>
        </div>
      </div>
    </Modal>
  );
}
