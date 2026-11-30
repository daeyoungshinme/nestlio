import { useScrollFadeMask } from "@/hooks/useScrollFadeMask";
import { TOUCH_TARGET_COMPACT_MOBILE_ONLY, TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";

export interface SegmentedOption<T> {
  value: T;
  label: string;
}

const SIZE_CLASS = {
  /** 폼의 첫 결정(거래 유형)처럼 단독으로 누르는 토글 — 44px. */
  lg: `px-3 ${TOUCH_TARGET_MIN_HEIGHT} text-sm`,
  /** 폼 안의 보조 선택 — 모바일 36px. */
  md: `px-3 py-1.5 ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} text-sm`,
  /** 목록 위 필터 줄 — 모바일 36px, 작은 글자. */
  sm: `px-3 py-1.5 ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} text-xs`,
} as const;

const LAYOUT_CLASS = {
  /** 칸을 똑같이 나눠 폭 전체를 쓴다. */
  fill: { group: "flex", button: "flex-1 truncate" },
  /** 내용 폭만. */
  fit: { group: "flex w-fit", button: "" },
  /** 넘치면 가로 스크롤(양 끝 흐림). */
  scroll: { group: "flex flex-nowrap overflow-x-auto scrollbar-none", button: "shrink-0 whitespace-nowrap" },
} as const;

/** 회색 바탕 위 [A | B | C] 하나만 고르는 버튼 묶음 — 거래 유형·누가 썼나·상품 유형·가계부 필터가 같은 모양·접근성
 * (`role="group"` + 선택 표시 `aria-pressed`)을 쓴다. 이름은 `ariaLabel` 또는 보이는 제목의 `ariaLabelledBy`로 붙인다. */
export default function SegmentedControl<T extends string | number>({
  options,
  value,
  onChange,
  ariaLabel,
  ariaLabelledBy,
  size = "md",
  layout = "fit",
  className = "",
}: {
  options: readonly SegmentedOption<T>[];
  value: T;
  onChange: (value: T) => void;
  ariaLabel?: string;
  ariaLabelledBy?: string;
  size?: keyof typeof SIZE_CLASS;
  layout?: keyof typeof LAYOUT_CLASS;
  className?: string;
}) {
  const { ref, style } = useScrollFadeMask<HTMLDivElement>();
  const scroll = layout === "scroll";
  return (
    <div
      ref={scroll ? ref : undefined}
      style={scroll ? style : undefined}
      role="group"
      aria-label={ariaLabel}
      aria-labelledby={ariaLabelledBy}
      className={`${LAYOUT_CLASS[layout].group} gap-1 bg-gray-100 dark:bg-gray-800 rounded-lg p-1 ${className}`}
    >
      {options.map((opt) => (
        <button
          key={String(opt.value) || "empty"}
          type="button"
          aria-pressed={value === opt.value}
          onClick={() => onChange(opt.value)}
          className={`${LAYOUT_CLASS[layout].button} ${SIZE_CLASS[size]} font-medium rounded-md transition-colors ${
            value === opt.value
              ? "bg-white dark:bg-gray-700 shadow-sm text-gray-900 dark:text-gray-50"
              : "text-gray-500 dark:text-gray-400"
          }`}
        >
          {opt.label}
        </button>
      ))}
    </div>
  );
}
