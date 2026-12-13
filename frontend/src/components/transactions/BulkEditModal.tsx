import { useId, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { bulkEditTransactions } from "@/api/transactions";
import Button from "@/components/common/Button";
import EmptyState from "@/components/common/EmptyState";
import Modal from "@/components/common/Modal";
import {
  ACCOUNT_PREFIX,
  bulkEditCandidates,
  bulkEditChanges,
  EMPTY_BULK_EDIT,
  type BulkEditValues,
} from "@/components/transactions/bulkEdit";
import { CARD_PREFIX } from "@/components/transactions/transactionPayment";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import { TRANSACTION_RELATED_KEYS } from "@/constants/queryKeys";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { useAccounts, useCards } from "@/hooks/useReferenceData";
import { SHARED_OWNER_FILTER } from "@/types/ledgerFilters";
import type { CategoryOut, TransactionOut, UserOut } from "@/types";
import { formatDate, formatKrw } from "@/utils/format";
import { meFirst, personLabel } from "@/utils/ownerSpending";
import { invalidateKeys } from "@/utils/queryClient";
import { absAmount, amountSign, isRefund } from "@/utils/refund";
import { toast } from "@/utils/toast";

/** 한 번에 그리는 거래 수 — 다 그리면 휴대폰에서 버벅인다(서버 상한 500보다 작다). */
const MAX_VISIBLE = 200;

const CATEGORY_KINDS = [
  { kind: "expense", label: "지출" },
  { kind: "income", label: "수입" },
] as const;

interface Props {
  /** 가계부에서 지금 보이는(필터·검색이 걸린) 거래 — 저장하면 새로 받은 목록으로 바뀐다. */
  transactions: TransactionOut[];
  categories: CategoryOut[];
  users?: UserOut[];
  meId?: string;
  onClose: () => void;
}

/** 가계부 목록의 거래 여러 건에 같은 카테고리·쓴 사람·결제를 한꺼번에 적는다. 고른 값으로 바꿀 수 없거나 이미 그 값인 거래는
 * 목록에서 빠지고, 선택은 지금 보이는 거래에만 적용된다. */
export default function BulkEditModal({ transactions, categories, users, meId, onClose }: Props) {
  const fieldId = useId();
  const queryClient = useQueryClient();
  const { data: cardRows } = useCards();
  const { data: accounts } = useAccounts();
  const [values, setValues] = useState<BulkEditValues>(EMPTY_BULK_EDIT);
  const [selected, setSelected] = useState<ReadonlySet<number>>(new Set());

  const changes = bulkEditChanges(values);
  const picked = Object.keys(changes).length > 0;
  const matches = bulkEditCandidates(
    transactions,
    changes,
    categories.find((c) => c.id === changes.category_id),
  );
  const visible = matches.slice(0, MAX_VISIBLE);
  const chosen = visible.filter((tx) => selected.has(tx.id));
  const allChosen = visible.length > 0 && chosen.length === visible.length;

  const mutation = useMutation({
    mutationFn: bulkEditTransactions,
    onSuccess: ({ updated }) => {
      invalidateKeys(queryClient, TRANSACTION_RELATED_KEYS);
      setSelected(new Set());
      toast(`${updated}건을 고쳤어요.`, "success");
    },
  });

  const change = (patch: Partial<BulkEditValues>) => setValues((prev) => ({ ...prev, ...patch }));
  const toggle = (id: number) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (!next.delete(id)) next.add(id);
      return next;
    });

  const labelClass = `block mb-1 font-medium ${LABEL_SM}`;
  const selectClass = `${INPUT_SM} w-full`;

  return (
    <Modal onClose={onClose} title="한꺼번에 고치기" size="lg">
      <div className="px-6 pt-6 overflow-y-auto space-y-3">
        <p className="text-xs text-gray-500 dark:text-gray-400">
          가계부에서 지금 보고 있는 내역이에요. 바꿀 항목만 고르면 나머지는 그대로예요. 지출에 기록한 환불은 그 지출을 따라 함께
          바뀌어요.
        </p>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div>
            <label htmlFor={`${fieldId}-category`} className={labelClass}>카테고리</label>
            <select
              id={`${fieldId}-category`}
              className={selectClass}
              value={values.category}
              onChange={(e) => change({ category: e.target.value })}
            >
              <option value="">그대로 두기</option>
              {CATEGORY_KINDS.map(({ kind, label }) => (
                <optgroup key={kind} label={label}>
                  {categories
                    .filter((c) => c.kind === kind && c.is_active)
                    .map((c) => (
                      <option key={c.id} value={c.id}>{c.name}</option>
                    ))}
                </optgroup>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor={`${fieldId}-owner`} className={labelClass}>누가 썼나</label>
            <select
              id={`${fieldId}-owner`}
              className={selectClass}
              value={values.owner}
              onChange={(e) => change({ owner: e.target.value })}
            >
              <option value="">그대로 두기</option>
              {meFirst(users ?? [], meId).map((u) => (
                <option key={u.id} value={u.id}>{personLabel(u, meId)}</option>
              ))}
              <option value={SHARED_OWNER_FILTER}>공통</option>
            </select>
          </div>
          <div>
            <label htmlFor={`${fieldId}-payment`} className={labelClass}>결제</label>
            <select
              id={`${fieldId}-payment`}
              className={selectClass}
              value={values.payment}
              onChange={(e) => change({ payment: e.target.value })}
            >
              <option value="">그대로 두기</option>
              {(cardRows ?? []).length > 0 && (
                <optgroup label="카드">
                  {cardRows?.map(({ card }) => (
                    <option key={card.id} value={`${CARD_PREFIX}${card.id}`}>{card.name}</option>
                  ))}
                </optgroup>
              )}
              {(accounts ?? []).length > 0 && (
                <optgroup label="계좌에서 바로">
                  {accounts?.map(({ account }) => (
                    <option key={account.id} value={`${ACCOUNT_PREFIX}${account.id}`}>{account.name}</option>
                  ))}
                </optgroup>
              )}
            </select>
          </div>
        </div>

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

        {visible.length === 0 ? (
          <EmptyState
            compact
            title={picked ? "더 바꿀 내역이 없어요" : "고칠 내역이 없어요"}
            description="이미 그 값이거나 그렇게 바꿀 수 없는 내역은 빠져요."
          />
        ) : (
          <ul className="divide-y divide-gray-100 dark:divide-gray-800">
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
                        ownerLabel(tx, users, meId),
                        tx.card?.name ?? tx.account?.name,
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </span>
                  </span>
                  <span className="shrink-0 text-sm font-semibold tabular-nums text-gray-900 dark:text-gray-50">
                    {amountSign(tx) === "+" && "+"}
                    {formatKrw(absAmount(tx.amount))}
                  </span>
                </label>
              </li>
            ))}
          </ul>
        )}
        {matches.length > MAX_VISIBLE && (
          <p className="text-xs text-gray-500 dark:text-gray-400">
            {matches.length}건 중 최근 {MAX_VISIBLE}건만 보여요. 나머지는 저장한 뒤 이어서 보이거나, 가계부 필터로 좁힐 수 있어요.
          </p>
        )}

        <div className="sticky bottom-0 -mx-6 px-6 py-3 flex items-center justify-between gap-3 bg-white dark:bg-gray-900 border-t border-gray-200 dark:border-gray-700">
          <span className="text-sm text-gray-700 dark:text-gray-300">
            {picked ? `고른 ${chosen.length}건` : "바꿀 항목을 먼저 골라 주세요"}
          </span>
          <Button
            disabled={chosen.length === 0 || !picked}
            loading={mutation.isPending}
            onClick={() => mutation.mutate({ transaction_ids: chosen.map((tx) => tx.id), ...changes })}
          >
            {chosen.length}건 고치기
          </Button>
        </div>
      </div>
    </Modal>
  );
}

function ownerLabel(tx: TransactionOut, users: UserOut[] | undefined, meId: string | undefined): string | undefined {
  if (tx.owner_user_id === null) return "공통";
  const owner = users?.find((u) => u.id === tx.owner_user_id);
  return owner && personLabel(owner, meId);
}
