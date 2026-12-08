import { useId, useState } from "react";
import type { KeyboardEvent } from "react";
import { X } from "lucide-react";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import { TOUCH_TARGET_COMPACT_MOBILE_ONLY } from "@/constants/uiSizes";
import { neutralBadgeClass } from "@/utils/colors";
import { cn } from "@/utils/cn";
import { addTag, matchingTags, MAX_TAGS, TAG_NAME_MAX } from "@/utils/tags";

interface Props {
  /** 붙일 태그 이름 */
  value: string[];
  onChange: (names: string[]) => void;
  /** 자동완성 후보(기존 태그 이름) */
  suggestions?: string[];
  label?: string;
}

/** 태그 칩 + 입력칸. Enter·쉼표로 붙이고, 칸이 비었을 때 Backspace로 마지막 칩을 뗀다. 입력칸을 벗어나면 적던 이름도
 * 붙인다(저장 버튼을 바로 눌러도 빠지지 않게). 없는 이름은 저장할 때 서버가 만든다. */
export default function TagInput({ value, onChange, suggestions = [], label = "태그" }: Props) {
  const inputId = useId();
  const [draft, setDraft] = useState("");
  const full = value.length >= MAX_TAGS;
  const matches = draft.trim() ? matchingTags(suggestions, draft, value) : [];

  const commit = (raw: string) => {
    onChange(addTag(value, raw));
    setDraft("");
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    // 한글 조합 중 Enter는 글자를 확정하는 키다 — 여기서 붙이면 마지막 글자가 빠진 채("여해") 붙는다.
    if (e.nativeEvent.isComposing) return;
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      if (draft.trim()) commit(draft);
    } else if (e.key === "Backspace" && !draft && value.length > 0) {
      onChange(value.slice(0, -1));
    }
  };

  return (
    <div>
      <label htmlFor={inputId} className={`block mb-1 font-medium ${LABEL_SM}`}>
        {label}
      </label>
      {value.length > 0 && (
        <ul className="flex flex-wrap gap-1.5 mb-1.5" aria-label="붙인 태그">
          {value.map((name) => (
            <li
              key={name}
              className={`flex items-center gap-0.5 pl-2 rounded-full text-xs font-medium ${neutralBadgeClass()}`}
            >
              #{name}
              <button
                type="button"
                aria-label={`${name} 태그 빼기`}
                onClick={() => onChange(value.filter((n) => n !== name))}
                className={`rounded-full hover:bg-gray-200 dark:hover:bg-gray-700 sm:w-7 sm:h-7 ${TOUCH_TARGET_COMPACT_MOBILE_ONLY}`}
              >
                <X size={12} aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <input
        id={inputId}
        type="text"
        value={draft}
        maxLength={TAG_NAME_MAX + 1 /* 앞의 # 한 글자 */}
        disabled={full}
        placeholder={full ? `태그는 ${MAX_TAGS}개까지예요` : "여행, 병원처럼 적고 Enter"}
        onChange={(e) => {
          // 쉼표를 붙여넣거나 모바일 키보드가 keydown 없이 넣은 경우 — 앞부분을 붙이고 뒤는 계속 적는다
          const parts = e.target.value.split(",");
          if (parts.length > 1) {
            onChange(parts.slice(0, -1).reduce(addTag, value));
            setDraft(parts[parts.length - 1]);
          } else {
            setDraft(e.target.value);
          }
        }}
        onKeyDown={handleKeyDown}
        onBlur={() => draft.trim() && commit(draft)}
        enterKeyHint="done"
        autoComplete="off"
        className={cn("w-full disabled:opacity-60", INPUT_SM)}
      />
      {matches.length > 0 && (
        <div className="flex flex-wrap gap-1.5 mt-1.5" role="group" aria-label="기존 태그">
          {matches.map((name) => (
            <button
              key={name}
              type="button"
              // 누르는 순간 입력칸 blur가 적던 글자를 먼저 붙이지 않게 포커스를 옮기지 않는다
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => commit(name)}
              className={`px-3 rounded-full text-xs border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-800 sm:py-1.5 ${TOUCH_TARGET_COMPACT_MOBILE_ONLY}`}
            >
              #{name}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
