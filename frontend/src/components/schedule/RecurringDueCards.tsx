import { useState } from "react";
import { Repeat } from "lucide-react";
import Button from "@/components/common/Button";
import ConfirmModal from "@/components/common/ConfirmModal";
import ShowMoreToggle from "@/components/common/ShowMoreToggle";
import RecordEarlyModal from "@/components/schedule/RecordEarlyModal";
import { useRecurringMutations } from "@/hooks/useRecurringMutations";
import { recurringAccentIconClass, transactionAmountTextColor } from "@/utils/colors";
import { formatKrw } from "@/utils/format";
import { nextPostDate } from "@/utils/recurringSchedule";
import type { RecurringOut } from "@/types";

/** 자동이체가 몰린 날(월급날·25일)엔 예정이 열 건 가까이 돼 그날 적은 거래가 한참 밀린다 — 앞 몇 건만 보이고 나머지는 펼친다. */
const VISIBLE_COUNT = 3;

/** `date`에 예정된 반복 거래 카드 목록 — 일정 목록(`ScheduleEventList`)과 가계부 날짜 상세(`LedgerDayDetail`)가 공유한다.
 * "건너뛰기"는 이 회차만 거래 없이 넘긴다(다른 방법으로 냈거나 이번엔 안 나갈 때). "미리 적기"는 예정일 전에 이미 낸 돈을 지금 적고 그 회차를 넘긴다. 둘 다 다음 기한 회차에만 보인다 — 서버는
 * 다음 기한만 건너뛸 수 있고, 화면이 본 회차와 다음 기한이 다르면 409로 막아 두 회차를 건너뛰지 않는다. */
export default function RecurringDueCards({ recurringDue, date }: { recurringDue: RecurringOut[]; date: string }) {
  const [skipTarget, setSkipTarget] = useState<RecurringOut | null>(null);
  const [recordTarget, setRecordTarget] = useState<RecurringOut | null>(null);
  const [expanded, setExpanded] = useState(false);
  const { skipMutation } = useRecurringMutations({
    onSkipSuccess: () => setSkipTarget(null),
  });
  if (recurringDue.length === 0 && !recordTarget) return null;
  return (
    <div className="space-y-2">
      {(expanded ? recurringDue : recurringDue.slice(0, VISIBLE_COUNT)).map((recurring) => (
        <div key={recurring.id} className="card space-y-2">
          <div className="flex items-center justify-between gap-3">
            <div className="min-w-0 flex items-center gap-2">
              <Repeat size={14} className={`shrink-0 ${recurringAccentIconClass()}`} aria-hidden="true" />
              <div className="min-w-0">
                <p className="text-sm font-medium text-gray-900 dark:text-gray-50 truncate">{recurring.name}</p>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  반복 내역 예정 · {date}
                  {recurring.amount_varies && " · 예상 금액"}
                </p>
              </div>
            </div>
            <span className={`shrink-0 text-sm font-semibold tabular-nums ${transactionAmountTextColor(recurring.type)}`}>
              {recurring.type === "income" ? "+" : "-"}
              {formatKrw(recurring.amount)}
            </span>
          </div>
          {nextPostDate(recurring) === date && (
            <div className="flex justify-end gap-2">
              <Button
                size="sm"
                variant="secondary"
                aria-label={`${recurring.name} 미리 적기`}
                onClick={() => setRecordTarget(recurring)}
              >
                미리 적기
              </Button>
              <Button
                size="sm"
                variant="secondary"
                aria-label={`${recurring.name} 이번 회차 건너뛰기`}
                onClick={() => setSkipTarget(recurring)}
              >
                건너뛰기
              </Button>
            </div>
          )}
        </div>
      ))}
      {recurringDue.length > VISIBLE_COUNT && (
        <ShowMoreToggle
          expanded={expanded}
          hiddenCount={recurringDue.length - VISIBLE_COUNT}
          noun="예정"
          onToggle={() => setExpanded((v) => !v)}
        />
      )}
      {recordTarget && <RecordEarlyModal recurring={recordTarget} onClose={() => setRecordTarget(null)} />}
      {skipTarget && (
        <ConfirmModal
          message={`"${skipTarget.name}" ${nextPostDate(skipTarget)} 회차를 건너뛸까요? 이번 회차는 가계부에 기록되지 않고 다음 회차부터 다시 자동으로 기록돼요.`}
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
