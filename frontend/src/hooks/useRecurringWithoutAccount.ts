import { useMemo } from "react";
import { useAccounts, useCards, useRecurringAll } from "@/hooks/useReferenceData";
import { needsAccount } from "@/utils/recurringAccount";
import type { RecurringOut } from "@/types";

const NONE: RecurringOut[] = [];

/** 통장이 정해지지 않은 반복 내역. 셋 중 하나라도 아직 못 받았거나 고를 통장이 없으면 빈 목록. */
export function useRecurringWithoutAccount(): RecurringOut[] {
  const recurring = useRecurringAll().data;
  const accounts = useAccounts().data;
  const cards = useCards().data;
  return useMemo(
    () =>
      recurring && cards && accounts?.length
        ? recurring.items.filter((item) => needsAccount(item, accounts, cards))
        : NONE,
    [recurring, accounts, cards],
  );
}
