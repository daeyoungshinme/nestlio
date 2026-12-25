import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { neutralBadgeClass } from "@/utils/colors";
import { formatDate, formatKrw } from "@/utils/format";
import { GIFT_DIRECTION_LABEL, GIFT_EVENT_KIND_LABEL } from "@/utils/gifts";
import type { GiftOut, UserOut } from "@/types";

interface Props {
  gift: GiftOut;
  users: UserOut[] | undefined;
  /** 한 사람의 기록 창에서는 이름을 빼고 그린다. */
  showName?: boolean;
  onClick: () => void;
}

/** 경조사 기록 한 줄 — 누르면 고치기. */
export default function GiftRow({ gift, users, showName = true, onClick }: Props) {
  const side = gift.side_user_id ? users?.find((u) => u.id === gift.side_user_id)?.display_name : undefined;
  const details = [
    formatDate(gift.event_date),
    GIFT_EVENT_KIND_LABEL[gift.event_kind],
    showName ? gift.relation : null,
    side ? `${side} 쪽` : null,
    gift.transaction_id != null ? "가계부에 적음" : null,
  ].filter(Boolean);
  return (
    <button
      type="button"
      onClick={onClick}
      className={`w-full flex items-center justify-between gap-3 py-2 ${TOUCH_TARGET_MIN_HEIGHT} text-left hover:bg-gray-50 dark:hover:bg-gray-800 rounded-md`}
    >
      <span className="min-w-0">
        <span className="flex items-center gap-1.5">
          <span className={`shrink-0 rounded px-1.5 py-0.5 text-[11px] ${neutralBadgeClass()}`}>
            {GIFT_DIRECTION_LABEL[gift.direction]}
          </span>
          {showName && <span className="truncate text-sm font-medium text-gray-900 dark:text-gray-50">{gift.person_name}</span>}
        </span>
        <span className="block truncate text-xs text-gray-500 dark:text-gray-400">{details.join(" · ")}</span>
        {gift.memo && <span className="block truncate text-xs text-gray-500 dark:text-gray-400">{gift.memo}</span>}
      </span>
      <span className="shrink-0 text-sm font-semibold tabular-nums text-gray-900 dark:text-gray-50">
        {formatKrw(gift.amount)}
      </span>
    </button>
  );
}
