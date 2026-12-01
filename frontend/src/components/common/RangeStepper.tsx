import { ChevronLeft, ChevronRight } from "lucide-react";
import { TOUCH_TARGET_MIN, TOUCH_TARGET_MIN_MOBILE_ONLY } from "@/constants/uiSizes";

interface Props {
  label: string;
  onPrev: () => void;
  onNext: () => void;
  prevAriaLabel: string;
  nextAriaLabel: string;
  /** sm(기본): 툴바 안 기간 선택기(고정 폭 라벨). lg: 화면 맨 위 단독 이동(연간계획 연도 — 굵은 라벨, 늘 44px 버튼). */
  size?: "sm" | "lg";
}

const SIZE_CLASSES = {
  sm: {
    wrapper: "flex items-center gap-1 sm:gap-4",
    button: `${TOUCH_TARGET_MIN_MOBILE_ONLY} p-2 text-gray-400 hover:text-gray-700 dark:hover:text-gray-200`,
    label: "text-sm font-semibold w-24 sm:w-28",
  },
  lg: {
    wrapper: "flex items-center justify-center gap-4",
    button: `${TOUCH_TARGET_MIN} flex items-center justify-center`,
    label: "text-base font-bold",
  },
} as const;

/** MonthPicker 등 기간 선택기가 공유하는 좌우 화살표 + 중앙 라벨 셸.
 * 각 날짜 단위의 이동/포맷 로직은 호출부가 맡고, 여기서는 마크업만 공통화한다. */
export default function RangeStepper({ label, onPrev, onNext, prevAriaLabel, nextAriaLabel, size = "sm" }: Props) {
  const cls = SIZE_CLASSES[size];
  const buttonClass = `${cls.button} rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800`;
  return (
    <div className={cls.wrapper}>
      <button type="button" onClick={onPrev} className={buttonClass} aria-label={prevAriaLabel}>
        <ChevronLeft size={18} />
      </button>
      <span className={`${cls.label} text-gray-900 dark:text-gray-50 text-center whitespace-nowrap`}>{label}</span>
      <button type="button" onClick={onNext} className={buttonClass} aria-label={nextAriaLabel}>
        <ChevronRight size={18} />
      </button>
    </div>
  );
}
