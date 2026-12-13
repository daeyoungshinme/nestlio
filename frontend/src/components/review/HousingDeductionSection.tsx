import { Link } from "react-router-dom";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import CollapsibleHint from "@/components/common/CollapsibleHint";
import ProgressBar from "@/components/common/ProgressBar";
import QueryBoundary from "@/components/common/QueryBoundary";
import SkeletonCard from "@/components/common/SkeletonCard";
import { housingDeductionAdvice } from "@/components/review/housingDeductionAdvice";
import { fetchHousingDeduction } from "@/api/dashboard";
import { STALE_TIME } from "@/constants/queryConfig";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { accountsSectionLink, type AccountsSection } from "@/constants/routes";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { formatKrw, pctOf } from "@/utils/format";
import type { HousingDeductionOut, HousingDeductionPersonOut } from "@/types";

/** 절감 점검 › 연말정산 — 청약저축에 넣은 돈과 갚은 전세대출 원리금의 예상 소득공제액(추정). 총급여는 카드 공제와 같은 값을 쓴다. */
export default function HousingDeductionSection({ year }: { year: number }) {
  const query = useQuery({
    queryKey: QUERY_KEYS.housingDeduction(year),
    queryFn: () => fetchHousingDeduction(year),
    staleTime: STALE_TIME.MEDIUM,
    placeholderData: keepPreviousData,
  });
  return (
    <section
      className={`card space-y-4 ${query.isPlaceholderData ? "opacity-60 transition-opacity" : ""}`}
      aria-label="청약저축·전세대출 소득공제"
      aria-busy={query.isPlaceholderData}
    >
      <h2 className="text-sm font-semibold text-gray-900 dark:text-gray-50">청약저축·전세대출 소득공제</h2>
      <QueryBoundary
        query={query}
        compact
        errorMessage="주택 소득공제를 불러오지 못했어요."
        loadingFallback={<SkeletonCard bare rows={3} />}
      >
        {(data) => <HousingDeductionBody data={data} />}
      </QueryBoundary>
    </section>
  );
}

function HousingDeductionBody({ data }: { data: HousingDeductionOut }) {
  if (!data.has_subscription && !data.has_jeonse) {
    return (
      <div>
        <p className="text-sm text-gray-500 dark:text-gray-400">
          집이 없는 세대라면 청약저축에 넣은 돈과 갚은 전세대출 원리금의 40%를 소득에서 빼 줘요. 자산에서 표시하면 계산해
          드려요.
        </p>
        <div className="flex flex-wrap gap-x-4">
          <SectionLink section="저축·투자" label="청약저축 표시하기" />
          <SectionLink section="대출" label="전세대출 표시하기" />
        </div>
      </div>
    );
  }
  return (
    <>
      {data.people.map((person) => (
        <PersonRow
          key={person.user_id}
          person={person}
          showAdvice={data.has_subscription && (data.can_still_pay || person.estimate?.subscription_eligible === false)}
        />
      ))}
      {data.has_jeonse && data.people.every((p) => Number(p.jeonse_repaid) === 0) && (
        <div>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            {data.year}년에 갚은 거래가 아직 전세대출에 연결되지 않았어요. 자산 › 대출의 "지난 상환 연결"에서 한꺼번에
            연결하면 여기서 세요.
          </p>
          <SectionLink section="대출" label="지난 상환 연결하기" />
        </div>
      )}
      {!data.rule_registered && (
        <p className="text-sm text-gray-500 dark:text-gray-400">
          {data.year}년 귀속 공제 기준은 아직 앱에 없어요. 낸 금액만 보여드려요.
        </p>
      )}
      {Number(data.unassigned) > 0 && (
        <div>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            소유자가 공통인 청약저축·전세대출에 낸 {formatKrw(data.unassigned)}은 계산에서 빠졌어요. 공제는 명의자만 받아요.
          </p>
          <div className="flex flex-wrap gap-x-4">
            {data.has_subscription && <SectionLink section="저축·투자" label="상품 소유자 정하기" />}
            {data.has_jeonse && <SectionLink section="대출" label="대출 소유자 정하기" />}
          </div>
        </div>
      )}
      <CollapsibleHint summary="집이 없는 세대만 받을 수 있어요. 받을 수 있는 조건인지 먼저 확인해 주세요.">
        <ul className="list-disc space-y-1 pl-4">
          <li>돌려받는 세금이 아니라 소득에서 빼는 금액이에요. 두 공제를 합쳐 1년에 400만원까지예요.</li>
          <li>
            청약저축은 무주택 세대의 세대주나 그 배우자이고 총급여가 7천만원 이하일 때, 1년에 300만원 넣은 것까지 40%를
            빼 줘요. 다음 해 2월 말까지 은행에 무주택 확인서를 내야 해요.
          </li>
          <li>
            전세대출은 12월 31일에 무주택 세대의 세대주일 때(세대주가 안 받으면 세대원도) 갚은 원금과 이자의 40%를 빼 줘요.
            집 크기와 빌린 시기 조건도 있어요.
          </li>
          <li>총급여를 넣지 않았으면 청약저축 조건에 맞는 것으로 보고 계산했어요.</li>
          <li>가계부에서 이 상품·대출에 연결한 거래만 세요. 집을 살 때 받은 대출의 이자 공제는 들어 있지 않아요.</li>
        </ul>
      </CollapsibleHint>
    </>
  );
}

function SectionLink({ section, label }: { section: AccountsSection; label: string }) {
  return (
    <Link
      to={accountsSectionLink(section)}
      className={`inline-flex ${TOUCH_TARGET_MIN_HEIGHT} items-center text-sm font-medium text-primary`}
    >
      {label}
    </Link>
  );
}

function PersonRow({ person, showAdvice }: { person: HousingDeductionPersonOut; showAdvice: boolean }) {
  const { estimate } = person;
  return (
    <div className="space-y-1">
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="text-sm font-medium text-gray-900 dark:text-gray-50">{person.display_name}</h3>
        {estimate && (
          <p className="text-sm font-semibold text-gray-900 dark:text-gray-50">예상 공제액 {formatKrw(estimate.deduction)}</p>
        )}
      </div>
      {estimate && <ProgressBar pct={pctOf(Number(estimate.deduction), Number(estimate.limit)) ?? 0} />}
      <p className="text-xs text-gray-500 dark:text-gray-400">
        청약저축 {formatKrw(person.subscription_paid)} · 전세대출 상환 {formatKrw(person.jeonse_repaid)}
        {estimate && ` · 한도 ${formatKrw(estimate.limit)}`}
      </p>
      {estimate && showAdvice && (
        <p className="text-sm text-gray-700 dark:text-gray-300">{housingDeductionAdvice(estimate)}</p>
      )}
    </div>
  );
}
