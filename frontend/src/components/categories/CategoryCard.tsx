import Badge from "@/components/common/Badge";
import RowActionButtons from "@/components/common/RowActionButtons";
import { CATEGORY_TYPE_LABEL } from "@/components/categories/categoryTypes";
import { BENCHMARK_GROUP_LABELS } from "@/constants/benchmarkGroups";
import type { CategoryOut } from "@/types";

export default function CategoryCard({
  category,
  onEdit,
  onDeactivate,
}: {
  category: CategoryOut;
  onEdit: () => void;
  onDeactivate: () => void;
}) {
  return (
    // 모바일은 묶음 카드 안의 촘촘한 줄(구분선), sm 이상은 칸마다 카드 — 카테고리마다 카드면 기본 15개가 한 화면 반을 넘는다.
    <li className="flex items-center justify-between gap-3 px-4 py-2 max-sm:[&+&]:border-t max-sm:border-gray-100 max-sm:dark:border-gray-800 sm:card">
      <div className="min-w-0 flex items-center gap-2">
        <span
          className="w-3 h-3 rounded-full shrink-0"
          style={{ backgroundColor: category.color }}
          aria-hidden="true"
        />
        <div className="min-w-0">
          <p className="text-sm font-medium text-gray-900 dark:text-gray-50 truncate">{category.name}</p>
          <div className="flex items-center gap-1 flex-wrap">
            <Badge type={category.type} label={category.kind === "income" ? "수입" : CATEGORY_TYPE_LABEL[category.type]} />
            {category.benchmark_group && (
              <span className="text-[11px] text-gray-400 dark:text-gray-500">
                {BENCHMARK_GROUP_LABELS[category.benchmark_group]}
              </span>
            )}
          </div>
        </div>
      </div>
      <RowActionButtons onEdit={onEdit} onDelete={onDeactivate} deleteLabel="비활성화" />
    </li>
  );
}
