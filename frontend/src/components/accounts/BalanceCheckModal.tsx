import { useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { reconcileBalances } from "@/api/accounts";
import AmountInput from "@/components/common/AmountInput";
import Button from "@/components/common/Button";
import Modal from "@/components/common/Modal";
import { ASSET_RELATED_KEYS } from "@/constants/queryKeys";
import { balanceDiff, lastCheckLabel } from "@/utils/balanceCheck";
import { cautionTextClass } from "@/utils/colors";
import { formatKrw, toAmountInputValue } from "@/utils/format";
import { invalidateKeys } from "@/utils/queryClient";
import { toast } from "@/utils/toast";
import type { BalanceCheckOut } from "@/types";

interface Props {
  rows: BalanceCheckOut[];
  today: string;
  onClose: () => void;
}

/** 은행 앱을 보며 여러 통장의 실제 잔액을 한 번에 적는다. 비워 둔 통장은 그대로 둔다. */
export default function BalanceCheckModal({ rows, today, onClose }: Props) {
  const queryClient = useQueryClient();
  const [actuals, setActuals] = useState<Record<number, string>>({});
  const items = rows
    .filter((row) => balanceDiff(actuals[row.account_id] ?? "", row.balance) !== null)
    .map((row) => ({ account_id: row.account_id, actual_balance: actuals[row.account_id] }));

  const mutation = useMutation({
    mutationFn: reconcileBalances,
    onSuccess: () => {
      invalidateKeys(queryClient, ASSET_RELATED_KEYS);
      toast(`통장 ${items.length}개의 잔액을 맞췄습니다.`, "success");
      onClose();
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (items.length > 0) mutation.mutate({ items });
  };

  return (
    <Modal onClose={onClose} title="잔액 맞추기" closeOnBackdrop={items.length === 0}>
      <form onSubmit={handleSubmit} className="p-4 overflow-y-auto space-y-4">
        <p className="text-xs text-gray-500 dark:text-gray-400">
          은행 앱에 보이는 지금 잔액을 적어 주세요. 비워 둔 통장은 그대로 둬요. 내일 이후로 미리 적은 내역은 그날 따로 반영돼요.
        </p>
        <ul className="space-y-4">
          {rows.map((row) => {
            const actual = actuals[row.account_id] ?? "";
            const diff = balanceDiff(actual, row.balance);
            const set = (value: string) => setActuals((prev) => ({ ...prev, [row.account_id]: value }));
            return (
              <li key={row.account_id}>
                <div className="flex items-center justify-between gap-2 text-xs text-gray-500 dark:text-gray-400">
                  <span>
                    앱 잔액 {formatKrw(row.balance)} · {lastCheckLabel(row.checked_at, today)}
                  </span>
                  <Button
                    size="sm"
                    variant="outline"
                    aria-label={`${row.account_name} 앱 잔액과 같아요`}
                    onClick={() => set(toAmountInputValue(row.balance))}
                  >
                    같아요
                  </Button>
                </div>
                <AmountInput label={row.account_name} value={actual} onChange={set} className="w-full" allowNegative />
                {diff !== null && diff !== 0 && (
                  <p className={`text-xs ${cautionTextClass()}`}>
                    앱보다 {formatKrw(Math.abs(diff))} {diff < 0 ? "적어요. 빠뜨린 지출이" : "많아요. 빠뜨린 수입이"} 있는지 먼저 봐
                    주세요.
                  </p>
                )}
              </li>
            );
          })}
        </ul>
        <Button type="submit" className="w-full" disabled={items.length === 0} loading={mutation.isPending}>
          {items.length > 0 ? `${items.length}개 맞추기` : "맞추기"}
        </Button>
      </form>
    </Modal>
  );
}
