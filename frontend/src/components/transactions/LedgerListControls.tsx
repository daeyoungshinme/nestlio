import { useId, useState } from "react";
import { SlidersHorizontal } from "lucide-react";
import Button from "@/components/common/Button";
import FormInput from "@/components/common/FormInput";
import Modal from "@/components/common/Modal";
import SegmentedControl from "@/components/common/SegmentedControl";
import LedgerSearchInput from "@/components/transactions/LedgerSearchInput";
import TransactionFilterBar from "@/components/transactions/TransactionFilterBar";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { ACCOUNT_FILTER_PREFIX, CARD_FILTER_PREFIX, type LedgerFilterState } from "@/hooks/useLedgerFilters";
import { useAccounts, useCards, useTags } from "@/hooks/useReferenceData";
import type { SourceFilter, UserFilter } from "@/types/ledgerFilters";
import type { CategoryOut } from "@/types";
import { activeOutlineClass } from "@/utils/colors";

/** 검색 범위 — 이번 달(달력과 같은 범위) 또는 전체 기간(서버가 최근 500건까지). */
export type SearchScope = "month" | "all";

const SCOPE_OPTIONS: { value: SearchScope; label: string }[] = [
  { value: "month", label: "이 달에서" },
  { value: "all", label: "전체 기간에서" },
];

const SOURCE_OPTIONS: { value: SourceFilter; label: string }[] = [
  { value: "all", label: "전체" },
  { value: "manual", label: "직접 입력" },
  { value: "recurring", label: "반복 거래" },
  { value: "import", label: "가져오기" },
];

interface Props {
  search: {
    input: string;
    onChange: (value: string) => void;
    scope: SearchScope;
    onScopeChange: (scope: SearchScope) => void;
  };
  filters: LedgerFilterState;
  categoryOptions: CategoryOut[];
  userOptions: { value: UserFilter; label: string }[];
}

/** 가계부 목록 위에 붙는 sticky 컨트롤 바 — 검색 입력 + "필터" 버튼. 필터(구분/지출유형/카테고리/사람/금액/결제/출처/태그)는
 * 바텀시트로 접고 버튼에 적용 개수만 보여준다. 검색어가 있으면 범위(이 달 / 전체 기간)를 고른다. */
export default function LedgerListControls({ search, filters, categoryOptions, userOptions }: Props) {
  const [showSheet, setShowSheet] = useState(false);
  const { activeCount } = filters;

  return (
    <div className="sticky top-0 z-10 -mx-3 px-3 py-2 space-y-2 bg-gray-50 dark:bg-gray-950">
      <div className="flex items-center gap-2">
        <LedgerSearchInput value={search.input} onChange={search.onChange} />

        <button
          type="button"
          onClick={() => setShowSheet(true)}
          aria-label={activeCount > 0 ? `필터, ${activeCount}개 적용됨` : "필터"}
          className={`relative flex items-center gap-1.5 shrink-0 ${TOUCH_TARGET_MIN_HEIGHT} px-3 rounded-lg border text-sm font-medium transition-colors ${
            activeCount > 0
              ? activeOutlineClass()
              : "border-gray-200 dark:border-gray-700 text-gray-600 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-800"
          }`}
        >
          <SlidersHorizontal size={16} aria-hidden="true" />
          필터{activeCount > 0 && ` ${activeCount}`}
        </button>
      </div>

      {search.input.trim() !== "" && (
        <SegmentedControl
          size="sm"
          ariaLabel="검색 범위"
          options={SCOPE_OPTIONS}
          value={search.scope}
          onChange={search.onScopeChange}
        />
      )}

      {showSheet && (
        <LedgerFilterSheet
          filters={filters}
          categoryOptions={categoryOptions}
          userOptions={userOptions}
          onClose={() => setShowSheet(false)}
        />
      )}
    </div>
  );
}

/** 필터 시트 — 열 때만 그려 결제카드·계좌 목록도 그때 읽는다. */
function LedgerFilterSheet({
  filters,
  categoryOptions,
  userOptions,
  onClose,
}: Omit<Props, "search"> & { onClose: () => void }) {
  const fieldId = useId();
  const { data: cardRows } = useCards();
  const { data: accounts } = useAccounts();
  const { data: tags } = useTags();
  const cards = (cardRows ?? []).map((row) => row.card);

  return (
    <Modal onClose={onClose} title="필터" closeOnBackdrop>
      <div className="p-5 space-y-4 overflow-y-auto">
        <TransactionFilterBar
          topFilter={filters.topFilter}
          expenseTypeFilter={filters.expenseTypeFilter}
          categoryFilter={filters.categoryFilter}
          categoryOptions={categoryOptions}
          userFilter={filters.userFilter}
          userOptions={userOptions}
          onChangeTopFilter={filters.onChangeTopFilter}
          onChangeExpenseTypeFilter={filters.onChangeExpenseTypeFilter}
          onChangeCategoryFilter={filters.onChangeCategoryFilter}
          onChangeUserFilter={filters.onChangeUserFilter}
        />

        <div className="grid grid-cols-2 gap-3">
          <FormInput
            label="최소 금액"
            type="number"
            inputMode="numeric"
            min={0}
            value={filters.amountMin}
            onChange={(e) => filters.onChangeAmountRange(e.target.value, filters.amountMax)}
          />
          <FormInput
            label="최대 금액"
            type="number"
            inputMode="numeric"
            min={0}
            value={filters.amountMax}
            onChange={(e) => filters.onChangeAmountRange(filters.amountMin, e.target.value)}
          />
        </div>

        <div>
          <label htmlFor={`${fieldId}-payment`} className={`block mb-1 font-medium ${LABEL_SM}`}>
            결제
          </label>
          <select
            id={`${fieldId}-payment`}
            className={`${INPUT_SM} w-full`}
            value={filters.paymentFilter}
            onChange={(e) => filters.onChangePaymentFilter(e.target.value)}
          >
            <option value="all">전체</option>
            {cards.length > 0 && (
              <optgroup label="카드">
                {cards.map((card) => (
                  <option key={card.id} value={`${CARD_FILTER_PREFIX}${card.id}`}>
                    {card.name}
                  </option>
                ))}
              </optgroup>
            )}
            {(accounts ?? []).length > 0 && (
              <optgroup label="계좌(카드 결제 포함)">
                {(accounts ?? []).map(({ account }) => (
                  <option key={account.id} value={`${ACCOUNT_FILTER_PREFIX}${account.id}`}>
                    {account.name}
                  </option>
                ))}
              </optgroup>
            )}
          </select>
        </div>

        {/* 태그가 하나도 없으면 칸을 숨긴다. 고른 태그가 그 사이 지워졌어도 "전체"로 돌아갈 수 있게 선택지는 목록대로 */}
        {(tags?.length ?? 0) > 0 && (
          <div>
            <label htmlFor={`${fieldId}-tag`} className={`block mb-1 font-medium ${LABEL_SM}`}>
              태그
            </label>
            <select
              id={`${fieldId}-tag`}
              className={`${INPUT_SM} w-full`}
              value={filters.tagFilter}
              onChange={(e) => filters.onChangeTagFilter(e.target.value === "all" ? "all" : Number(e.target.value))}
            >
              <option value="all">전체</option>
              {tags?.map((tag) => (
                <option key={tag.id} value={tag.id}>
                  #{tag.name}
                </option>
              ))}
            </select>
          </div>
        )}

        <div>
          <p id={`${fieldId}-source`} className={`block mb-1 font-medium ${LABEL_SM}`}>
            어디서 들어왔나
          </p>
          <SegmentedControl
            size="sm"
            layout="scroll"
            ariaLabelledBy={`${fieldId}-source`}
            options={SOURCE_OPTIONS}
            value={filters.sourceFilter}
            onChange={filters.onChangeSourceFilter}
          />
        </div>

        <div className="flex gap-2 pt-2">
          <Button variant="secondary" className="flex-1" onClick={filters.resetFilters} disabled={filters.activeCount === 0}>
            초기화
          </Button>
          <Button className="flex-1" onClick={onClose}>
            결과 보기
          </Button>
        </div>
      </div>
    </Modal>
  );
}
