import { Link } from "react-router-dom";
import { ledgerCategoryLink } from "@/constants/routes";
import { useCategories } from "@/hooks/useReferenceData";
import { currentDateIso } from "@/utils/date";
import type { FinancialGoalOut } from "@/types";

/** 가계부에서 열 달 — 오늘이 기간 안이면 이번 달, 기간이 끝났으면 종료일의 달, 시작 전이면 시작일의 달. */
export function capLedgerMonth(goal: Pick<FinancialGoalOut, "start_date" | "target_date">, today = currentDateIso()) {
  let day = today;
  if (goal.target_date && day > goal.target_date) day = goal.target_date;
  if (goal.start_date && day < goal.start_date) day = goal.start_date;
  return day.slice(0, 7);
}

/** 지출 상한 챌린지가 묶은 카테고리 — 누르면 그 카테고리의 가계부. 카테고리 목록은 쓰는 것만 와서, 묶은 뒤 쓰지 않게 된
 * 카테고리는 이름 없이 개수만 말한다. */
export default function CapCategoryLinks({ goal }: { goal: FinancialGoalOut }) {
  const { data: categories } = useCategories("expense");
  const ids = goal.category_ids ?? [];
  if (!categories || ids.length === 0) return null;
  const found = ids.map((id) => categories.find((c) => c.id === id)).filter((c) => c !== undefined);
  const missing = ids.length - found.length;
  const month = capLedgerMonth(goal);
  return (
    <p className="text-xs text-gray-500 dark:text-gray-400">
      묶은 카테고리{" "}
      {found.map((c, i) => (
        <span key={c.id}>
          {i > 0 && ", "}
          <Link to={ledgerCategoryLink(c.id, month)} className="text-primary-600 dark:text-primary-400 hover:underline">
            {c.name}
          </Link>
        </span>
      ))}
      {missing > 0 && `${found.length > 0 ? " 외 " : ""}쓰지 않는 카테고리 ${missing}개`}
    </p>
  );
}
