import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import AnnualPlanItemForm from "@/components/financialPlan/AnnualPlanItemForm";
import AnnualPlanSectionPanel from "@/components/financialPlan/AnnualPlanSectionPanel";
import PlanBalanceSummary from "@/components/plan/PlanBalanceSummary";
import PlanSectionAccordion, { type PlanSection } from "@/components/plan/PlanSectionAccordion";
import PlanYearStartWizard from "@/components/plan/PlanYearStartWizard";
import SavingsInvestmentPlanPanel from "@/components/financialPlan/SavingsInvestmentPlanPanel";
import ConfirmModal from "@/components/common/ConfirmModal";
import ErrorState from "@/components/common/ErrorState";
import Modal from "@/components/common/Modal";
import SkeletonCard from "@/components/common/SkeletonCard";
import { PLAN_ANALYSIS_SECTION, ROUTES } from "@/constants/routes";
import RangeStepper from "@/components/common/RangeStepper";
import { deleteAnnualPlanItem, upsertAnnualPlanItem } from "@/api/annualPlan";
import { useAnnualPlan, useSavingsProductsAnnualPlan } from "@/hooks/usePlanQueries";
import { useCategories, useUsers } from "@/hooks/useReferenceData";
import { SECTIONS, SAVINGS_INVESTMENT_LABEL } from "@/constants/planSections";
import { usePlanItemMutations } from "@/components/financialPlan/usePlanItemMutations";
import { pctOf } from "@/utils/format";
import { savingsInvestmentActual } from "@/utils/planTotals";
import { worseStatus } from "@/utils/colors";
import { currentYear } from "@/utils/date";
import type { AnnualPlanItemOut, CashflowSection } from "@/types";
import type { AnnualPlanItemFormValues } from "@/components/financialPlan/AnnualPlanItemForm";
import CollapsibleHint from "@/components/common/CollapsibleHint";


// 실적 분석은 recharts(gzip ~96KB)를 쓴다 — 계획 화면 기본 "이번 달" 보기도 이 패널을 import하므로 정적 import면
// 연간 보기를 열지 않아도 받아 왔다(scripts/check-bundle-size.mjs가 PlanPage 진입 청크를 지킨다).
const YearlyReportSection = lazy(() => import("@/components/plan/YearlyReportSection"));

interface ItemModalState {
  section: CashflowSection;
  item: AnnualPlanItemOut | null;
}

/** 계획 탭의 "연간" 보기 — 계획의 원본(연간계획)을 편집한다. 위에서부터 연도 이동, 빈 해면 새해 마법사
 * (PlanYearStartWizard), 수입·지출·저축 균형 요약(PlanBalanceSummary), 섹션 아코디언(PlanSectionAccordion:
 * 수입/고정/변동/비정기는 항목마다 12개월 목표금액, 저축·투자는 SavingsProduct에 붙인 연도별 월 계획 —
 * SavingsInvestmentPlanPanel), 맨 아래 실적 분석(YearlyReportSection, 구 연간리포트)이다. 이번 달 보기
 * (CashflowPlanTab)는 이 계획의 한 달 단면이다. 개별 재무목표(목표 탭)와는 별개 개념이다. */
/** `?year=`(annualPlanLink)이 계획 범위의 해면 그해, 아니면 올해. 처음 그릴 때만 읽고 이후 이동은 화면 안에서 한다. */
function initialYear(raw: string | null): number {
  const year = Number(raw);
  return raw && Number.isInteger(year) && year >= 2000 && year <= 2100 ? year : currentYear();
}

export default function AnnualPlanPanel() {
  const [searchParams, setSearchParams] = useSearchParams();
  // 해는 주소(`?year=`)에 둔다 — 상태로만 쥐면 "이번 달" 탭에 다녀오거나 뒤로가기·새로고침할 때 처음 해로 돌아갔다.
  const year = initialYear(searchParams.get("year"));
  const setYear = (next: number) =>
    setSearchParams(
      (prev) => {
        const params = new URLSearchParams(prev);
        params.set("year", String(next));
        return params;
      },
      { replace: true },
    );
  const [itemModal, setItemModal] = useState<ItemModalState | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<number | null>(null);
  const analysisRef = useRef<HTMLElement>(null);
  const scrollToAnalysis = searchParams.get("section") === PLAN_ANALYSIS_SECTION;

  // 해를 넘기면 이전 해를 흐리게 보여 주며 받는다 — 화면 전체가 스켈레톤으로 깜빡이지 않게.
  const { data, isLoading, isError, isPlaceholderData, refetch } = useAnnualPlan(year, { keepPrevious: true });
  const {
    data: savingsAnnualData,
    isLoading: savingsLoading,
    isError: savingsError,
    isPlaceholderData: savingsPlaceholder,
    refetch: refetchSavings,
  } = useSavingsProductsAnnualPlan(year, { keepPrevious: true });
  const switchingYear = isPlaceholderData || savingsPlaceholder;
  const { data: users } = useUsers();
  const { data: categories } = useCategories();

  const { upsertMutation, deleteMutation } = usePlanItemMutations(upsertAnnualPlanItem, deleteAnnualPlanItem, {
    onSaved: () => setItemModal(null),
    onDeleted: () => setDeleteTarget(null),
  });

  // 구 연간리포트 딥링크(/reports/yearly → ?section=분석)로 들어오면 데이터가 그려진 뒤 실적 분석으로 스크롤한다.
  const loaded = Boolean(data);
  useEffect(() => {
    if (scrollToAnalysis && loaded) analysisRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [scrollToAnalysis, loaded]);

  // 연도 이동은 로딩·실패 중에도 남긴다 — 없는 해로 넘어가 실패하면 되돌아갈 방법이 없었다.
  const yearNav = (
    <RangeStepper
      size="lg"
      label={`${year}년 연간계획`}
      onPrev={() => setYear(year - 1)}
      onNext={() => setYear(year + 1)}
      prevAriaLabel="이전 해"
      nextAriaLabel="다음 해"
    />
  );

  // 데이터가 있으면 백그라운드 재요청 실패여도 그대로 그린다(QueryBoundary와 같은 규칙 — 열린 항목 모달 유지).
  if ((isError && !data) || (savingsError && !savingsAnnualData)) {
    return (
      <div className="space-y-4">
        {yearNav}
        <ErrorState
          onRetry={() => {
            void refetch();
            void refetchSavings();
          }}
        />
      </div>
    );
  }
  if (isLoading || savingsLoading || !data) {
    return (
      <div className="space-y-4">
        {yearNav}
        <SkeletonCard rows={6} />
      </div>
    );
  }

  const summary = data.summary;
  const plannedSavingsInvestmentAnnualTotal = savingsAnnualData
    ? Number(savingsAnnualData.savings.annual_target) + Number(savingsAnnualData.investment.annual_target)
    : 0;
  const savingsInvestmentTargetToDate = savingsAnnualData
    ? Number(savingsAnnualData.savings.target_to_date) + Number(savingsAnnualData.investment.target_to_date)
    : 0;
  const savingsInvestmentActualTotal = savingsInvestmentActual(savingsAnnualData);
  const savingsInvestmentPct = pctOf(savingsInvestmentActualTotal, savingsInvestmentTargetToDate);
  const sections: PlanSection[] = [
    ...SECTIONS.map(({ key, label }) => {
      const sectionSummary = summary[key];
      return {
        label,
        planned: Number(sectionSummary.elapsed_months > 0 ? sectionSummary.target_to_date : sectionSummary.annual_target),
        actual: sectionSummary.elapsed_months > 0 ? Number(sectionSummary.actual) : null,
        pct: sectionSummary.pct,
        status: sectionSummary.status,
        content: (
          <AnnualPlanSectionPanel
            sectionKey={key}
            label={label}
            items={data.items.filter((i) => i.section === key)}
            sectionSummary={sectionSummary}
            users={users}
            categories={categories ?? []}
            categoryBudgetRows={data.category_budgets.filter((row) => row.type === key && Number(row.budget) > 0)}
            onAddItem={() => setItemModal({ section: key, item: null })}
            onEditItem={(item) => setItemModal({ section: key, item })}
            onDeleteItem={(item) => setDeleteTarget(item.id)}
          />
        ),
      };
    }),
    {
      label: SAVINGS_INVESTMENT_LABEL,
      planned: savingsInvestmentTargetToDate,
      actual: savingsInvestmentActualTotal,
      pct: savingsInvestmentPct,
      status: savingsAnnualData
        ? worseStatus(savingsAnnualData.savings.status, savingsAnnualData.investment.status)
        : null,
      content: <SavingsInvestmentPlanPanel yearMonth={`${year}-01`} initialViewMode="올해 누적" showViewToggle={false} />,
    },
  ];

  const handleSubmitItem = (values: AnnualPlanItemFormValues) => {
    if (!itemModal) return;
    const { section, item } = itemModal;
    const sectionCount = data.items.filter((i) => i.section === section).length;
    upsertMutation.mutate({
      id: item?.id ?? null,
      year,
      section,
      owner_user_id: values.owner_user_id || null,
      name: values.name,
      category_id: values.category_id ? Number(values.category_id) : null,
      sort_order: item?.sort_order ?? sectionCount,
      start_month: values.start_month,
      end_month: values.end_month,
      monthly_targets: values.monthly_targets,
    });
  };

  return (
    <div className="space-y-4">
      {yearNav}

      {/* 받는 동안은 이전 해 데이터라 편집·마법사를 막는다(저장하면 엉뚱한 해의 정렬 순서가 들어간다). */}
      <div
        className={`space-y-4 transition-opacity ${switchingYear ? "opacity-50 pointer-events-none" : ""}`}
        aria-busy={switchingYear}
      >
        {!switchingYear && data.items.length === 0 && <PlanYearStartWizard year={year} />}

        <PlanBalanceSummary
          periodLabel={`${year}년`}
          income={Number(summary.income.annual_target)}
          expense={Number(summary.expense_total)}
          savingsPlanned={savingsAnnualData ? plannedSavingsInvestmentAnnualTotal : null}
        />

        <PlanSectionAccordion sections={sections} />

        <CollapsibleHint summary="섹션마다 올해 지금까지의 목표 대비 실적이에요.">
          여기서 입력한 월별 금액이 곧 "이번 달" 계획이고, 이번 달 화면에서 조정한 금액도 여기에 그대로 반영돼요. 개별
          재무목표 진행은{" "}
          <Link to={ROUTES.goals} className="font-semibold underline hover:no-underline">
            목표 탭
          </Link>
          에서 확인해요.
        </CollapsibleHint>
      </div>

      <section ref={analysisRef} className="space-y-4 scroll-mt-16">
        <h2 className="text-base font-bold text-gray-900 dark:text-gray-50">{year}년 실적 분석</h2>
        <Suspense fallback={<SkeletonCard />}>
          <YearlyReportSection year={year} />
        </Suspense>
      </section>

      {itemModal && (
        <Modal
          onClose={() => setItemModal(null)}
          title={`${SECTIONS.find((s) => s.key === itemModal.section)?.label} 항목 ${itemModal.item ? "수정" : "추가"}`}
        >
          <div className="p-6 overflow-y-auto">
            <AnnualPlanItemForm
              year={year}
              section={itemModal.section}
              users={users}
              categories={categories ?? []}
              initialValues={
                itemModal.item
                  ? {
                      name: itemModal.item.name,
                      owner_user_id: itemModal.item.owner_user_id ?? "",
                      category_id: itemModal.item.category_id !== null ? String(itemModal.item.category_id) : "",
                      start_month: itemModal.item.start_month,
                      end_month: itemModal.item.end_month,
                      monthly_targets: itemModal.item.monthly_targets,
                    }
                  : undefined
              }
              submitLabel={itemModal.item ? "저장" : "추가"}
              submitting={upsertMutation.isPending}
              onSubmit={handleSubmitItem}
            />
          </div>
        </Modal>
      )}

      {deleteTarget !== null && (
        <ConfirmModal
          message="이 항목을 삭제할까요?"
          loading={deleteMutation.isPending}
          onConfirm={() => deleteMutation.mutate(deleteTarget)}
          onCancel={() => setDeleteTarget(null)}
        />
      )}
    </div>
  );
}
