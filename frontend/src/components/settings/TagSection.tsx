import { useId, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import Button from "@/components/common/Button";
import CappedList from "@/components/common/CappedList";
import ConfirmModal from "@/components/common/ConfirmModal";
import FormInput from "@/components/common/FormInput";
import Modal from "@/components/common/Modal";
import QueryBoundary from "@/components/common/QueryBoundary";
import SegmentedControl from "@/components/common/SegmentedControl";
import SkeletonCard from "@/components/common/SkeletonCard";
import TagAssignModal from "@/components/settings/TagAssignModal";
import { SettingsSectionCard } from "@/components/settings/shared";
import { deleteTag, fetchTagSummary, mergeTag, renameTag } from "@/api/tags";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { ledgerTagLink } from "@/constants/routes";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { useTags } from "@/hooks/useReferenceData";
import { currentDateIso } from "@/utils/date";
import { formatKrwCompact } from "@/utils/format";
import { invalidateKeys } from "@/utils/queryClient";
import { netExpenseCompactLabel } from "@/utils/refund";
import { normalizeTagName, TAG_NAME_MAX } from "@/utils/tags";
import { toast } from "@/utils/toast";
import type { TagListItemOut, TagSummaryOut } from "@/types";

type Period = "month" | "year" | "all";

const PERIOD_OPTIONS: { value: Period; label: string }[] = [
  { value: "month", label: "이번 달" },
  { value: "year", label: "올해" },
  { value: "all", label: "전체" },
];

function periodParams(period: Period, today = currentDateIso()): { date_from?: string; date_to?: string } {
  if (period === "month") return { date_from: `${today.slice(0, 7)}-01`, date_to: today };
  if (period === "year") return { date_from: `${today.slice(0, 4)}-01-01`, date_to: today };
  return {};
}

/** 태그 관리 — 기간별 태그 합계와 이름 바꾸기·합치기·삭제, 지난 거래에 한꺼번에 붙이기·떼기(`TagAssignModal`). 태그는
 * 거래에 붙일 때 생기므로 따로 만들기는 없다. 이름·연결이 바뀌면 거래 행도 태그 이름을 싣고 있어 거래 목록까지 다시 받는다. */
const TAGS_VISIBLE = 10;

export default function TagSection() {
  const tagsQuery = useTags();
  const [period, setPeriod] = useState<Period>("month");
  const params = periodParams(period);
  const summaryQuery = useQuery({ queryKey: QUERY_KEYS.tagSummary(params), queryFn: () => fetchTagSummary(params) });
  const [editing, setEditing] = useState<TagListItemOut | null>(null);
  // 일괄 붙이기 모달에 미리 채울 태그 이름("" = 새로 적기), null이면 닫힘
  const [assigning, setAssigning] = useState<string | null>(null);

  return (
    <SettingsSectionCard title="태그">
      <p className="text-xs text-gray-500 dark:text-gray-400">
        여행·병원처럼 카테고리를 가로지르는 지출을 묶어 봐요. 거래를 적을 때 태그 칸에 이름을 넣으면 생기고, 어디에도 안
        붙은 태그는 다음 날 저절로 정리돼요.
      </p>
      <Button size="sm" variant="secondary" onClick={() => setAssigning("")}>
        지난 거래에 태그 붙이기
      </Button>
      <QueryBoundary query={tagsQuery} compact loadingFallback={<SkeletonCard bare rows={2} />}>
        {(tags) =>
          tags.length === 0 ? (
            <p className="text-xs text-gray-500 dark:text-gray-400">아직 태그가 없어요.</p>
          ) : (
            <div className="space-y-2">
              <SegmentedControl size="sm" ariaLabel="합계 기간" options={PERIOD_OPTIONS} value={period} onChange={setPeriod} />
              <TagList tags={tags} summary={summaryQuery.data} summaryFailed={summaryQuery.isError} onEdit={setEditing} />
            </div>
          )
        }
      </QueryBoundary>
      {editing && (
        <TagEditModal
          tag={editing}
          others={(tagsQuery.data ?? []).filter((t) => t.id !== editing.id)}
          onClose={() => setEditing(null)}
          onAssign={() => {
            setEditing(null);
            setAssigning(editing.name);
          }}
        />
      )}
      {assigning !== null && <TagAssignModal initialName={assigning} onClose={() => setAssigning(null)} />}
    </SettingsSectionCard>
  );
}

/** 그 기간에 쓴 태그를 지출 큰 순으로 먼저, 나머지는 이름순. 합계를 아직 못 받았으면 금액 자리만 비운다. */
function TagList({
  tags,
  summary,
  summaryFailed,
  onEdit,
}: {
  tags: TagListItemOut[];
  summary: TagSummaryOut[] | undefined;
  summaryFailed: boolean;
  onEdit: (tag: TagListItemOut) => void;
}) {
  const rows = useMemo(() => {
    const byId = new Map((summary ?? []).map((s, i) => [s.id, { s, rank: i }]));
    return tags
      .map((tag) => ({ tag, sum: byId.get(tag.id) }))
      .sort((a, b) => (a.sum?.rank ?? Infinity) - (b.sum?.rank ?? Infinity) || a.tag.name.localeCompare(b.tag.name));
  }, [tags, summary]);

  return (
    <>
      {summaryFailed && <p className="text-xs text-gray-500 dark:text-gray-400">기간 합계를 불러오지 못했어요.</p>}
      {/* 많이 쓴 태그가 먼저라 앞 몇 개면 충분하다 — 태그는 쓸수록 늘어 목록이 끝없이 길어진다. */}
      <CappedList items={rows} limit={TAGS_VISIBLE} unit="개">
        {(visible) => (
      <ul className="divide-y divide-gray-100 dark:divide-gray-800">
        {visible.map(({ tag, sum }) => (
          <li key={tag.id}>
            <button
              type="button"
              onClick={() => onEdit(tag)}
              className={`w-full flex items-center justify-between gap-3 py-2 text-left ${TOUCH_TARGET_MIN_HEIGHT}`}
            >
              <span className="min-w-0">
                <span className="block text-sm font-medium text-gray-900 dark:text-gray-50 truncate">#{tag.name}</span>
                <span className="block text-xs text-gray-500 dark:text-gray-400">{usageLabel(tag)}</span>
              </span>
              <span className="flex items-center gap-1 shrink-0 text-right">
                {sum && <TagAmounts sum={sum.s} />}
                <ChevronRight size={16} className="text-gray-400" aria-hidden="true" />
              </span>
            </button>
          </li>
        ))}
      </ul>
        )}
      </CappedList>
    </>
  );
}

/** "전체 3건 · 반복거래 1개" — 반복거래에만 붙은 태그가 "0건"으로만 보이지 않게. */
function usageLabel(tag: TagListItemOut): string {
  const parts = [`전체 ${tag.transaction_count}건`];
  if (tag.recurring_count > 0) parts.push(`반복거래 ${tag.recurring_count}개`);
  return parts.join(" · ");
}

/** 확인 문구의 "거래·반복거래" — 반복거래가 없으면 거래만. */
function linkedLabel(tag: TagListItemOut): string {
  return tag.recurring_count > 0 ? "거래·반복거래" : "거래";
}

function TagAmounts({ sum }: { sum: TagSummaryOut }) {
  const extra = [
    Number(sum.savings) !== 0 ? `저축 ${formatKrwCompact(Number(sum.savings))}` : null,
    Number(sum.income) !== 0 ? `수입 ${formatKrwCompact(Number(sum.income))}` : null,
  ].filter(Boolean);
  return (
    <span>
      <span className="block text-sm font-semibold tabular-nums text-gray-900 dark:text-gray-50">
        {netExpenseCompactLabel(sum.expense)}
      </span>
      <span className="block text-xs text-gray-500 dark:text-gray-400">
        {[`${sum.transaction_count}건`, ...extra].join(" · ")}
      </span>
    </span>
  );
}

/** 한 태그의 거래 보기·이름 바꾸기·합치기·삭제. */
function TagEditModal({
  tag,
  others,
  onClose,
  onAssign,
}: {
  tag: TagListItemOut;
  others: TagListItemOut[];
  onClose: () => void;
  /** 이 태그로 일괄 붙이기·떼기 모달을 연다 */
  onAssign: () => void;
}) {
  const queryClient = useQueryClient();
  const fieldId = useId();
  const [name, setName] = useState(tag.name);
  const [mergeTarget, setMergeTarget] = useState<number | "">("");
  const [confirm, setConfirm] = useState<"merge" | "delete" | null>(null);
  // 태그 이름은 거래·반복거래 행에도 실려 있다 — 목록·합계와 함께 다시 받는다. 반복거래를 빼면 옛 이름이 남은
  // 수정 폼이 저장하며 지운 태그를 되살린다.
  const done = (message: string) => {
    invalidateKeys(queryClient, [QUERY_KEYS.tags, QUERY_KEYS.transactionsAll, QUERY_KEYS.recurring]);
    toast(message, "success");
    onClose();
  };

  const rename = useMutation({ mutationFn: () => renameTag(tag.id, name), onSuccess: () => done("태그 이름을 바꿨어요.") });
  const merge = useMutation({
    mutationFn: (targetId: number) => mergeTag(tag.id, targetId),
    onSuccess: (target) => done(`#${target.name}(으)로 합쳤어요.`),
  });
  const remove = useMutation({ mutationFn: () => deleteTag(tag.id), onSuccess: () => done("태그를 지웠어요.") });
  const target = others.find((t) => t.id === mergeTarget);
  const cleanName = normalizeTagName(name);

  return (
    <Modal onClose={onClose} title={`#${tag.name}`}>
      <div className="p-5 space-y-4 overflow-y-auto">
        <Link to={ledgerTagLink(tag)} className={`inline-flex items-center gap-1 text-sm font-medium text-primary-600 dark:text-primary-400 ${TOUCH_TARGET_MIN_HEIGHT}`}>
          이 태그 거래 보기 ({tag.transaction_count}건)
          <ChevronRight size={14} aria-hidden="true" />
        </Link>
        <Button size="sm" variant="secondary" onClick={onAssign}>
          거래 골라 붙이기·떼기
        </Button>

        <form
          className="flex items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            rename.mutate();
          }}
        >
          <div className="flex-1">
            <FormInput label="이름" value={name} maxLength={TAG_NAME_MAX} onChange={(e) => setName(e.target.value)} />
          </div>
          <Button type="submit" size="sm" loading={rename.isPending} disabled={!cleanName || cleanName === tag.name}>
            이름 바꾸기
          </Button>
        </form>

        {others.length > 0 && (
          <div>
            <label htmlFor={`${fieldId}-merge`} className={`block mb-1 font-medium ${LABEL_SM}`}>
              다른 태그로 합치기
            </label>
            <div className="flex items-center gap-2">
              <select
                id={`${fieldId}-merge`}
                className={`${INPUT_SM} flex-1`}
                value={mergeTarget}
                onChange={(e) => setMergeTarget(e.target.value ? Number(e.target.value) : "")}
              >
                <option value="">태그 고르기</option>
                {others.map((t) => (
                  <option key={t.id} value={t.id}>
                    #{t.name}
                  </option>
                ))}
              </select>
              <Button size="sm" variant="secondary" disabled={!target} onClick={() => setConfirm("merge")}>
                합치기
              </Button>
            </div>
          </div>
        )}

        <div className="border-t border-gray-100 dark:border-gray-800 pt-3">
          <Button variant="danger" size="sm" onClick={() => setConfirm("delete")}>
            태그 삭제
          </Button>
        </div>
      </div>

      {confirm === "merge" && target && (
        <ConfirmModal
          message={`#${tag.name} 태그를 #${target.name}(으)로 합칠까요? #${tag.name}이 붙은 ${linkedLabel(tag)}에 #${target.name}이 붙고 #${tag.name}은 사라져요.`}
          confirmLabel="합치기"
          loading={merge.isPending}
          onConfirm={() => merge.mutate(target.id)}
          onCancel={() => setConfirm(null)}
        />
      )}
      {confirm === "delete" && (
        <ConfirmModal
          danger
          message={`#${tag.name} 태그를 지울까요? 거래 ${tag.transaction_count}건${
            tag.recurring_count > 0 ? `·반복거래 ${tag.recurring_count}개` : ""
          }는 그대로 두고 태그만 떼요.`}
          confirmLabel="삭제"
          loading={remove.isPending}
          onConfirm={() => remove.mutate()}
          onCancel={() => setConfirm(null)}
        />
      )}
    </Modal>
  );
}
