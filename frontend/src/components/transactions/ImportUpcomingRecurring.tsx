import Button from "@/components/common/Button";
import { useRecurringAll } from "@/hooks/useReferenceData";
import { useRecurringMutations } from "@/hooks/useRecurringMutations";
import { formatDate, formatKrw } from "@/utils/format";
import type { ImportUpcomingRecurringOut } from "@/types";

/** 가져온 내역과 같은 돈 같은, 곧 자동으로 적힐 반복 내역 — 그대로 두면 예정일에 또 적힌다. 이미 건너뛴 회차인지는 반복
 * 내역의 지금 다음 예정일로 본다(토스트의 "되돌리기"로 되살리면 버튼이 다시 나온다). */
export default function ImportUpcomingRecurring({ items }: { items: ImportUpcomingRecurringOut[] }) {
  const { data } = useRecurringAll();
  const { skipMutation } = useRecurringMutations();
  if (items.length === 0) return null;
  const recurring = new Map((data?.items ?? []).map((r) => [r.id, r]));
  return (
    <section aria-label="곧 자동으로 적힐 내역" className="card space-y-2">
      <p className="text-sm font-medium text-gray-900 dark:text-gray-50">곧 자동으로 적힐 내역과 같아 보여요</p>
      <p className="text-xs text-gray-500 dark:text-gray-400">
        그대로 두면 예정일에 한 번 더 적혀요. 같은 내역이면 이번 회차만 건너뛰어 주세요.
      </p>
      <ul className="divide-y divide-gray-100 dark:divide-gray-800">
        {items.map((item) => {
          const now = recurring.get(item.recurring_id);
          const pending = now?.is_active && now.next_due_date === item.due_date;
          return (
            <li key={item.recurring_id} className="flex items-center justify-between gap-3 py-2">
              <div className="min-w-0">
                <p className="truncate text-sm text-gray-900 dark:text-gray-50">
                  {item.name} · {formatDate(item.post_date ?? item.due_date)} 예정
                </p>
                <p className="truncate text-xs text-gray-500 dark:text-gray-400">
                  가져온 내역: {formatDate(item.transaction_date)} {item.description} {formatKrw(item.amount)}
                </p>
              </div>
              {pending && (
                <Button
                  size="sm"
                  variant="outline"
                  aria-label={`${item.name} 이번 회차 건너뛰기`}
                  loading={skipMutation.isPending && skipMutation.variables?.id === item.recurring_id}
                  onClick={() => skipMutation.mutate({ id: item.recurring_id, dueDate: item.due_date })}
                >
                  건너뛰기
                </Button>
              )}
              {now?.skipped_due_date === item.due_date && (
                <span className="shrink-0 text-xs text-gray-500 dark:text-gray-400">건너뛰었어요</span>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
