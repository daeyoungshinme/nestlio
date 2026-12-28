import { Link } from "react-router-dom";
import { ChevronRight, Crown, Flame, Heart, Landmark, Target } from "lucide-react";
import EmptyState from "@/components/common/EmptyState";
import ErrorState from "@/components/common/ErrorState";
import SkeletonCard from "@/components/common/SkeletonCard";
import GoalProgressCard, { type GoalProgressCardBadge } from "@/components/financialPlan/GoalProgressCard";
import SavingsTrendSparkline from "@/components/dashboard/SavingsTrendSparkline";
import { ROUTES, goalDetailLink } from "@/constants/routes";
import { useThemeStore } from "@/stores/themeStore";
import {
  goalDeadlineBadgeStyle,
  progressStatusBadgeClass,
  progressStatusLabel,
  savingsStreakBadgeStyle,
} from "@/utils/colors";
import { capSpendStatus, capSpendSummary, computeCardStatus, formatDday, isCapChallenge } from "@/utils/goalStatus";
import { formatKrw, formatKrwCompact, formatYearMonth } from "@/utils/format";
import type { CoupleContribution } from "@/utils/contribution";
import type { FinancialGoalOut, NotificationReactionOut } from "@/types";
import { TOUCH_TARGET_COMPACT_MOBILE_ONLY, TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";

interface Props {
  goal: FinancialGoalOut | null;
  /** 목표 목록(bootstrap) 상태 — 불러오는 중·실패를 "아직 목표가 없어요"로 보이지 않게 따로 그린다. */
  goalsStatus: "loading" | "error" | "ready";
  onRetryGoals: () => void;
  streakMonths: number;
  /** 이번 달 목표 페이스 코칭 문구(goal_pace) — 목표 맥락 안에서 보여주는 게 가장 자연스러워 여기로 모았다. */
  paceMessage: string | null;
  netWorth: number | null;
  couplePhotoUrl: string | null;
  /** 배우자가 최근 목표 마일스톤 알림에 남긴 응원 — "서로 동기부여"를 홈 첫 화면에서 보이게 한다. */
  partnerCheer: NotificationReactionOut | null;
  savingsTrend: { year_month: string; savings: number }[];
  /** 이번 달 부부가 함께 모은 돈과 저축 리더(구 "함께 모은 돈" 카드를 한 줄로 흡수). 월초엔 회고 카드가 대신해 null. */
  contribution: CoupleContribution | null;
}

/** 홈 최상단 "우리 목표는 어디쯤?" 카드. 구 대시보드의 부부 사진 배너 + 목표 카드 + 순자산 카드를 한 장으로
 * 합쳤다: 사진은 작은 아바타로, 순자산은 한 줄 칩(자산 탭 링크)으로 줄이고, 목표 진행·연속 달성·배우자 응원을
 * 가장 크게 보여준다. */
export default function HomeGoalHero({
  goal,
  goalsStatus,
  onRetryGoals,
  streakMonths,
  paceMessage,
  netWorth,
  couplePhotoUrl,
  partnerCheer,
  savingsTrend,
  contribution,
}: Props) {
  const isDark = useThemeStore((s) => s.isDark);

  const header = (
    <div className="flex items-center justify-between gap-2 mb-3">
      <div className="flex items-center gap-2 min-w-0">
        {couplePhotoUrl ? (
          <img src={couplePhotoUrl} alt="부부 사진" className="h-9 w-9 rounded-full object-cover shrink-0" />
        ) : (
          <span className="h-9 w-9 rounded-full bg-primary-50 dark:bg-primary-950 flex items-center justify-center shrink-0">
            <Heart size={16} className="text-primary-500" aria-hidden="true" />
          </span>
        )}
        <span className="text-sm font-semibold text-gray-700 dark:text-gray-300">우리 부부 목표</span>
      </div>
      {netWorth !== null && (
        <Link
          to={ROUTES.accounts}
          className={`flex items-center gap-1 rounded-full bg-gray-100 dark:bg-gray-800 px-3 ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} text-xs font-medium text-gray-600 dark:text-gray-300 hover:bg-gray-200 dark:hover:bg-gray-700`}
          title={`순자산 ${formatKrw(netWorth)}`}
        >
          <Landmark size={12} aria-hidden="true" />
          순자산 {formatKrwCompact(netWorth)}
          <ChevronRight size={12} aria-hidden="true" />
        </Link>
      )}
    </div>
  );

  if (goalsStatus !== "ready") {
    return (
      <div className="card">
        {header}
        {goalsStatus === "loading" ? (
          <SkeletonCard rows={3} bare />
        ) : (
          <ErrorState message="목표를 불러오지 못했어요." compact onRetry={onRetryGoals} />
        )}
      </div>
    );
  }

  if (!goal) {
    return (
      <div className="card">
        {header}
        <Link to={ROUTES.goals} className="block">
          <EmptyState
            icon={Target}
            title="아직 목표가 없어요"
            description="부부가 함께 이룰 첫 재무목표를 세워보세요"
            compact
          />
        </Link>
      </div>
    );
  }

  const badges: GoalProgressCardBadge[] = [];
  if (goal.target_date !== null) {
    badges.push({ label: formatDday(goal.target_date), toneClassName: goalDeadlineBadgeStyle() });
  }
  const status = computeCardStatus(goal);
  badges.push({ label: progressStatusLabel(status), toneClassName: progressStatusBadgeClass(status) });
  if (streakMonths > 0) {
    badges.push({
      label: `${streakMonths}개월 연속 달성`,
      toneClassName: savingsStreakBadgeStyle(),
      icon: <Flame size={11} aria-hidden="true" />,
    });
  }

  return (
    <div className="card">
      {header}
      {/* 카드도 "응원 보내기"와 같은 목표 상세로 — 목록으로 갔다가 다시 고르는 한 단계를 없앤다. */}
      <Link to={goalDetailLink(goal.id)} className="block rounded-lg hover:bg-gray-50 dark:hover:bg-gray-800/40 transition-colors">
        <GoalProgressCard
          className="p-0! border-0! shadow-none! bg-transparent!"
          title={goal.name}
          badges={badges}
          pct={Number(goal.progress_pct)}
          barTone={isCapChallenge(goal) ? capSpendStatus(goal) : undefined}
          primaryDetail={
            // 1순위가 챌린지일 수 있다 — 상한 챌린지는 쓴 돈, 무지출 챌린지는 날 수로 센다.
            isCapChallenge(goal) ? (
              capSpendSummary(goal)
            ) : goal.kind === "challenge" && goal.challenge_metric === "no_spend_days" ? (
              <>무지출 {goal.current_days ?? 0}일 / 목표 {goal.target_days ?? 0}일</>
            ) : (
            <>
              {formatKrwCompact(Number(goal.current_amount))} / {formatKrwCompact(Number(goal.required_amount))}
              {goal.eta_year_month && ` · 예상 달성 ${formatYearMonth(goal.eta_year_month)}`}
            </>
            )
          }
          pinnedDetail={
            <>
              {paceMessage && <p>{paceMessage}</p>}
              {partnerCheer && (
                <p className="mt-1 text-primary-600 dark:text-primary-400">
                  {partnerCheer.emoji} {partnerCheer.display_name}님이 응원했어요
                  {partnerCheer.message ? ` — “${partnerCheer.message}”` : ""}
                </p>
              )}
            </>
          }
          footer={
            savingsTrend.some((row) => row.savings !== 0) ? (
              // 모바일에선 숨긴다 — 홈 첫 화면 높이를 줄이고, 같은 추세는 계획 › 실적 분석에 있다.
              <div className="hidden sm:block pt-4 border-t border-gray-100 dark:border-gray-800">
                <p className="text-xs font-medium text-gray-500 dark:text-gray-400 mb-1">
                  최근 {savingsTrend.length}개월 저축 추이
                </p>
                <div className="h-12">
                  <SavingsTrendSparkline data={savingsTrend} isDark={isDark} />
                </div>
              </div>
            ) : undefined
          }
        />
      </Link>
      <div className="mt-3 pt-3 border-t border-gray-100 dark:border-gray-800 flex items-center justify-between gap-2">
        <p className="min-w-0 text-xs text-gray-500 dark:text-gray-400">
          {contribution && contribution.total > 0 ? (
            <>
              이번 달 함께 {formatKrwCompact(contribution.total)} 모았어요
              {contribution.leaderName && (
                <span className="ml-1 inline-flex items-center gap-0.5 text-primary-600 dark:text-primary-400">
                  <Crown size={11} aria-hidden="true" />
                  {contribution.leaderName}
                </span>
              )}
            </>
          ) : (
            "서로의 노력에 한마디 남겨 주세요"
          )}
        </p>
        <Link
          to={goalDetailLink(goal.id)}
          className={`shrink-0 inline-flex items-center gap-1 rounded-full bg-primary-50 dark:bg-primary-950 px-3 ${TOUCH_TARGET_MIN_HEIGHT} text-xs font-semibold text-primary-600 dark:text-primary-400 hover:bg-primary-100 dark:hover:bg-primary-900`}
        >
          <Heart size={12} aria-hidden="true" />
          응원 보내기
        </Link>
      </div>
    </div>
  );
}
