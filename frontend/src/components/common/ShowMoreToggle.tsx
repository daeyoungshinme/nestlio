import { ChevronDown } from "lucide-react";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";

interface Props {
  expanded: boolean;
  /** 접혀 있을 때 숨은 항목 수 — "N건 더 보기". */
  hiddenCount: number;
  onToggle: () => void;
  /** 숨은 항목의 이름(예: "예정") — "예정 N건 더 보기". */
  noun?: string;
  /** 세는 말 — 기본 "건"(내역), 상품·계좌는 "개". */
  unit?: string;
}

/** 목록의 앞 몇 개만 보이고 나머지를 펼치는 버튼(홈 코칭의 "N개 더 보기"와 같은 모양). 목록이 길어 아래 내용을
 * 밀어내는 곳에 쓴다. 숨길 게 없으면(hiddenCount ≤ 0) 부르는 쪽이 그리지 않는다. */
export default function ShowMoreToggle({ expanded, hiddenCount, onToggle, noun, unit = "건" }: Props) {
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-expanded={expanded}
      className={`w-full flex items-center justify-center gap-1 ${TOUCH_TARGET_MIN_HEIGHT} text-sm font-medium text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200`}
    >
      {expanded ? "접기" : `${noun ? `${noun} ` : ""}${hiddenCount}${unit} 더 보기`}
      <ChevronDown size={16} className={`transition-transform ${expanded ? "rotate-180" : ""}`} aria-hidden="true" />
    </button>
  );
}
