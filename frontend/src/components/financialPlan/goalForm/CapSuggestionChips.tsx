import { useId } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchCapSuggestion } from "@/api/goals";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { selectedChipClass } from "@/utils/colors";
import { formatKrw, toAmountInputValue } from "@/utils/format";
import type { CapSuggestionOptionOut } from "@/types";

const OFF_LABEL: Record<CapSuggestionOptionOut["off_pct"], string> = {
  0: "평균만큼",
  10: "10% 덜",
  20: "20% 덜",
};

const CHIP_BASE = `px-3 rounded-full border text-sm transition-colors whitespace-nowrap ${TOUCH_TARGET_MIN_HEIGHT}`;
const CHIP_IDLE =
  "border-gray-200 dark:border-gray-700 text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-gray-800";

/** 지출 상한 챌린지 폼의 상한 제안 — 고른 카테고리의 지난 3개월 평균을 이 기간에 맞춰 보이고, 칩을 누르면 상한 칸을
 * 채운다(`GET /financial-goals/cap-suggestion`). 카테고리·날짜를 바꾸는 동안은 300ms 기다렸다 묻는다. 기록이 없거나 아직
 * 받지 못했으면 그리지 않는다. */
export default function CapSuggestionChips({
  categoryIds,
  startDate,
  endDate,
  value,
  onPick,
}: {
  categoryIds: readonly string[];
  startDate: string;
  endDate: string;
  /** 지금 상한 칸 값 — 같은 금액의 칩을 눌린 것으로 보인다. */
  value: string;
  onPick: (amount: string) => void;
}) {
  const labelId = useId();
  // 객체로 넘기면 렌더마다 새 값이라 디바운스가 끝나지 않는다 — 문자열 하나로 묶는다.
  const key = categoryIds.length > 0 && startDate && endDate && startDate <= endDate
    ? `${[...categoryIds].sort().join(",")}|${startDate}|${endDate}`
    : "";
  const settled = useDebouncedValue(key, 300);
  const [ids, start, end] = settled ? settled.split("|") : ["", "", ""];
  const idList = ids ? ids.split(",") : [];
  const { data } = useQuery({
    queryKey: QUERY_KEYS.capSuggestion(idList, start, end),
    queryFn: () => fetchCapSuggestion(idList, start, end),
    enabled: settled !== "",
  });
  if (!key || !data || data.average_amount === null || data.options.length === 0) return null;

  return (
    <div>
      <p id={labelId} className="text-xs text-gray-500 dark:text-gray-400">
        지난 {data.months_counted}개월이면 이 기간({data.period_days}일)에 보통 {formatKrw(data.average_amount)} 썼어요
      </p>
      <div role="group" aria-labelledby={labelId} className="mt-1 flex flex-wrap gap-1.5">
        {data.options.map((option) => {
          const amount = toAmountInputValue(option.amount);
          const selected = value === amount;
          return (
            <button
              key={option.off_pct}
              type="button"
              aria-pressed={selected}
              onClick={() => onPick(amount)}
              className={`${CHIP_BASE} ${selected ? selectedChipClass() : CHIP_IDLE}`}
            >
              {OFF_LABEL[option.off_pct]} {formatKrw(option.amount)}
            </button>
          );
        })}
      </div>
    </div>
  );
}
