import { useQuery } from "@tanstack/react-query";
import { NOTICE_ROW_CLASS } from "@/components/home/HomeNoticeList";
import { Link } from "react-router-dom";
import { fetchSettlement } from "@/api/settlement";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { ledgerSettlementLink } from "@/constants/routes";
import { shiftYearMonth } from "@/utils/date";
import { formatMonthOnly } from "@/utils/format";
import { pendingTransfer, transferLabel } from "@/utils/settlement";
import type { UserOut } from "@/types";

/** 홈 "지난달 정산" — 지난달 부부 정산이 남았을 때만(정산 전 보낼 돈, 정산 뒤 차액) 한 줄로 보이고 그 달 가계부 정산 창으로
 * 잇는다. 두 사람일 때만 묻는다. 보조 위젯이라 로딩 중·실패·남은 게 없으면 그리지 않는다. 달은 홈이 고정한 달 기준. */
export default function HomeSettlementCard({
  yearMonth,
  users,
  meId,
}: {
  yearMonth: string;
  users?: readonly UserOut[];
  meId?: string;
}) {
  const lastMonth = shiftYearMonth(yearMonth, -1);
  const couple = users?.length === 2;
  const { data } = useQuery({
    queryKey: QUERY_KEYS.settlement(lastMonth),
    queryFn: () => fetchSettlement(lastMonth),
    enabled: couple,
  });
  const pending = data?.available ? pendingTransfer(data) : null;
  if (!couple || !users || !pending) return null;
  const changed = data?.settled != null;

  return (
    <Link
      to={ledgerSettlementLink(lastMonth)}
      className={NOTICE_ROW_CLASS}
    >
      <div className="min-w-0">
        <p className="text-sm font-semibold text-gray-700 dark:text-gray-300">
          {formatMonthOnly(lastMonth)} 정산{changed ? " 뒤 바뀐 금액이 있어요" : "이 남았어요"}
        </p>
        <p className="mt-0.5 truncate text-xs text-gray-500 dark:text-gray-400">
          {transferLabel(pending, users, meId)}
          {changed ? " 더" : ""}
        </p>
      </div>
      <span className="shrink-0 text-xs font-medium text-primary-600 dark:text-primary-400">정산하기</span>
    </Link>
  );
}
