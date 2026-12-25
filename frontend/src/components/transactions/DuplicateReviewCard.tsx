import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { deleteTransaction, dismissTransactionDuplicate, fetchTransactionDuplicates } from "@/api/transactions";
import Button from "@/components/common/Button";
import EmptyState from "@/components/common/EmptyState";
import Modal from "@/components/common/Modal";
import { STALE_TIME } from "@/constants/queryConfig";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { useConfirmDelete } from "@/hooks/useConfirmDelete";
import { useInvalidateTransactionRelated, useRestoreDeletedTransaction } from "@/hooks/useInvalidateTransactionRelated";
import { cautionCalloutClass, cautionCalloutTextClass } from "@/utils/colors";
import { formatDate, formatKrw } from "@/utils/format";
import { hasRefunds } from "@/utils/refund";
import { toast } from "@/utils/toast";
import type { DuplicateListOut, DuplicatePairOut, DuplicateReason, TransactionOut, TransactionSource } from "@/types";

const REASON_LABEL: Record<DuplicateReason, string> = {
  imported: "가져온 내역과 겹쳐요",
  recurring: "반복 거래로 자동 기록된 내역과 겹쳐요",
  both_recorded: "두 사람이 각자 적은 것 같아요",
  similar_memo: "비슷한 메모로 두 번 적혀 있어요",
};

const SOURCE_LABEL: Record<TransactionSource, string> = {
  manual: "직접 입력",
  import: "가져오기",
  recurring: "반복 거래",
};

/** 두 번 적은 것 같은 내역이 있을 때만 보이는 한 줄(가계부·가져오기 결과 아래). 누르면 쌍마다 한쪽을 지우거나 "둘 다
 * 맞아요"로 넘긴다. 보조 안내라 조회에 실패하면 아무것도 그리지 않는다. */
export default function DuplicateReviewCard() {
  const [open, setOpen] = useState(false);
  const { data } = useQuery({
    queryKey: QUERY_KEYS.transactionDuplicates,
    queryFn: () => fetchTransactionDuplicates(),
    staleTime: STALE_TIME.MEDIUM,
  });
  if (!data || (data.total === 0 && !open)) return null;
  return (
    <>
      {data.total > 0 && (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className={`w-full rounded-lg px-3 py-2 text-left text-sm ${TOUCH_TARGET_MIN_HEIGHT} ${cautionCalloutClass()} ${cautionCalloutTextClass()}`}
        >
          두 번 적은 것 같은 내역 {data.total}쌍 · 확인하기
        </button>
      )}
      {open && <DuplicateReviewModal data={data} onClose={() => setOpen(false)} />}
    </>
  );
}

/** 쌍마다 한쪽을 지우거나 넘기는 창 — 위 한 줄과 월말 정리 화면이 같이 쓴다. */
export function DuplicateReviewModal({ data, onClose }: { data: DuplicateListOut; onClose: () => void }) {
  const queryClient = useQueryClient();
  const invalidateAll = useInvalidateTransactionRelated();
  const restore = useRestoreDeletedTransaction();
  const dismiss = useMutation({
    mutationFn: dismissTransactionDuplicate,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: QUERY_KEYS.transactionDuplicates }),
  });
  const { openDelete, modal: deleteModal } = useConfirmDelete<TransactionOut>({
    remove: deleteTransaction,
    message: (tx) =>
      (hasRefunds(tx)
        ? `이 지출에 기록한 환불 ${formatKrw(tx.refunded_amount)}은 남아서 지출 합계에서 계속 빠져요(되돌리면 다시 이어져요). `
        : "") +
      `"${tx.description || tx.category.name}"(${SOURCE_LABEL[tx.source]})을 지우고 다른 한 건만 남길까요? 30일 안에는 설정 › 데이터 지키기에서 되돌릴 수 있어요.`,
    onDeleted: (id) => {
      invalidateAll();
      toast("내역을 삭제했습니다.", "success", { label: "되돌리기", onClick: () => restore.mutate(id) });
    },
  });

  return (
    <>
      <Modal onClose={onClose} title="두 번 적은 내역 찾기" size="lg">
        <div className="p-6 overflow-y-auto space-y-4">
          <p className="text-xs text-gray-500 dark:text-gray-400">
            최근 1년에서 금액이 같고 날짜가 가까운 내역이에요. 같은 돈이면 한쪽을 지우고, 따로 쓴 돈이면 "둘 다 맞아요"를 눌러
            주세요. 다시 묻지 않아요.
          </p>
          {data.pairs.length === 0 ? (
            <EmptyState compact title="다 확인했어요" description="두 번 적은 것 같은 내역이 없어요." />
          ) : (
            <ul className="space-y-3">
              {data.pairs.map((pair) => (
                <PairItem
                  key={`${pair.first.id}-${pair.second.id}`}
                  pair={pair}
                  dismissing={dismiss.isPending}
                  onDelete={openDelete}
                  onDismiss={() => dismiss.mutate({ first_id: pair.first.id, second_id: pair.second.id })}
                />
              ))}
            </ul>
          )}
          {data.total > data.pairs.length && (
            <p className="text-xs text-gray-500 dark:text-gray-400">
              전체 {data.total}쌍 중 최근 {data.pairs.length}쌍이에요. 정리하면 이어서 보여 드려요.
            </p>
          )}
        </div>
      </Modal>
      {deleteModal}
    </>
  );
}

function PairItem({
  pair,
  dismissing,
  onDelete,
  onDismiss,
}: {
  pair: DuplicatePairOut;
  dismissing: boolean;
  onDelete: (tx: TransactionOut) => void;
  onDismiss: () => void;
}) {
  return (
    <li className="rounded-lg border border-gray-200 dark:border-gray-700 p-3 space-y-2">
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-xs text-gray-500 dark:text-gray-400">{REASON_LABEL[pair.reason]}</span>
        <span className="shrink-0 text-sm font-semibold tabular-nums text-gray-900 dark:text-gray-50">
          {pair.first.type === "income" && "+"}
          {formatKrw(pair.first.amount)}
        </span>
      </div>
      {[pair.first, pair.second].map((tx) => {
        const name = tx.description || tx.category.name;
        return (
          <div key={tx.id} className="flex items-center gap-3">
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm text-gray-900 dark:text-gray-50">{name}</p>
              <p className="text-xs text-gray-500 dark:text-gray-400">
                {[
                  formatDate(tx.transaction_date),
                  tx.category.name,
                  tx.card?.name ?? tx.account?.name,
                  `${tx.user.display_name} · ${SOURCE_LABEL[tx.source]}`,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
            </div>
            <Button
              size="sm"
              variant="secondary"
              aria-label={`${name} (${SOURCE_LABEL[tx.source]}) 지우기`}
              onClick={() => onDelete(tx)}
            >
              지우기
            </Button>
          </div>
        );
      })}
      <Button size="sm" variant="secondary" className="w-full justify-center" disabled={dismissing} onClick={onDismiss}>
        둘 다 맞아요
      </Button>
    </li>
  );
}
