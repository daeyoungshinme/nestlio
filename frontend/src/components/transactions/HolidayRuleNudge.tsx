import { useState } from "react";
import Button from "@/components/common/Button";
import { useRecurringMutations } from "@/hooks/useRecurringMutations";
import { formatKrw } from "@/utils/format";
import {
  holidayRuleSuggestions,
  loadDismissedHolidayRule,
  saveDismissedHolidayRule,
} from "@/utils/holidayRuleSuggestion";
import { HOLIDAY_RULE_LABEL } from "@/utils/recurringSchedule";
import type { RecurringOut } from "@/types";

/** 통장으로 오가는 반복 내역(월급·자동이체)이 아직 주말·공휴일에도 그 날 그대로 적히면 한꺼번에 옮겨 적게 권한다.
 * "괜찮아요"나 고르지 않고 넘긴 것은 이 기기에서 다시 권하지 않는다. */
export default function HolidayRuleNudge({ items }: { items: readonly RecurringOut[] }) {
  const [dismissed, setDismissed] = useState(loadDismissedHolidayRule);
  const [open, setOpen] = useState(false);
  const [unchecked, setUnchecked] = useState<ReadonlySet<number>>(new Set());
  const { holidayRuleMutation } = useRecurringMutations();
  const suggestions = holidayRuleSuggestions(items, dismissed);
  if (suggestions.length === 0) return null;

  const dismiss = (ids: number[]) => {
    const next = new Set([...dismissed, ...ids]);
    saveDismissedHolidayRule(next);
    setDismissed(next);
  };
  const chosen = suggestions.filter(({ item }) => !unchecked.has(item.id));
  const toggle = (id: number) =>
    setUnchecked((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const apply = () =>
    holidayRuleMutation.mutate(
      chosen.map(({ item, rule }) => ({ id: item.id, rule })),
      // 고르지 않고 넘긴 것은 다시 묻지 않는다
      { onSuccess: () => dismiss(suggestions.filter(({ item }) => unchecked.has(item.id)).map(({ item }) => item.id)) },
    );

  return (
    <section aria-label="주말·공휴일 옮겨 적기" className="rounded-lg bg-gray-50 dark:bg-gray-800/60 px-3 py-2.5 space-y-2">
      <p className="text-xs text-gray-600 dark:text-gray-300">
        통장으로 오가는 반복 내역 {suggestions.length}건이 주말·공휴일에도 그 날 그대로 적혀요. 은행 자동이체는 보통 다음
        평일, 월급은 전 평일에 오가요.
      </p>
      {open && (
        <ul className="space-y-1">
          {suggestions.map(({ item, rule }) => (
            <li key={item.id}>
              <label className="flex items-center gap-2 text-sm text-gray-900 dark:text-gray-50">
                <input type="checkbox" checked={!unchecked.has(item.id)} onChange={() => toggle(item.id)} />
                <span className="min-w-0 truncate">
                  {item.name} {formatKrw(item.amount)}
                </span>
                <span className="ml-auto shrink-0 text-xs text-gray-500 dark:text-gray-400">{HOLIDAY_RULE_LABEL[rule]}</span>
              </label>
            </li>
          ))}
        </ul>
      )}
      <div className="flex justify-end gap-2">
        <Button size="sm" variant="ghost" onClick={() => dismiss(suggestions.map(({ item }) => item.id))}>
          괜찮아요
        </Button>
        {open ? (
          <Button size="sm" disabled={chosen.length === 0} loading={holidayRuleMutation.isPending} onClick={apply}>
            {chosen.length}건 옮겨 적기
          </Button>
        ) : (
          <Button size="sm" variant="outline" onClick={() => setOpen(true)}>
            골라서 맞추기
          </Button>
        )}
      </div>
    </section>
  );
}
