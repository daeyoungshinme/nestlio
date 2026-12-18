import { Link } from "react-router-dom";
import { NOTICE_ROW_CLASS } from "@/components/home/HomeNoticeList";
import { accountsSectionLink } from "@/constants/routes";
import { useCards } from "@/hooks/useReferenceData";
import { cardTargetRemaining } from "@/utils/cardTarget";
import { formatKrw } from "@/utils/format";
import { daysLeftInMonth, isMonthEnd } from "@/utils/monthEnd";

/** 홈 "카드 실적" — 월말 열흘 동안, 이번 달 실적을 덜 채운 카드가 있을 때만 한 줄로 보이고 자산 › 계좌(결제카드)로 잇는다.
 * 그 밖의 날에는 카드 목록을 묻지 않는다. */
export default function HomeCardTargetCard({ today }: { today: string }) {
  const { data } = useCards({ enabled: isMonthEnd(today) });
  if (!isMonthEnd(today)) return null;
  const short = (data ?? [])
    .flatMap((row) => {
      const remaining = cardTargetRemaining(row);
      return remaining ? [{ name: row.card.name, remaining }] : [];
    })
    .sort((a, b) => a.remaining - b.remaining);
  if (short.length === 0) return null;

  return (
    <Link
      to={accountsSectionLink("계좌")}
      className={NOTICE_ROW_CLASS}
    >
      <div className="min-w-0">
        <p className="text-sm font-semibold text-gray-700 dark:text-gray-300">
          카드 실적 · {daysLeftInMonth(today) === 1 ? "오늘까지" : `${daysLeftInMonth(today)}일 남음`}
        </p>
        <p className="mt-0.5 truncate text-xs text-gray-500 dark:text-gray-400">
          {short[0].name} {formatKrw(short[0].remaining)} 더 쓰면 채워요
          {short.length > 1 ? ` 외 ${short.length - 1}장` : ""}
        </p>
      </div>
      <span className="shrink-0 text-xs font-medium text-primary-600 dark:text-primary-400">확인하기</span>
    </Link>
  );
}
