import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchBalanceChecks } from "@/api/accounts";
import BalanceCheckModal from "@/components/accounts/BalanceCheckModal";
import Button from "@/components/common/Button";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { BALANCE_CHECK_DAYS, needsBalanceCheck } from "@/utils/balanceCheck";
import { cautionTextClass } from "@/utils/colors";
import { currentDateIso } from "@/utils/date";

/** 자산 › 계좌의 "잔액 맞추기" 줄 — 맞춘 지 오래된 통장이 있으면 알린다. 로딩 중·실패거나 통장이 없으면 그리지 않는다. */
export default function BalanceCheckBar() {
  const [open, setOpen] = useState(false);
  const today = currentDateIso();
  const { data } = useQuery({ queryKey: QUERY_KEYS.balanceChecks, queryFn: fetchBalanceChecks });
  if (!data?.length) return null;
  const stale = data.filter((row) => needsBalanceCheck(row, today)).length;
  return (
    <div className="flex items-center justify-between gap-3">
      <p className={`text-xs ${stale > 0 ? cautionTextClass() : "text-gray-500 dark:text-gray-400"}`}>
        {stale > 0
          ? `통장 ${stale}개의 잔액을 ${BALANCE_CHECK_DAYS}일 넘게 실제와 맞추지 않았어요.`
          : "통장 잔액을 최근에 실제와 맞췄어요."}
      </p>
      <Button size="sm" variant="outline" className="shrink-0" onClick={() => setOpen(true)}>
        잔액 맞추기
      </Button>
      {open && <BalanceCheckModal rows={data} today={today} onClose={() => setOpen(false)} />}
    </div>
  );
}
