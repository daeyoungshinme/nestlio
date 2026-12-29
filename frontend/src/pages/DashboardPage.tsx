import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import CoachingInsights from "@/components/home/CoachingInsights";
import JobsFailingBanner from "@/components/home/JobsFailingBanner";
import JobsStaleBanner from "@/components/home/JobsStaleBanner";
import SavingsReviewLinkCard from "@/components/review/SavingsReviewLinkCard";
import HomeGoalHero from "@/components/home/HomeGoalHero";
import AllowanceCard from "@/components/home/AllowanceCard";
import HomeCardTargetCard from "@/components/home/HomeCardTargetCard";
import HomeLowBalanceCard from "@/components/home/HomeLowBalanceCard";
import HomeMaturityCard from "@/components/home/HomeMaturityCard";
import HomeMonthCloseCard from "@/components/home/HomeMonthCloseCard";
import HomeNoticeList from "@/components/home/HomeNoticeList";
import HomeUpcomingExpenseCard from "@/components/home/HomeUpcomingExpenseCard";
import EstimatedAmountCard from "@/components/transactions/EstimatedAmountCard";
import HomeQuestionsCard from "@/components/home/HomeQuestionsCard";
import HomeGiftFollowupLine from "@/components/home/HomeGiftFollowupLine";
import HomeSettlementCard from "@/components/home/HomeSettlementCard";
import MonthFlowCard from "@/components/home/MonthFlowCard";
import MonthOutlook from "@/components/home/MonthOutlook";
import MonthPaceLine from "@/components/home/MonthPaceLine";
import NoSpendLine from "@/components/home/NoSpendLine";
import WeekBudgetLine from "@/components/home/WeekBudgetLine";
import EntryGapLine from "@/components/home/EntryGapLine";
import MonthlyRetrospectiveCard from "@/components/dashboard/MonthlyRetrospectiveCard";
import TodayScheduleCard from "@/components/dashboard/TodayScheduleCard";
import TodoCard from "@/components/dashboard/TodoCard";
import InvestSurplusCard from "@/components/dashboard/InvestSurplusCard";
import SkeletonCard from "@/components/common/SkeletonCard";
import ErrorState from "@/components/common/ErrorState";
import QueryBoundary from "@/components/common/QueryBoundary";
import Modal from "@/components/common/Modal";
import QuickAddFab from "@/components/common/QuickAddFab";
import TransactionForm from "@/components/transactions/TransactionForm";
import { fetchDashboard } from "@/api/dashboard";
import { useAuthStore } from "@/stores/authStore";
import { useCreateTransaction } from "@/hooks/useInvalidateTransactionRelated";
import { useNotifications } from "@/hooks/useNotifications";
import { useCatchUpRefresh } from "@/hooks/useCatchUpRefresh";
import { useAccounts, useCategories, useDashboardBootstrap, useMe } from "@/hooks/useReferenceData";
import { useCashflowPlan, useSavingsProductsPlan } from "@/hooks/usePlanQueries";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { toDateIso, yearMonthOfDate } from "@/utils/date";
import { estimateGoalAcceleration } from "@/utils/goalAcceleration";
import { extractErrorMessage } from "@/utils/error";
import { toast } from "@/utils/toast";
import { findGrowlioInvestmentLink } from "@/constants/growlio";
import type { HomeCardId, SavingsProductOut } from "@/types";
import { latestPartnerCheer } from "@/utils/cheers";
import { pinHouseholdGoalsFirst } from "@/utils/goalSort";
import { coupleContribution } from "@/utils/contribution";

/** 월초 며칠 동안은 지난달 회고를 맨 위에 올린다 — 그 외엔 새 달의 진행이 더 중요하다. */
const RETROSPECTIVE_DAYS = 7;

/** 홈 — "오늘 우리 목표는 어디쯤?"을 한 화면에 답한다. 위에서부터:
 *   ⓪ (월초 7일) 지난달 회고(부부 기여·저축 리더 포함)
 *   ① 목표 히어로(대표 목표 = 순자산 목표 우선, 연속 달성·배우자 응원·순자산 칩·이번 달 함께 모은 돈·응원 보내기)
 *   ② 이번 달 흐름(앞으로 쓸 수 있는 돈 + 5개 축 미니 막대 + 남은 여유자금 → 저축·투자 기록)
 *   ③ 오늘 일정·다가오는 고정 수입/지출, 우리 할일  ④ 각자 용돈  ⑤ 코칭 상위 2개(부부별 증가 지출 포함)·바로가기
 * 구 "지출 줄이기"·"함께 모은 돈" 카드는 각각 코칭·히어로/회고로 흡수했다.
 * 구 대시보드의 오늘/이번주/이번달 기간 탭은 없앴다(홈은 늘 이번 달 — 날짜별 내역은 가계부가 담당). 순자산 상세
 * 카드·결제수단 카드·수입/지출 요약카드는 각각 자산 탭·가계부·계획 탭과 겹쳐 뺐다. */
export default function DashboardPage() {
  const [showQuickAdd, setShowQuickAdd] = useState(false);
  const [quickAddPrefill, setQuickAddPrefill] = useState<Record<string, string> | null>(null);
  // 렌더 중 new Date()는 비순수 호출이라(oxlint) 기준 시각을 상태로 잡는다. 홈 화면 앱은 다음 날 아침에 다시 열어도
  // 언마운트되지 않으므로, 화면이 다시 보일 때 날짜가 바뀌었으면 기준 시각을 새로 잡는다(오늘 일정·할일·월초 회고·이번 달).
  const [mountedAt, setMountedAt] = useState(() => new Date());
  useEffect(() => {
    const refreshIfNewDay = () => {
      if (document.visibilityState !== "visible") return;
      const now = new Date();
      setMountedAt((prev) => (toDateIso(prev) === toDateIso(now) ? prev : now));
    };
    document.addEventListener("visibilitychange", refreshIfNewDay);
    window.addEventListener("focus", refreshIfNewDay);
    return () => {
      document.removeEventListener("visibilitychange", refreshIfNewDay);
      window.removeEventListener("focus", refreshIfNewDay);
    };
  }, []);
  // 같은 기준 시각에서 뽑는다 — 렌더마다 currentYearMonth()를 다시 부르면 자정·월말을 넘긴 채 열어 둔 화면에서
  // 쿼리 키(달)와 mountedAt 기반 계산이 서로 다른 달을 가리킨다.
  const yearMonth = yearMonthOfDate(mountedAt);
  const today = toDateIso(mountedAt);

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: QUERY_KEYS.dashboard(yearMonth),
    queryFn: () => fetchDashboard(yearMonth),
  });
  // 계획 탭과 같은 쿼리 키 — 두 탭을 오가도 캐시를 재사용한다.
  const planQuery = useCashflowPlan(yearMonth);
  const savingsPlanQuery = useSavingsProductsPlan(yearMonth);
  const { data: notifications } = useNotifications();
  const { data: me } = useMe();
  // settings/net-worth/financial-goals/savings-products/users를 한 요청으로 묶어서 가져온다.
  const bootstrap = useDashboardBootstrap();
  useCatchUpRefresh(bootstrap.data?.catch_up_scheduled);
  const goals = bootstrap.data?.goals;
  const savingsProducts = bootstrap.data?.savings_products;
  const users = bootstrap.data?.users;
  const netWorth = bootstrap.data?.net_worth;
  // 빠른 추가 모달의 입력 양식을 채우는 참조 데이터.
  const categoriesQuery = useCategories(undefined, { enabled: showQuickAdd });
  const accountsQuery = useAccounts({ enabled: showQuickAdd });
  const currentUserId = useAuthStore((s) => s.userId);

  const createMutation = useCreateTransaction(() => {
    setShowQuickAdd(false);
    setQuickAddPrefill(null);
    toast("내역을 추가했습니다.", "success");
  });

  const closeQuickAdd = () => {
    setShowQuickAdd(false);
    setQuickAddPrefill(null);
  };

  // 여유자금 카드에서 "저축 기록" — 빠른 추가 모달을 그 상품·금액으로 미리 채워 연다. growlio 연동 상품이면
  // 저장 시 growlio 입금에도 반영된다.
  const recordInvestment = (product: SavingsProductOut, amount: string) => {
    setQuickAddPrefill({
      transaction_date: today,
      type: "expense",
      amount,
      savings_product_id: String(product.id),
    });
    setShowQuickAdd(true);
  };

  // 데이터가 있으면 백그라운드 재요청 실패여도 그대로 그린다(QueryBoundary와 같은 규칙 — 열린 빠른 입력 모달 유지).
  if (isError && !data) {
    return (
      <ErrorState message={extractErrorMessage(error, "홈 정보를 불러오지 못했습니다.")} onRetry={() => void refetch()} />
    );
  }

  if (isLoading || !data) {
    return (
      <div className="space-y-4">
        <SkeletonCard rows={3} />
        <SkeletonCard rows={4} />
      </div>
    );
  }

  // 부부 통합 목표, 그다음 순자산 목표가 있으면 홈 대표 목표로 우선한다.
  const goalsByPriority = pinHouseholdGoalsFirst((goals ?? []).slice().sort((a, b) => a.priority - b.priority));
  const topGoal = goalsByPriority[0] ?? null;
  // 여유자금으로 앞당길 수 있는 목표는 "growlio 연동된 목표 중 1순위" — 연동 안 된 목표는 투자로 앞당길 방법이 없다.
  const accelerationGoal = goalsByPriority.find((g) => findGrowlioInvestmentLink(g, savingsProducts ?? []));
  const accelerationLink = accelerationGoal ? findGrowlioInvestmentLink(accelerationGoal, savingsProducts ?? []) : null;
  const acceleration = accelerationGoal
    ? estimateGoalAcceleration(
        accelerationGoal.required_amount,
        accelerationGoal.current_amount,
        accelerationGoal.months_remaining,
        accelerationGoal.suggested_monthly_amount,
        data.investable_surplus,
      )
    : null;
  const paceMessage = data.insights.find((i) => i.rule_code === "goal_pace")?.message ?? null;
  // 설정 › 내 홈 화면에서 끈 카드는 그리지 않는다(쿼리도 안 함). 구 캐시엔 칸이 없을 수 있다.
  const hidden = new Set(bootstrap.data?.settings.home_hidden_cards ?? []);
  const shows = (card: HomeCardId) => !hidden.has(card);
  const showRetrospective = mountedAt.getDate() <= RETROSPECTIVE_DAYS && shows("retrospective");

  return (
    <div className="space-y-4">
      {bootstrap.data?.jobs_stale && <JobsStaleBanner />}
      {!bootstrap.data?.jobs_stale && bootstrap.data?.failing_jobs && <JobsFailingBanner jobs={bootstrap.data.failing_jobs} />}
      {showRetrospective && <MonthlyRetrospectiveCard yearMonth={yearMonth} />}
      <HomeNoticeList>
        <EstimatedAmountCard row />
        {shows("settlement") && <HomeSettlementCard yearMonth={yearMonth} users={users} meId={me?.id} />}
        {shows("questions") && <HomeQuestionsCard users={users} meId={me?.id} />}
        {shows("gift_followup") && <HomeGiftFollowupLine today={today} />}
        {shows("low_balance") && <HomeLowBalanceCard today={today} />}
        {shows("maturity") && <HomeMaturityCard products={savingsProducts} today={today} />}
        {shows("card_target") && <HomeCardTargetCard today={today} />}
        {shows("upcoming_expense") && <HomeUpcomingExpenseCard today={today} />}
        {shows("month_close") && <HomeMonthCloseCard today={today} />}
      </HomeNoticeList>

      <HomeGoalHero
        goal={topGoal}
        goalsStatus={goals !== undefined ? "ready" : bootstrap.isError ? "error" : "loading"}
        onRetryGoals={() => void bootstrap.refetch()}
        streakMonths={data.savings_streak_months}
        paceMessage={paceMessage}
        netWorth={netWorth ? Number(netWorth.current.net_worth) : null}
        couplePhotoUrl={bootstrap.data?.settings.couple_photo_url ?? null}
        partnerCheer={latestPartnerCheer(notifications, me?.id)}
        savingsTrend={data.trend.map((row) => ({
          year_month: row.year_month,
          savings: Number(row.income) - Number(row.expense),
        }))}
        contribution={showRetrospective ? null : coupleContribution(data.owner_totals)}
      />

      <MonthFlowCard
        plan={planQuery.data}
        planError={planQuery.isError || savingsPlanQuery.isError}
        onRetryPlan={() => {
          void planQuery.refetch();
          void savingsPlanQuery.refetch();
        }}
        savingsPlan={savingsPlanQuery.data}
        header={
          <>
            <MonthOutlook today={today} />
            <MonthPaceLine today={today} />
            <WeekBudgetLine today={today} />
            <NoSpendLine today={today} />
            <EntryGapLine lastRecordedOn={data.last_recorded_on} today={today} onAdd={() => setShowQuickAdd(true)} />
          </>
        }
        footer={
          <InvestSurplusCard
            embedded
            surplusAllocation={data.surplus_allocation}
            investmentProducts={savingsProducts ?? []}
            onRecordInvestment={recordInvestment}
            topGoalGrowlioAccountId={accelerationLink}
            topGoalAcceleration={acceleration}
          />
        }
      />

      {/* 그날 할 일은 돈 요약 바로 다음 — 코칭·바로가기(12월엔 네 줄) 아래로 밀리면 스크롤 끝에서야 보인다 */}
      {shows("today_schedule") && <TodayScheduleCard day={today} users={users} />}

      {shows("todos") && <TodoCard day={today} users={users} />}

      {shows("allowance") && <AllowanceCard meId={me?.id} yearMonth={yearMonth} />}

      {shows("coaching") && <CoachingInsights insights={data.insights} ownerOverspend={data.owner_overspend_highlights} />}

      {shows("review_links") && (
        <SavingsReviewLinkCard planYearToStart={data.plan_year_to_start ?? null} yearMonth={yearMonth} />
      )}

      <QuickAddFab onClick={() => setShowQuickAdd(true)} />

      {showQuickAdd && (
        <Modal onClose={closeQuickAdd} title={quickAddPrefill ? "여유자금 저축 기록" : "내역 추가"}>
          <div className="p-6 overflow-y-auto">
            <QueryBoundary
              queries={[categoriesQuery, accountsQuery, bootstrap]}
              loadingFallback={<SkeletonCard rows={4} />}
              errorMessage="입력 양식을 불러오지 못했습니다."
            >
              {() => (
                <TransactionForm
                  categories={categoriesQuery.data!}
                  accounts={accountsQuery.data!}
                  savingsProducts={bootstrap.data!.savings_products}
                  users={bootstrap.data!.users}
                  currentUserId={currentUserId ?? undefined}
                  isNew
                  submitLabel="추가"
                  submitting={createMutation.isPending}
                  initialValues={quickAddPrefill ?? { transaction_date: today }}
                  onSubmit={(payload) => createMutation.mutateAsync(payload)}
                />
              )}
            </QueryBoundary>
          </div>
        </Modal>
      )}
    </div>
  );
}
