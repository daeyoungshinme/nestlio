import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import ProgressBar from "@/components/common/ProgressBar";
import { fetchAllowanceStatus } from "@/api/dashboard";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { ROUTES } from "@/constants/routes";
import { amountToneClass, planStatusBarClass, planStatusTextClass } from "@/utils/colors";
import { formatKrwCompact, formatPercent } from "@/utils/format";
import { netExpenseCompactLabel, netExpensePct } from "@/utils/refund";
import { meFirst, personLabel } from "@/utils/ownerSpending";

/** 홈 "각자 용돈" — 설정에서 용돈을 정한 사람만, 이번 달 그 사람이 쓴 변동·비정기 지출(공통·고정비·저축 제외) 대비.
 * 보조 위젯이라 로딩 중·실패·아무도 안 정했으면 그리지 않는다(용돈은 쓰지 않는 가구가 많다). 달은 홈이 고정한 달을
 * 받는다 — 탭을 열어 둔 채 달이 바뀌어도 다른 카드와 같은 달을 보여 주게. */
export default function AllowanceCard({ meId, yearMonth }: { meId?: string; yearMonth: string }) {
  const { data } = useQuery({
    queryKey: QUERY_KEYS.allowanceStatus(yearMonth),
    queryFn: () => fetchAllowanceStatus(yearMonth),
  });
  if (!data || data.length === 0) return null;
  const rows = meFirst(
    data.map((row) => ({ ...row, id: row.user_id })),
    meId,
  );

  return (
    <div className="card space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300">각자 용돈</h3>
        <Link to={ROUTES.settings} className="text-xs text-gray-500 dark:text-gray-400 hover:underline">
          용돈 바꾸기
        </Link>
      </div>
      {rows.map((row) => {
        const over = Number(row.remaining) < 0;
        return (
          <div key={row.user_id}>
            <div className="flex items-center justify-between text-sm">
              <span className="text-gray-700 dark:text-gray-300">{personLabel(row, meId)}</span>
              <span className={`text-xs font-semibold ${planStatusTextClass(row.status)}`}>{formatPercent(netExpensePct(row.pct))} 사용</span>
            </div>
            <p className="mt-0.5 text-xs text-gray-500 dark:text-gray-400">
              {netExpenseCompactLabel(row.spent)} / {formatKrwCompact(Number(row.allowance))} ·{" "}
              {over
                ? `${formatKrwCompact(-Number(row.remaining))} 넘었어요`
                : `${formatKrwCompact(Number(row.remaining))} 남았어요`}
            </p>
            {row.carried != null && Number(row.carried) !== 0 && (
              <p className={`mt-0.5 text-xs ${amountToneClass(Number(row.carried) > 0 ? "positive" : "negative")}`}>
                지난달 이월 {Number(row.carried) > 0 ? "+" : "−"}
                {formatKrwCompact(Math.abs(Number(row.carried)))}
              </p>
            )}
            <div className="mt-1">
              <ProgressBar pct={row.pct} barClassName={planStatusBarClass(row.status)} />
            </div>
          </div>
        );
      })}
    </div>
  );
}
