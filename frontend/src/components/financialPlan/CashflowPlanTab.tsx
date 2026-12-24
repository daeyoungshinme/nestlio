import type { SetStateAction } from "react";
import { useSearchParams } from "react-router-dom";
import AnnualPlanPanel from "@/components/financialPlan/AnnualPlanPanel";
import CashflowPlanMonthView from "@/components/financialPlan/CashflowPlanMonthView";
import MonthPicker from "@/components/common/MonthPicker";
import QueryBoundary from "@/components/common/QueryBoundary";
import SkeletonCard from "@/components/common/SkeletonCard";
import { currentYearMonth } from "@/utils/date";
import { useCashflowPlan, useSavingsProductsPlan } from "@/hooks/usePlanQueries";

/** `?month=`가 계획 범위의 "YYYY-MM"이면 그 달, 아니면 이번 달. */
function monthFromParam(raw: string | null): string {
  const match = raw ? /^(\d{4})-(0[1-9]|1[0-2])$/.exec(raw) : null;
  const year = match ? Number(match[1]) : 0;
  return match && year >= 2000 && year <= 2100 ? raw! : currentYearMonth();
}

/** 계획 화면 본문. 연간은 AnnualPlanPanel이 자체 쿼리로, 이번 달은 그 달 계획·저축 계획을 받은 뒤 CashflowPlanMonthView가
 * 그린다. 고른 달은 주소(`?month=`)에 둔다 — 상태로만 쥐면 가계부에 다녀오거나 뒤로가기·새로고침할 때 이번 달로 돌아갔다. */
export default function CashflowPlanTab({ view }: { view: "monthly" | "annual" }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const yearMonth = monthFromParam(searchParams.get("month"));
  const setYearMonth = (next: SetStateAction<string>) =>
    setSearchParams(
      (prev) => {
        const params = new URLSearchParams(prev);
        const value = typeof next === "function" ? next(monthFromParam(prev.get("month"))) : next;
        params.set("month", value);
        return params;
      },
      { replace: true },
    );

  // 연간 보기는 AnnualPlanPanel이 자체 쿼리를 쓴다 — 이 달 쿼리는 월 보기에서만 보낸다.
  // 달을 옮기는 동안 이전 달을 그대로 두어(keepPrevious) 전체 스켈레톤·펼친 섹션 접힘·월 선택기 사라짐을 막는다.
  const cashflowQuery = useCashflowPlan(yearMonth, { enabled: view === "monthly", keepPrevious: true });
  const savingsPlanQuery = useSavingsProductsPlan(yearMonth, { enabled: view === "monthly", keepPrevious: true });
  const switching = cashflowQuery.isPlaceholderData || savingsPlanQuery.isPlaceholderData;
  // 월 선택기는 본문(CashflowPlanMonthView) 안에 있다 — 그 달을 못 불러오면 다른 달로 돌아갈 수 있게 따로 남긴다.
  // QueryBoundary와 같은 기준(데이터가 없을 때만 실패) — 백그라운드 재조회 실패에도 켜면 선택기가 두 개 뜬다.
  const failed = [cashflowQuery, savingsPlanQuery].some((q) => q.isError && q.data === undefined);

  if (view === "annual") {
    return <AnnualPlanPanel />;
  }

  return (
    <div className="space-y-4">
      {failed && <MonthPicker yearMonth={yearMonth} onChange={setYearMonth} />}
      <QueryBoundary queries={[cashflowQuery, savingsPlanQuery]} loadingFallback={<SkeletonCard rows={6} />}>
        {() => (
          <div className={switching ? "opacity-60 transition-opacity" : undefined} aria-busy={switching}>
            <CashflowPlanMonthView
              yearMonth={yearMonth}
              setYearMonth={setYearMonth}
              data={cashflowQuery.data!}
              savingsPlanData={savingsPlanQuery.data}
            />
          </div>
        )}
      </QueryBoundary>
    </div>
  );
}
