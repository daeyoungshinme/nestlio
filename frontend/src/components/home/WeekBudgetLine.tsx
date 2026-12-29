import { Link } from "react-router-dom";
import { ledgerMonthLink } from "@/constants/routes";
import { TOUCH_TARGET_COMPACT_MOBILE_ONLY } from "@/constants/uiSizes";
import { useWeekBudget } from "@/hooks/useWeekBudget";
import { cautionTextClass } from "@/utils/colors";
import { weekBudgetOver, weekBudgetSentence } from "@/utils/weekBudget";

/** 홈 "이번 달 흐름"의 한 줄 — 이번 주 생활비가 얼마 남았는지(넘었으면 주의 색). 누르면 이번 달 가계부.
 * 보조 정보라 로딩 중·실패·변동비 예산이 없으면 그리지 않는다. */
export default function WeekBudgetLine({ today }: { today: string }) {
  const { data } = useWeekBudget(today);
  if (!data) return null;
  const over = weekBudgetOver(data);
  return (
    <Link
      to={ledgerMonthLink(today.slice(0, 7))}
      className={`inline-flex flex-wrap items-center gap-x-1 ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} text-xs underline-offset-2 hover:underline ${over ? cautionTextClass() : "text-gray-600 dark:text-gray-300"}`}
    >
      {weekBudgetSentence(data)}
      {data.basis === "average" && <span className="text-[11px] text-gray-500 dark:text-gray-400">(지난 3개월 평균)</span>}
    </Link>
  );
}
