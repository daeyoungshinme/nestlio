import type { ReactNode } from "react";
import CollapsibleGroup from "@/components/common/CollapsibleGroup";
import EmptyState from "@/components/common/EmptyState";
import { sumAmounts } from "@/utils/amount";
import { groupItemsByCategory, type CategorizedItem } from "@/utils/categoryGroup";
import { CATEGORY_SWATCH_FALLBACK_COLOR } from "@/utils/colors";
import { formatKrw } from "@/utils/format";
import type { CategoryOut } from "@/types";

interface Props<T extends CategorizedItem & { id: number }> {
  items: T[];
  /** 그룹 순서의 기준(카테고리 화면의 sort_order 순). */
  categories: CategoryOut[];
  /** 그룹 합계에 쓸 금액 — 연간은 annual_target, 이번 달은 amount. */
  amountOf: (item: T) => string;
  /** 행 하나. 카테고리 그룹 안에서는 카테고리 이름을 다시 보이지 않는다(`showCategory=false`). */
  renderItem: (item: T, showCategory: boolean) => ReactNode;
}

/** 계획 섹션 패널(연간·이번 달)의 항목 목록 — 카테고리가 둘 이상이면 카테고리별 접이식 그룹(합계 포함), 하나뿐이면
 * 그냥 목록, 없으면 빈 상태. */
export default function PlanItemGroups<T extends CategorizedItem & { id: number }>({
  items,
  categories,
  amountOf,
  renderItem,
}: Props<T>) {
  const categoryGroups = groupItemsByCategory(items, categories);
  return (
    <div>
      {categoryGroups.length > 1
        ? categoryGroups.map((group) => (
            <CollapsibleGroup
              key={group.category_id ?? "uncategorized"}
              header={
                <>
                  <span
                    className="inline-block w-2 h-2 rounded-full shrink-0"
                    style={{ backgroundColor: group.category_color ?? CATEGORY_SWATCH_FALLBACK_COLOR }}
                  />
                  <span className="text-sm font-medium text-gray-700 dark:text-gray-300 truncate">
                    {group.category_name ?? "미분류"}
                  </span>
                </>
              }
              amount={formatKrw(sumAmounts(group.items, amountOf))}
              defaultOpen
            >
              {group.items.map((item) => renderItem(item, false))}
            </CollapsibleGroup>
          ))
        : items.map((item) => renderItem(item, true))}
      {items.length === 0 && <EmptyState title="등록된 항목이 없어요" compact />}
    </div>
  );
}
