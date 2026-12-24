import CollapsibleGroup from "@/components/common/CollapsibleGroup";
import SavingsPlanProductRow from "@/components/financialPlan/SavingsPlanProductRow";
import SectionAchievementBar from "@/components/financialPlan/SectionAchievementBar";
import type { NormalizedItem } from "@/components/financialPlan/savingsPlanItems";
import type {
  SavingsProductAnnualPlanGroupOut,
  SavingsProductOut,
  SavingsProductPlanGroupOut,
  UserOut,
} from "@/types";

/** 저축 또는 투자 묶음 카드 — 묶음 달성 막대와 상품 행들. 상품이 없으면 그리지 않는다. 계획도 납입도 없는 상품은
 * 맨 아래 접힌 묶음으로 모은다(계좌가 열 개 넘으면 계획 있는 상품이 그 사이에 묻혔다). */
export default function SavingsPlanTypeGroup({
  label,
  summary,
  headerValueText,
  items,
  productById,
  users,
  yearMonth,
  year,
}: {
  label: string;
  summary: SavingsProductPlanGroupOut | SavingsProductAnnualPlanGroupOut;
  headerValueText: string;
  items: NormalizedItem[];
  productById: Map<number, SavingsProductOut>;
  users: UserOut[] | undefined;
  yearMonth: string;
  year: number;
}) {
  if (items.length === 0) return null;
  const active = items.filter((item) => !item.idle);
  const idle = items.filter((item) => item.idle);
  const renderRow = (item: NormalizedItem) => (
    <SavingsPlanProductRow
      key={item.id}
      item={item}
      product={productById.get(item.id)}
      users={users}
      yearMonth={yearMonth}
      year={year}
    />
  );
  return (
    <div className="card">
      <div className="flex items-center justify-between mb-1">
        <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300">{label}</h3>
        <span className="text-sm font-semibold text-gray-900 dark:text-gray-50">{headerValueText}</span>
      </div>
      <SectionAchievementBar label={label} summary={summary} />
      <div>
        {active.map(renderRow)}
      </div>
      {idle.length > 0 && (
        <CollapsibleGroup
          header={<span className="text-sm text-gray-500 dark:text-gray-400">계획·납입 없는 상품</span>}
          amount={`${idle.length}개`}
          defaultOpen={false}
        >
          <div>{idle.map(renderRow)}</div>
        </CollapsibleGroup>
      )}
    </div>
  );
}
