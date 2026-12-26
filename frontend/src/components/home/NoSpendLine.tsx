import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { fetchNoSpend } from "@/api/dashboard";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { ledgerMonthLink } from "@/constants/routes";
import { TOUCH_TARGET_COMPACT_MOBILE_ONLY } from "@/constants/uiSizes";
import type { NoSpendOut } from "@/types";

/** "이번 달 무지출 4일 · 지난달 이맘때 2일" — 지난달에 셀 날이 없으면 앞부분만. */
export function noSpendSentence(noSpend: NoSpendOut): string {
  const head = `이번 달 무지출 ${noSpend.count}일`;
  return noSpend.previous ? `${head} · 지난달 이맘때 ${noSpend.previous.count}일` : head;
}

/** 홈 "이번 달 흐름"의 한 줄 — 생활비(변동·비정기)를 안 쓴 날 수(어제까지)와 지난달 같은 기간.
 * 누르면 그 달 가계부. 보조 정보라 로딩 중·실패·셀 날이 없을 때(1일·기록 없음)는 그리지 않는다. */
export default function NoSpendLine({ today }: { today: string }) {
  const yearMonth = today.slice(0, 7);
  const { data } = useQuery({
    queryKey: QUERY_KEYS.noSpend(yearMonth, today),
    queryFn: () => fetchNoSpend(yearMonth),
  });
  if (!data || data.counted_days === 0) return null;
  return (
    <Link
      to={ledgerMonthLink(yearMonth)}
      className={`inline-flex items-center ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} text-xs text-gray-600 underline-offset-2 hover:underline dark:text-gray-300`}
    >
      {noSpendSentence(data)}
    </Link>
  );
}
