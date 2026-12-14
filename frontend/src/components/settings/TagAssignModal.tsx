import { useId, useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { assignTag } from "@/api/tags";
import { fetchTransactions } from "@/api/transactions";
import Button from "@/components/common/Button";
import EmptyState from "@/components/common/EmptyState";
import FormInput from "@/components/common/FormInput";
import Modal from "@/components/common/Modal";
import QueryBoundary from "@/components/common/QueryBoundary";
import SegmentedControl from "@/components/common/SegmentedControl";
import SkeletonCard from "@/components/common/SkeletonCard";
import { QUERY_KEYS, TRANSACTION_RELATED_KEYS } from "@/constants/queryKeys";
import { TOUCH_TARGET_COMPACT_MOBILE_ONLY, TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { useTags } from "@/hooks/useReferenceData";
import { currentDateIso, shiftDateIso } from "@/utils/date";
import { formatDate, formatKrw } from "@/utils/format";
import { invalidateKeys } from "@/utils/queryClient";
import { absAmount, isLinkedRefund, isRefund } from "@/utils/refund";
import { matchingTags, normalizeTagName, sameTagName, TAG_NAME_MAX } from "@/utils/tags";
import { toast } from "@/utils/toast";
import type { TransactionOut } from "@/types";

/** 한 번에 그리는 후보 수 — 1년치를 다 그리면 휴대폰에서 버벅인다. 넘치면 검색어·기간으로 좁히게 안내한다. */
const MAX_VISIBLE = 200;

type Action = "add" | "remove";

const ACTION_OPTIONS: { value: Action; label: string }[] = [
  { value: "add", label: "붙이기" },
  { value: "remove", label: "떼기" },
];

/** 지난 거래 여러 건에 태그 하나를 한꺼번에 붙이거나 뗀다(지출 묶음 "거래 묶기"와 같은 모양). 붙이기는 그 태그가 없는
 * 거래만, 떼기는 붙은 거래만 후보로 보이고, 선택은 지금 보이는 목록에만 적용된다 — 검색을 바꿔 안 보이게 된 거래가
 * 모르는 사이에 바뀌지 않게. 원 거래가 남은 환불은 원 거래를 따라가므로(따로 바꾸면 서버가 409) 후보에서 뺀다. */
export default function TagAssignModal({ initialName = "", onClose }: { initialName?: string; onClose: () => void }) {
  const fieldId = useId();
  const queryClient = useQueryClient();
  const { data: tags } = useTags();
  const [name, setName] = useState(initialName);
  const [action, setAction] = useState<Action>("add");
  const [defaultFrom] = useState(() => shiftDateIso(currentDateIso(), -365));
  const [defaultTo] = useState(currentDateIso);
  const [dateFrom, setDateFrom] = useState(defaultFrom);
  const [dateTo, setDateTo] = useState(defaultTo);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<ReadonlySet<number>>(new Set());
  const q = useDebouncedValue(search.trim(), 300);
  const cleanName = normalizeTagName(name).slice(0, TAG_NAME_MAX).trim();
  const suggestions =
    name.trim() && !tags?.some((t) => sameTagName(t.name, name))
      ? matchingTags(tags?.map((t) => t.name) ?? [], name, [])
      : [];

  // 날짜를 지우면 서버가 이번 달로 채우므로 기본 기간으로 되돌려 보낸다.
  const filters = { date_from: dateFrom || defaultFrom, date_to: dateTo || defaultTo, q: q || undefined };
  const candidatesQuery = useQuery({
    queryKey: QUERY_KEYS.tagAssignCandidates(filters),
    queryFn: () => fetchTransactions(filters),
    placeholderData: keepPreviousData,
  });

  const hasTag = (tx: TransactionOut) => Boolean(cleanName) && (tx.tags ?? []).some((t) => sameTagName(t.name, cleanName));
  const matches = (candidatesQuery.data?.items ?? []).filter(
    (tx) => !isLinkedRefund(tx) && (action === "add" ? !hasTag(tx) : hasTag(tx)),
  );
  const visible = matches.slice(0, MAX_VISIBLE);
  const chosen = visible.filter((tx) => selected.has(tx.id));
  const allChosen = visible.length > 0 && chosen.length === visible.length;

  const assignMutation = useMutation({
    mutationFn: assignTag,
    onSuccess: ({ updated, tag }, { action: done }) => {
      // 거래 행·태그 목록·합계(후보 목록은 tags 하위라 함께)가 바뀐다
      invalidateKeys(queryClient, TRANSACTION_RELATED_KEYS);
      setSelected(new Set());
      toast(done === "add" ? `${updated}건에 #${tag.name}을(를) 붙였어요.` : `${updated}건에서 #${tag.name}을(를) 뗐어요.`, "success");
    },
  });

  const toggle = (id: number) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (!next.delete(id)) next.add(id);
      return next;
    });

  return (
    <Modal onClose={onClose} title="거래에 태그 붙이기" size="lg">
      <div className="px-6 pt-6 overflow-y-auto space-y-3">
        <SegmentedControl
          size="sm"
          ariaLabel="붙이기·떼기"
          options={ACTION_OPTIONS}
          value={action}
          onChange={(next) => {
            setAction(next);
            setSelected(new Set());
          }}
        />
        <div>
          <FormInput
            id={`${fieldId}-name`}
            label="태그"
            value={name}
            maxLength={TAG_NAME_MAX + 1 /* 앞의 # 한 글자 */}
            placeholder="예: 제주여행"
            onChange={(e) => {
              setName(e.target.value);
              setSelected(new Set());
            }}
          />
          {suggestions.length > 0 && (
            <div className="flex flex-wrap gap-1.5 mt-1.5" role="group" aria-label="기존 태그">
              {suggestions.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => {
                    setName(s);
                    setSelected(new Set());
                  }}
                  className={`px-3 rounded-full text-xs border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-800 sm:py-1.5 ${TOUCH_TARGET_COMPACT_MOBILE_ONLY}`}
                >
                  #{s}
                </button>
              ))}
            </div>
          )}
        </div>
        <div className="grid grid-cols-2 gap-2">
          <FormInput id={`${fieldId}-from`} label="시작일" type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
          <FormInput id={`${fieldId}-to`} label="종료일" type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
        </div>
        <FormInput
          id={`${fieldId}-q`}
          label="메모·카테고리·태그·금액 검색"
          type="search"
          value={search}
          maxLength={100}
          placeholder="예: 제주, 항공"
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

        <p className="text-xs text-gray-500 dark:text-gray-400">
          {action === "add" ? "이 태그가 아직 없는 거래만 보여요." : "이 태그가 붙은 거래만 보여요."} 지출에 기록한 환불은
          그 지출을 따라 함께 바뀌어요.
        </p>

        <QueryBoundary
          query={candidatesQuery}
          compact
          errorMessage="거래를 불러오지 못했어요."
          loadingFallback={<SkeletonCard rows={4} />}
        >
          {() =>
            visible.length === 0 ? (
              <EmptyState compact title="맞는 거래가 없어요" description="기간이나 검색어를 바꿔 보세요." />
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
                            tx.tags?.length ? tx.tags.map((t) => `#${t.name}`).join(" ") : null,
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

        <div className="sticky bottom-0 -mx-6 px-6 py-3 flex items-center justify-between gap-3 bg-white dark:bg-gray-900 border-t border-gray-200 dark:border-gray-700">
          <span className="text-sm text-gray-700 dark:text-gray-300">
            고른 {chosen.length}건{cleanName && ` · #${cleanName}`}
          </span>
          <Button
            disabled={chosen.length === 0 || !cleanName || candidatesQuery.isPlaceholderData}
            loading={assignMutation.isPending}
            onClick={() => assignMutation.mutate({ transaction_ids: chosen.map((tx) => tx.id), name: cleanName, action })}
          >
            {action === "add" ? `${chosen.length}건에 붙이기` : `${chosen.length}건에서 떼기`}
          </Button>
        </div>
      </div>
    </Modal>
  );
}
