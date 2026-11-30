import { useMemo } from "react";
import { TOUCH_TARGET_COMPACT_MOBILE_ONLY } from "@/constants/uiSizes";
import { formatKrwCompact } from "@/utils/format";
import { ownerSpending } from "@/utils/ownerSpending";
import type { TransactionOut, UserOut } from "@/types";

/** 이번 달 지출을 쓴 사람별로(공통 · 나 · 배우자) — 누르면 가계부 사람 필터가 그 사람(또는 공통)으로 걸리고, 다시 누르면 전체. */
export default function LedgerOwnerChips({
  items,
  users,
  meId,
  userFilter,
  onChangeUserFilter,
}: {
  items: readonly TransactionOut[];
  users: readonly UserOut[];
  meId?: string;
  userFilter: string;
  onChangeUserFilter: (value: string) => void;
}) {
  const rows = useMemo(() => ownerSpending(items, users, meId), [items, users, meId]);
  return (
    <div role="group" aria-label="누가 썼나 합계" className="flex flex-wrap gap-1.5">
      {rows.map((o) => {
        const active = userFilter === o.value;
        return (
          <button
            key={o.value}
            type="button"
            aria-pressed={active}
            onClick={() => onChangeUserFilter(active ? "all" : o.value)}
            className={`px-3 ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} rounded-full border text-xs transition-colors ${
              active
                ? "border-primary-500 bg-primary-50 dark:bg-primary-950 text-primary-700 dark:text-primary-300 font-semibold"
                : "border-gray-200 dark:border-gray-700 text-gray-600 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-800"
            }`}
          >
            {o.label} {formatKrwCompact(o.amount)}
          </button>
        );
      })}
    </div>
  );
}
