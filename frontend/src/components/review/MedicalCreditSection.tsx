import { keepPreviousData, useQuery } from "@tanstack/react-query";
import CollapsibleHint from "@/components/common/CollapsibleHint";
import ProgressBar from "@/components/common/ProgressBar";
import QueryBoundary from "@/components/common/QueryBoundary";
import SkeletonCard from "@/components/common/SkeletonCard";
import { medicalCreditAdvice } from "@/components/review/medicalCreditAdvice";
import { fetchMedicalCredit } from "@/api/dashboard";
import { STALE_TIME } from "@/constants/queryConfig";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { formatKrw, pctOf } from "@/utils/format";
import type { MedicalCreditOut, MedicalCreditPersonOut } from "@/types";

/** 절감 점검 › 연말정산 — 낸 사람별 의료비와 총급여 3% 문턱, 돌려받는 세금(추정). 총급여는 카드 공제와 같은 값을 쓴다. */
export default function MedicalCreditSection({ year }: { year: number }) {
  const query = useQuery({
    queryKey: QUERY_KEYS.medicalCredit(year),
    queryFn: () => fetchMedicalCredit(year),
    staleTime: STALE_TIME.MEDIUM,
    placeholderData: keepPreviousData,
  });
  return (
    <section
      className={`card space-y-4 ${query.isPlaceholderData ? "opacity-60 transition-opacity" : ""}`}
      aria-label="의료비 세액공제"
      aria-busy={query.isPlaceholderData}
    >
      <h2 className="text-sm font-semibold text-gray-900 dark:text-gray-50">의료비 세액공제</h2>
      <QueryBoundary
        query={query}
        compact
        errorMessage="의료비 세액공제를 불러오지 못했어요."
        loadingFallback={<SkeletonCard bare rows={3} />}
      >
        {(data) => <MedicalCreditBody data={data} />}
      </QueryBoundary>
    </section>
  );
}

function MedicalCreditBody({ data }: { data: MedicalCreditOut }) {
  if (data.categories.length === 0) {
    return (
      <p className="text-sm text-gray-500 dark:text-gray-400">
        {data.year}년에 의료 카테고리로 적은 지출이 없어요. 병원비·약값을 의료 카테고리로 적으면 공제를 계산해요.
      </p>
    );
  }
  const advice = data.rule_registered && data.can_still_pay ? medicalCreditAdvice(data.people) : null;
  return (
    <>
      {data.people.map((person) => (
        <PersonRow key={person.user_id} person={person} ruleRegistered={data.rule_registered} />
      ))}
      {advice && <p className="text-sm text-gray-700 dark:text-gray-300">{advice}</p>}
      {!data.rule_registered && (
        <p className="text-sm text-gray-500 dark:text-gray-400">
          {data.year}년 귀속 공제 기준은 아직 앱에 없어요. 낸 금액만 보여드려요.
        </p>
      )}
      {Number(data.unassigned) > 0 && (
        <p className="text-xs text-gray-500 dark:text-gray-400">
          누가 냈는지 알 수 없는 의료비 {formatKrw(data.unassigned)}은 계산에서 빠졌어요. 카드나 계좌에 소유자를 정하면 들어가요.
        </p>
      )}
      <p className="text-xs text-gray-500 dark:text-gray-400">
        의료비로 센 카테고리: {data.categories.map((c) => `${c.category_name} ${formatKrw(c.amount)}`).join(", ")}
      </p>
      <CollapsibleHint summary="실손보험으로 돌려받은 돈은 빼야 해서 실제 공제가 더 작을 수 있어요.">
        <ul className="list-disc space-y-1 pl-4">
          <li>
            총급여의 3%를 넘게 낸 의료비의 16.5%(지방소득세 포함)를 돌려받는 것으로 봤어요. 낸 세금이 적으면 그만큼까지만
            돌려받아요.
          </li>
          <li>치료받은 사람이 아니라 돈을 낸 사람이 공제받아요. 맞벌이여도 배우자 병원비를 냈으면 낸 사람 몫이에요.</li>
          <li>본인 의료비는 한도가 없고, 가족 의료비는 문턱을 넘은 금액 중 1년에 700만원까지예요.</li>
          <li>미용·성형 수술, 건강기능식품, 해외 병원비는 공제되지 않아요. 같은 카테고리에 적었으면 예상보다 줄어요.</li>
          <li>난임 시술처럼 더 많이 공제되는 의료비는 따로 구분하지 못했어요.</li>
        </ul>
      </CollapsibleHint>
    </>
  );
}

function PersonRow({ person, ruleRegistered }: { person: MedicalCreditPersonOut; ruleRegistered: boolean }) {
  const { estimate } = person;
  const paid = Number(person.own_paid) + Number(person.family_paid);
  const remaining = Number(estimate?.remaining_to_threshold ?? 0);
  return (
    <div className="space-y-1">
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="text-sm font-medium text-gray-900 dark:text-gray-50">{person.display_name}</h3>
        {Number(estimate?.refund ?? 0) > 0 && (
          <p className="text-sm font-semibold text-gray-900 dark:text-gray-50">약 {formatKrw(estimate?.refund)} 돌려받아요</p>
        )}
      </div>
      {estimate && <ProgressBar pct={pctOf(paid, Number(estimate.threshold)) ?? 0} />}
      <p className="text-xs text-gray-500 dark:text-gray-400">
        낸 의료비 {formatKrw(paid)}
        {Number(person.family_paid) > 0 && `(가족 몫 ${formatKrw(person.family_paid)})`}
        {estimate &&
          ` · 문턱(총급여 3%) ${formatKrw(estimate.threshold)} · ${remaining > 0 ? `${formatKrw(remaining)} 남음` : "넘었어요"}`}
      </p>
      {!estimate && ruleRegistered && (
        <p className="text-xs text-gray-500 dark:text-gray-400">아래에 총급여를 넣으면 돌려받을 세금을 계산해요.</p>
      )}
    </div>
  );
}
