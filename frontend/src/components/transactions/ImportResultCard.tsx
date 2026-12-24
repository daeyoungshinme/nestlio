import CappedList from "@/components/common/CappedList";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import type { AutoCategorySource, ImportResultOut } from "@/types";
import { cautionTextClass, errorMessageTextClass } from "@/utils/colors";
import { netExpenseLabel } from "@/utils/refund";

/** 자동 분류·합친 묶음·건너뛴 행 목록은 접었을 때 이만큼만 — 한 달치 CSV면 목록마다 수십 줄이라 그 아래의 [건너뛰기]
 * (곧 자동으로 적힐 내역)·두 번 적은 내역 안내가 한참 밀린다. 나머지는 "N건 더 보기"로 전부 펼친다. */
const ROWS_VISIBLE = 5;

const AUTO_CATEGORY_SOURCE_LABELS: Record<AutoCategorySource, string> = {
  history: "이전 거래",
  keyword: "가맹점",
  fallback: "기본값",
};

interface Props {
  result: ImportResultOut;
  /** 업로드 때 지출 묶음 항목을 골랐는지 — 못 찾은 묶음 이름의 행이 그 항목으로 들어갔다. */
  projectItemChosen?: boolean;
  onUndo?: () => void;
}

export default function ImportResultCard({ result, projectItemChosen = false, onUndo }: Props) {
  const autoCategorized = result.auto_categorized;
  return (
    <div className="card space-y-2">
      <p className="text-sm font-medium text-gray-900 dark:text-gray-50">
        {result.created}건 생성됨, {result.updated > 0 && `${result.updated}건 채움, `}
        {(result.confirmed ?? 0) > 0 && `${result.confirmed}건 실제 금액 확인, `}
        {result.skipped.length}건 건너뜀
      </p>
      {autoCategorized.length > 0 && (
        <div className="space-y-1">
          <p className="text-xs text-gray-600 dark:text-gray-300">
            {autoCategorized.length}건은 메모를 보고 카테고리를 자동으로 정했어요
          </p>
          <CappedList items={autoCategorized} limit={ROWS_VISIBLE}>
            {(visible) => (
              <ul className="text-xs text-gray-500 dark:text-gray-400 space-y-1">
                {visible.map((row) => (
                  <li key={row.line}>
                    {row.line}행 {row.description} → {row.category_name} ({AUTO_CATEGORY_SOURCE_LABELS[row.source]})
                  </li>
                ))}
              </ul>
            )}
          </CappedList>
        </div>
      )}
      {result.unmatched_accounts.length > 0 && (
        <p className={`text-xs ${cautionTextClass()}`}>
          등록되지 않은 계좌라 계좌 없이 넣었어요: {result.unmatched_accounts.join(", ")}
        </p>
      )}
      {result.unmatched_cards.length > 0 && (
        <p className={`text-xs ${cautionTextClass()}`}>
          등록되지 않은 카드라 카드 없이 넣었어요: {result.unmatched_cards.join(", ")}
        </p>
      )}
      {result.unmatched_project_items.length > 0 && (
        <p className={`text-xs ${cautionTextClass()}`}>
          진행 중인 지출 묶음에 없는 항목이라 {projectItemChosen ? "고른 항목에" : "묶음 없이"} 넣었어요:{" "}
          {result.unmatched_project_items.join(", ")}
        </p>
      )}
      {result.unmatched_owners.length > 0 && (
        <p className={`text-xs ${cautionTextClass()}`}>
          가구 구성원이 아니라 공통으로 넣었어요: {result.unmatched_owners.join(", ")}
        </p>
      )}
      {result.merged.length > 0 && (
        <div className="space-y-1">
          <p className="text-xs text-gray-600 dark:text-gray-300">
            같은 날 비슷한 메모 {result.merged.length}묶음은 금액을 합쳐 한 건으로 만들었어요
          </p>
          <CappedList items={result.merged} limit={ROWS_VISIBLE} unit="묶음">
            {(visible) => (
              <ul className="text-xs text-gray-500 dark:text-gray-400 space-y-1">
                {visible.map((group) => (
                  <li key={group.lines[0]}>
                    {group.lines.join("·")}행 {group.description} → {netExpenseLabel(group.amount)}
                  </li>
                ))}
              </ul>
            )}
          </CappedList>
        </div>
      )}
      {result.skipped.length > 0 && (
        <CappedList items={result.skipped} limit={ROWS_VISIBLE}>
          {(visible) => (
            <ul className={`text-xs ${errorMessageTextClass()} space-y-1`}>
              {visible.map((row, i) => (
                <li key={i}>
                  {row.line}행: {row.reason}
                </li>
              ))}
            </ul>
          )}
        </CappedList>
      )}
      {onUndo && result.created_ids.length > 0 && (
        <button
          type="button"
          onClick={onUndo}
          className={`inline-flex items-center ${TOUCH_TARGET_MIN_HEIGHT} text-xs ${errorMessageTextClass()} hover:underline`}
        >
          방금 가져온 {result.created_ids.length}건 되돌리기
        </button>
      )}
    </div>
  );
}
