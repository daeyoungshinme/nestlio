import { PiggyBank } from "lucide-react";
import CappedList from "@/components/common/CappedList";
import EmptyState from "@/components/common/EmptyState";
import ReviewFindingCard from "@/components/review/ReviewFindingCard";
import { ledgerCategoryLink, planViewLink, recurringManageLink } from "@/constants/routes";
import type { SavingOpportunityOut, SavingOpportunityRule, SpendingReviewOut } from "@/types";

/** 정기결제·금액 인상 후보는 결제마다 한 장이라 구독이 많으면 열 장을 넘는다 — 서버가 절감액 큰 순으로 주므로 앞 몇 장만 보인다. */
const FINDINGS_VISIBLE = 5;

const RULE_LINKS: Record<SavingOpportunityRule, { to: string; label: string }> = {
  trend_up: { to: planViewLink("이번 달"), label: "이번 달 예산 보기" },
  benchmark_excess: { to: planViewLink("이번 달"), label: "이번 달 예산 보기" },
  chronic_overrun: { to: planViewLink("이번 달"), label: "예산 다시 잡기" },
  small_frequent: { to: planViewLink("이번 달"), label: "이번 달 예산 보기" },
  subscription: { to: recurringManageLink(), label: "반복 내역 관리" },
  unregistered_recurring: { to: recurringManageLink(), label: "반복 내역으로 등록" },
  price_increase: { to: recurringManageLink(), label: "반복 내역 관리" },
};

/** "지출이 늘었다"·"자잘한 결제가 많다"처럼 카테고리 하나를 짚는 항목은 예산 화면보다 그 카테고리 거래 목록이
 * 먼저 필요하다 — 무엇에 썼는지 봐야 줄일 곳이 보인다. 예산을 다시 잡으라는 항목(chronic_overrun)과 반복 내역
 * 항목은 원래 링크를 쓴다. */
const LEDGER_FIRST_RULES = new Set<SavingOpportunityRule>(["trend_up", "benchmark_excess", "small_frequent"]);

function findingLink(item: SavingOpportunityOut, yearMonth: string): { to: string; label: string } {
  if (item.category_id != null && LEDGER_FIRST_RULES.has(item.rule_code)) {
    return { to: ledgerCategoryLink(item.category_id, yearMonth), label: "이 카테고리 지출 보기" };
  }
  return RULE_LINKS[item.rule_code];
}

export default function SpendingReviewSection({ data }: { data: SpendingReviewOut }) {
  if (data.items.length === 0) {
    return (
      <EmptyState
        icon={PiggyBank}
        title="지금은 눈에 띄게 줄일 곳이 없어요"
        description={
          data.months_analyzed === 0
            ? "비교할 이전 달 기록이 쌓이면 더 정확히 찾아드릴게요."
            : `최근 ${data.months_analyzed}개월과 비교했어요. 잘 관리하고 계세요!`
        }
        compact
      />
    );
  }
  return (
    <div className="space-y-2">
      <p className="text-xs text-gray-500 dark:text-gray-400">
        최근 {data.months_analyzed}개월 평균과 비교했어요. 금액은 줄일 수 있는 최대치가 아니라 보수적인 추정이에요.
      </p>
      <CappedList items={data.items} limit={FINDINGS_VISIBLE} unit="개">
        {(visible) =>
          visible.map((item) => (
            <ReviewFindingCard
              key={`${item.rule_code}-${item.title}`}
              severity={item.severity}
              title={item.title}
              detail={item.detail}
              saving={item.estimated_monthly_saving}
              related={item.related}
              link={findingLink(item, data.year_month)}
            />
          ))
        }
      </CappedList>
    </div>
  );
}
