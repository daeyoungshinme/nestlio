import { useState } from "react";
import { Repeat } from "lucide-react";
import Button from "@/components/common/Button";
import ConfirmModal from "@/components/common/ConfirmModal";
import { useRecurringMutations } from "@/hooks/useRecurringMutations";
import { recurringAccentIconClass, transactionAmountTextColor } from "@/utils/colors";
import { formatKrw } from "@/utils/format";
import { toast } from "@/utils/toast";
import type { RecurringOut } from "@/types";

/** `date`에 예정된 반복 거래 카드 목록 — 일정 목록(`ScheduleEventList`)과 가계부 날짜 상세(`LedgerDayDetail`)가 공유한다.
 * "건너뛰기"는 이 회차만 거래 없이 넘긴다(다른 방법으로 냈거나 이번엔 안 나갈 때). 다음 기한 회차에만 보인다 — 서버는
 * 다음 기한만 건너뛸 수 있고, 화면이 본 회차와 다음 기한이 다르면 409로 막아 두 회차를 건너뛰지 않는다. */
export default function RecurringDueCards({ recurringDue, date }: { recurringDue: RecurringOut[]; date: string }) {
  const [skipTarget, setSkipTarget] = useState<RecurringOut | null>(null);
  const { skipMutation } = useRecurringMutations({
    onSkipSuccess: (item) => {
      setSkipTarget(null);
      toast(
        item.is_active
          ? `이번 회차를 건너뛰었어요. 다음 예정일은 ${item.next_due_date}이에요.`
          : "마지막 회차를 건너뛰어 반복 내역이 끝났어요.",
        "success",
      );
    },
  });
  if (recurringDue.length === 0) return null;
  return (
    <div className="space-y-2">
      {recurringDue.map((recurring) => (
        <div key={recurring.id} className="card flex items-center justify-between gap-3">
          <div className="min-w-0 flex items-center gap-2">
            <Repeat size={14} className={`shrink-0 ${recurringAccentIconClass()}`} aria-hidden="true" />
            <div className="min-w-0">
              <p className="text-sm font-medium text-gray-900 dark:text-gray-50 truncate">{recurring.name}</p>
              <p className="text-xs text-gray-500 dark:text-gray-400">반복 내역 예정 · {date}{recurring.amount_varies && " · 예상 금액"}</p>
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <span className={`text-sm font-semibold tabular-nums ${transactionAmountTextColor(recurring.type)}`}>
              {recurring.type === "income" ? "+" : "-"}
              {formatKrw(recurring.amount)}
            </span>
            {recurring.next_due_date === date && (
              <Button
                size="sm"
                variant="secondary"
                aria-label={`${recurring.name} 이번 회차 건너뛰기`}
                onClick={() => setSkipTarget(recurring)}
              >
                건너뛰기
              </Button>
            )}
          </div>
        </div>
      ))}
      {skipTarget && (
        <ConfirmModal
          message={`"${skipTarget.name}" ${skipTarget.next_due_date} 회차를 건너뛸까요? 이번 회차는 가계부에 기록되지 않고 다음 회차부터 다시 자동으로 기록돼요.`}
          confirmLabel="건너뛰기"
          danger={false}
          loading={skipMutation.isPending}
          onConfirm={() => skipMutation.mutate({ id: skipTarget.id, dueDate: skipTarget.next_due_date })}
          onCancel={() => setSkipTarget(null)}
        />
      )}
    </div>
  );
}
