import { TOUCH_TARGET_COMPACT_MOBILE_ONLY } from "@/constants/uiSizes";
import { cautionTextClass } from "@/utils/colors";
import { parseDateIso } from "@/utils/date";

/** 이만큼(일) 넘게 아무도 적지 않았으면 알린다 — 하루 이틀은 쓸 일이 없었을 수 있다. */
export const ENTRY_GAP_DAYS = 3;

/** 마지막 기록일부터 오늘까지 지난 날 수. 기록이 없거나 오늘보다 뒤면 null. */
export function entryGapDays(lastRecordedOn: string | null | undefined, today: string): number | null {
  if (!lastRecordedOn) return null;
  const days = Math.round((parseDateIso(today).getTime() - parseDateIso(lastRecordedOn).getTime()) / 86_400_000);
  return days >= 0 ? days : null;
}

/** 홈 "이번 달 흐름" 안의 한 줄 — 며칠째 둘 다 거래를 적지 않았으면(손 입력·CSV 가져오기 기준, 반복거래 자동 생성 제외)
 * 빠뜨린 지출이 있으면 남은 돈·지난달 견주기가 틀어진다고 알리고 빠른 입력을 연다. 기록이 아예 없는 가구는 그리지 않는다. */
export default function EntryGapLine({
  lastRecordedOn,
  today,
  onAdd,
}: {
  lastRecordedOn: string | null | undefined;
  today: string;
  onAdd: () => void;
}) {
  const days = entryGapDays(lastRecordedOn, today);
  if (days === null || days < ENTRY_GAP_DAYS || !lastRecordedOn) return null;
  const last = parseDateIso(lastRecordedOn);
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
      <span className={cautionTextClass()}>
        {last.getMonth() + 1}월 {last.getDate()}일 뒤로 {days}일째 새로 적은 내역이 없어요 — 빠뜨린 지출이 있으면 남은 돈이
        틀어져요
      </span>
      <button
        type="button"
        onClick={onAdd}
        className={`inline-flex items-center ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} font-medium text-primary-600 underline-offset-2 dark:text-primary-400 hover:underline`}
      >
        지금 적기
      </button>
    </div>
  );
}
