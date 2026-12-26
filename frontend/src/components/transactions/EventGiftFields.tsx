import { useId } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchGiftHistory } from "@/api/gifts";
import FormInput from "@/components/common/FormInput";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { TOUCH_TARGET_COMPACT_MOBILE_ONLY } from "@/constants/uiSizes";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { accentOutlineClass } from "@/utils/colors";
import { GIFT_EVENT_KIND_LABEL, giftRecordLine, giftTotalsLine, guessGiftEventKind } from "@/utils/gifts";
import type { GiftEventKind } from "@/types";

/** 서버 `events.gift_person_name` 길이와 같다. */
const PERSON_NAME_MAX = 50;
const EVENT_KINDS = Object.keys(GIFT_EVENT_KIND_LABEL) as GiftEventKind[];

export interface EventGiftValues {
  gift: boolean;
  gift_person_name: string;
  gift_event_kind: GiftEventKind;
}

interface Props extends EventGiftValues {
  title: string;
  /** 이름을 비운 채 저장하려 할 때 */
  nameMissing: boolean;
  onChange: (values: Partial<EventGiftValues>) => void;
}

/** 이름을 적으면 장부에서 그 사람과 주고받은 기록 한 줄 — 장부 폼과 같은 캐시 키. */
function GiftHistoryLine({ name }: { name: string }) {
  const debounced = useDebouncedValue(name.trim(), 300);
  const { data } = useQuery({
    queryKey: QUERY_KEYS.giftHistory(debounced),
    queryFn: () => fetchGiftHistory(debounced),
    enabled: debounced.length > 0,
  });
  if (!data || debounced.length === 0) return null;
  const latest = data.records[0];
  return (
    <p className="text-xs text-gray-600 dark:text-gray-300">
      {giftTotalsLine(data)}
      {latest && ` · 최근: ${giftRecordLine(latest)}`}
    </p>
  );
}

/** 일정 폼의 "경조사 일정이에요" — 한 번짜리 일정에만. 켜 두면 행사가 지나도 장부에 낸 돈이 없을 때 홈이 알려 준다. */
export default function EventGiftFields({ title, gift, gift_person_name, gift_event_kind, nameMissing, onChange }: Props) {
  const fieldId = useId();
  const guessed = gift ? null : guessGiftEventKind(title);

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <input
          id={`${fieldId}-gift`}
          type="checkbox"
          checked={gift}
          onChange={(e) => onChange({ gift: e.target.checked })}
          className="h-4 w-4 rounded-sm border-gray-300"
        />
        <label htmlFor={`${fieldId}-gift`} className={LABEL_SM}>
          경조사 일정이에요
        </label>
        {guessed && (
          <button
            type="button"
            onClick={() => onChange({ gift: true, gift_event_kind: guessed })}
            className={`inline-flex items-center ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} rounded-full px-2 text-xs ${accentOutlineClass()}`}
          >
            {GIFT_EVENT_KIND_LABEL[guessed]} 같아요 — 장부와 이어 두기
          </button>
        )}
      </div>
      {gift && (
        <div className="space-y-2 rounded-lg bg-gray-50 p-3 dark:bg-gray-800/60">
          <div className="flex flex-wrap gap-3">
            <FormInput
              label="누구의 행사인가요"
              value={gift_person_name}
              maxLength={PERSON_NAME_MAX}
              placeholder="예: 김민준"
              onChange={(e) => onChange({ gift_person_name: e.target.value })}
              error={nameMissing ? "누구의 행사인지 적어 주세요." : undefined}
              className="w-40"
            />
            <div>
              <label htmlFor={`${fieldId}-kind`} className={`block mb-1 font-medium ${LABEL_SM}`}>
                행사
              </label>
              <select
                id={`${fieldId}-kind`}
                className={`${INPUT_SM} w-28`}
                value={gift_event_kind}
                onChange={(e) => onChange({ gift_event_kind: e.target.value as GiftEventKind })}
              >
                {EVENT_KINDS.map((kind) => (
                  <option key={kind} value={kind}>
                    {GIFT_EVENT_KIND_LABEL[kind]}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <GiftHistoryLine name={gift_person_name} />
          <p className="text-xs text-gray-500 dark:text-gray-400">
            행사가 지나고도 장부에 낸 돈이 없으면 홈에서 "장부에 적기"로 알려 드려요.
          </p>
        </div>
      )}
    </div>
  );
}
