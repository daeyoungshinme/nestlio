import { useId, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { confirmTransactionAmount, fetchEstimatedTransactions } from "@/api/transactions";
import AmountInput from "@/components/common/AmountInput";
import Button from "@/components/common/Button";
import EmptyState from "@/components/common/EmptyState";
import Modal from "@/components/common/Modal";
import { STALE_TIME } from "@/constants/queryConfig";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { useInvalidateTransactionRelated } from "@/hooks/useInvalidateTransactionRelated";
import type { TransactionOut } from "@/types";
import { NOTICE_ROW_CLASS } from "@/components/home/HomeNoticeList";
import { cautionCalloutClass, cautionCalloutTextClass, cautionTextClass } from "@/utils/colors";
import { formatDate, formatKrw, toAmountInputValue } from "@/utils/format";
import { toast } from "@/utils/toast";

/** 금액이 매번 다른 반복거래(관리비·공과금)가 예상 금액으로 적어 둔 내역이 있을 때만 보이는 한 줄(홈·가계부). 누르면
 * 실제 금액을 적는다. 보조 안내라 조회에 실패하면 아무것도 그리지 않는다. `row`면 홈 "확인할 것" 목록의 한 줄로 그린다. */
export default function EstimatedAmountCard({ row = false }: { row?: boolean }) {
  const [open, setOpen] = useState(false);
  const { data } = useQuery({
    queryKey: QUERY_KEYS.estimatedTransactions,
    queryFn: fetchEstimatedTransactions,
    staleTime: STALE_TIME.MEDIUM,
  });
  if (!data || (data.length === 0 && !open)) return null;
  return (
    <>
      {data.length > 0 && (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className={
            row
              ? `${NOTICE_ROW_CLASS} text-sm font-medium ${cautionTextClass()}`
              : `w-full rounded-lg px-3 py-2 text-left text-sm ${TOUCH_TARGET_MIN_HEIGHT} ${cautionCalloutClass()} ${cautionCalloutTextClass()}`
          }
        >
          금액을 확인할 내역 {data.length}건 · {data[0].description || data[0].category.name}
          {data.length > 1 && " 등"}
        </button>
      )}
      {open && <EstimatedAmountModal data={data} onClose={() => setOpen(false)} />}
    </>
  );
}

/** 예상 금액으로 적힌 내역의 실제 금액을 적는 창 — 위 한 줄과 월말 정리 화면이 같이 쓴다. */
export function EstimatedAmountModal({ data, onClose }: { data: TransactionOut[]; onClose: () => void }) {
  return (
    <Modal onClose={onClose} title="실제 금액 적기">
      <div className="space-y-4 overflow-y-auto p-6">
        <p className="text-xs text-gray-500 dark:text-gray-400">
          예상 금액으로 기록된 내역이에요. 실제로 나간 금액을 적어 주세요. 금액이 맞으면 그대로 저장하면 돼요.
        </p>
        {data.length === 0 ? (
          <EmptyState compact title="다 확인했어요" description="금액을 확인할 내역이 없어요." />
        ) : (
          <ul className="space-y-3">
            {data.map((tx) => (
              <EstimatedItem key={tx.id} tx={tx} />
            ))}
          </ul>
        )}
      </div>
    </Modal>
  );
}

function EstimatedItem({ tx }: { tx: TransactionOut }) {
  const id = useId();
  const invalidateAll = useInvalidateTransactionRelated();
  const [amount, setAmount] = useState(toAmountInputValue(tx.amount));
  const name = tx.description || tx.category.name;
  const mutation = useMutation({
    mutationFn: () => confirmTransactionAmount(tx.id, { amount }),
    onSuccess: (saved) => {
      invalidateAll();
      toast(`${name} 금액을 ${formatKrw(saved.amount)}으로 적었어요.`, "success");
    },
    // 배우자가 먼저 적었거나(409) 지웠다(404) — 낡은 목록을 다시 받는다. 문구는 전역 토스트가 띄운다.
    onError: () => invalidateAll(),
  });
  return (
    <li className="rounded-lg border border-gray-200 p-3 dark:border-gray-700">
      <form
        className="space-y-2"
        onSubmit={(e) => {
          e.preventDefault();
          mutation.mutate();
        }}
      >
        <AmountInput id={id} label={`${name} · ${formatDate(tx.transaction_date)}`} value={amount} onChange={setAmount} required />
        <Button
          type="submit"
          size="sm"
          aria-label={`${name} 금액 저장`}
          loading={mutation.isPending}
          disabled={amount === ""}
          className="w-full justify-center"
        >
          저장
        </Button>
      </form>
    </li>
  );
}
