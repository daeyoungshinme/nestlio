import { Link } from "react-router-dom";
import { NOTICE_ROW_CLASS } from "@/components/home/HomeNoticeList";
import { useQuery } from "@tanstack/react-query";
import { fetchLowBalance } from "@/api/dashboard";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { accountsSectionLink } from "@/constants/routes";
import { cautionTextClass } from "@/utils/colors";
import { parseDateIso } from "@/utils/date";
import { formatKrw } from "@/utils/format";

/** 홈 "통장 잔액" — 일주일 안에 나갈 반복거래·미리 적은 내역이 앱에 적힌 잔액보다 많은 통장이 있을 때만 보이고 자산 › 계좌로
 * 잇는다. 앱 잔액은 실제와 다를 수 있어 기준 잔액을 함께 적는다. 보조 정보라 로딩 중·실패면 그리지 않는다. */
export default function HomeLowBalanceCard({ today }: { today: string }) {
  const { data } = useQuery({ queryKey: QUERY_KEYS.lowBalance(today), queryFn: fetchLowBalance });
  if (!data?.length) return null;
  const first = data[0];
  const on = parseDateIso(first.short_on);
  return (
    <Link
      to={accountsSectionLink("계좌")}
      className={NOTICE_ROW_CLASS}
    >
      <div className="min-w-0">
        <p className="text-sm font-semibold text-gray-700 dark:text-gray-300">통장 잔액이 모자랄 수 있어요</p>
        {/* 가장 먼저 모자라는 통장 하나만 자세히, 나머지는 "외 N곳" — 통장마다 두 줄씩 그리면 여러 곳이 한꺼번에
            모자랄 때 "확인할 것" 카드가 길어진다(만기·카드 실적 줄과 같은 모양). 서버가 모자라는 날 순으로 준다. */}
        <p className="mt-0.5 text-xs text-gray-500 dark:text-gray-400">
          <span className={`font-medium ${cautionTextClass()}`}>
            {first.account_name} · {first.short_on === today ? "오늘" : `${on.getMonth() + 1}월 ${on.getDate()}일에`}{" "}
            {formatKrw(first.short_by)} 부족
            {data.length > 1 ? ` 외 ${data.length - 1}곳` : ""}
          </span>
          <br />
          나갈 돈 {formatKrw(first.outgoing_total)}({first.largest_outgoing_name}
          {first.outgoing_count > 1 ? ` 외 ${first.outgoing_count - 1}건` : ""}) · 앱 잔액 {formatKrw(first.balance)}
        </p>
      </div>
      <span className="shrink-0 text-xs font-medium text-primary-600 dark:text-primary-400">확인하기</span>
    </Link>
  );
}
