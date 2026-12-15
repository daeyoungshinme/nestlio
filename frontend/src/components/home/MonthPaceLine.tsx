import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { fetchMonthPace } from "@/api/dashboard";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { ledgerCategoryLink } from "@/constants/routes";
import { TOUCH_TARGET_COMPACT_MOBILE_ONLY } from "@/constants/uiSizes";
import { cautionTextClass } from "@/utils/colors";
import { formatKrwCompact } from "@/utils/format";
import type { MonthPaceOut } from "@/types";

/** 이 금액 안쪽 차이는 "비슷하게"로 본다. */
const SIMILAR_WON = 10_000;

export function monthPaceSentence(pace: MonthPaceOut): string {
  const diff = Number(pace.diff);
  const when = pace.last_day === pace.day ? `지난달 ${pace.day}일까지` : `지난달 말일(${pace.last_day}일)까지`;
  if (Math.abs(diff) < SIMILAR_WON) return `${when}와 비슷하게 생활비를 쓰고 있어요`;
  return `${when}보다 생활비를 ${formatKrwCompact(Math.abs(diff))} ${diff > 0 ? "더" : "덜"} 썼어요`;
}

/** 홈 "이번 달 흐름" 맨 위의 한 줄 — 지난달 같은 날까지와 견준 이번 달 생활비(변동 지출)와 많이 늘어난 카테고리.
 * 보조 정보라 로딩 중·실패·견줄 기록이 없으면 그리지 않는다. */
export default function MonthPaceLine({ today }: { today: string }) {
  const { data } = useQuery({ queryKey: QUERY_KEYS.monthPace(today), queryFn: fetchMonthPace });
  if (!data) return null;
  const more = Number(data.diff) >= SIMILAR_WON;
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
      <span className={more ? cautionTextClass() : "text-gray-600 dark:text-gray-300"}>{monthPaceSentence(data)}</span>
      {more &&
        data.increases.map((row) => (
          <Link
            key={row.category_id}
            to={ledgerCategoryLink(row.category_id, data.year_month)}
            className={`inline-flex items-center ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} text-gray-600 underline-offset-2 hover:underline dark:text-gray-300`}
          >
            {row.name} +{formatKrwCompact(Number(row.diff))}
          </Link>
        ))}
    </div>
  );
}
