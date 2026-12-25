import { useId, useState } from "react";
import { Link } from "react-router-dom";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import AmountInput from "@/components/common/AmountInput";
import Button from "@/components/common/Button";
import CollapsibleHint from "@/components/common/CollapsibleHint";
import ProgressBar from "@/components/common/ProgressBar";
import QueryBoundary from "@/components/common/QueryBoundary";
import SegmentedControl from "@/components/common/SegmentedControl";
import SkeletonCard from "@/components/common/SkeletonCard";
import { cardDeductionAdvice, defaultDeductionYear } from "@/components/review/cardDeductionAdvice";
import HousingDeductionSection from "@/components/review/HousingDeductionSection";
import MedicalCreditSection from "@/components/review/MedicalCreditSection";
import PensionCreditSection from "@/components/review/PensionCreditSection";
import TaxSimplifiedSection from "@/components/review/TaxSimplifiedSection";
import { fetchCardDeduction } from "@/api/dashboard";
import { setCardDeductionProfiles } from "@/api/settings";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";
import { STALE_TIME } from "@/constants/queryConfig";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { accountsSectionLink } from "@/constants/routes";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { currentYear, currentYearMonth } from "@/utils/date";
import { cautionCalloutClass, cautionCalloutTextClass } from "@/utils/colors";
import { formatDate, formatKrw, pctOf, toAmountInputValue } from "@/utils/format";
import { invalidateKeys } from "@/utils/queryClient";
import { toast } from "@/utils/toast";
import type { CardDeductionOut, CardDeductionPersonOut, CardDeductionUsageOut } from "@/types";

/** 절감 점검 › 연말정산 — 홈택스 간소화 대조(TaxSimplifiedSection), 연금저축·IRP 세액공제(PensionCreditSection), 청약저축·전세대출 소득공제(HousingDeductionSection), 의료비 세액공제(MedicalCreditSection), 카드 명의자별 사용 누계, 총급여 25% 문턱, 예상 공제액(추정). */
export default function CardDeductionSection() {
  const [year, setYear] = useState(() => defaultDeductionYear(currentYearMonth()));
  const thisYear = currentYear();
  const query = useQuery({
    queryKey: QUERY_KEYS.cardDeduction(year),
    queryFn: () => fetchCardDeduction(year),
    staleTime: STALE_TIME.MEDIUM,
    placeholderData: keepPreviousData,
  });

  return (
    <div className="space-y-3">
      <SegmentedControl
        ariaLabel="귀속연도"
        options={[thisYear - 1, thisYear].map((y) => ({ value: y, label: `${y}년` }))}
        value={year}
        onChange={setYear}
      />
      <TaxSimplifiedSection year={year} />
      <PensionCreditSection year={year} />
      <HousingDeductionSection year={year} />
      <MedicalCreditSection year={year} />
      <QueryBoundary query={query} errorMessage="연말정산 점검을 불러오지 못했어요." loadingFallback={<SkeletonCard rows={4} />}>
        {(data) => (
          <div
            className={`space-y-3 ${query.isPlaceholderData ? "opacity-60 transition-opacity" : ""}`}
            aria-busy={query.isPlaceholderData}
          >
            <CardDeductionResult data={data} />
            {/* 저장된 값이 바뀔 때만 폼을 새로 그린다(AllowanceSection과 같은 이유). */}
            <ProfileForm key={data.people.map((p) => `${p.user_id}:${p.salary}:${p.children}`).join("|")} people={data.people} />
          </div>
        )}
      </QueryBoundary>
    </div>
  );
}

function CardDeductionResult({ data }: { data: CardDeductionOut }) {
  const { unassigned } = data;
  const unassignedCard = Number(unassigned.credit) + Number(unassigned.debit);
  return (
    <>
      {!data.rule_registered && (
        <div className={`rounded-lg ${cautionCalloutClass()} px-3 py-2`}>
          <p className={`text-sm ${cautionCalloutTextClass()}`}>
            {data.year}년 귀속 공제 기준은 아직 앱에 없어요. 사용액만 보여드려요.
          </p>
        </div>
      )}
      {data.people.map((person) => (
        <PersonCard key={person.user_id} person={person} ruleRegistered={data.rule_registered} />
      ))}
      {unassignedCard > 0 && (
        <div className="card space-y-2">
          <h2 className="text-sm font-semibold text-gray-900 dark:text-gray-50">명의 미지정 {formatKrw(unassignedCard)}</h2>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            공제는 카드 명의자 기준이라 이 금액은 두 사람 계산에서 빠졌어요. 카드에 소유자를 정하고, 카드를 고르지 않은 거래는
            카드나 쓴 사람을 골라 주세요.
          </p>
          <Link to={accountsSectionLink("계좌")} className={`inline-flex ${TOUCH_TARGET_MIN_HEIGHT} items-center text-sm font-medium text-primary`}>
            카드 소유자 정하기
          </Link>
        </div>
      )}
      <CollapsibleHint
        summary={`${formatDate(data.as_of)}까지 가계부 기준 추정치예요. 실제 금액은 국세청 간소화 자료가 기준이에요.`}
      >
        <ul className="list-disc space-y-1 pl-4">
          <li>총급여의 25%를 넘게 쓴 돈부터 신용카드 15%, 체크카드 30%를 공제액으로 봤어요. 돌려받는 세금이 아니라 소득에서 빼는 금액이에요.</li>
          <li>현금·계좌이체는 현금영수증을 받은 것만 공제돼 예상액에 넣지 않았어요.</li>
          <li>전통시장·대중교통·문화비의 추가 공제는 빠져 있어 실제 공제가 더 클 수 있어요.</li>
          <li>제외 항목은 카테고리 이름으로 짐작했어요. 해외 결제·상품권·자동차 구입처럼 카테고리로 알 수 없는 제외 항목은 걸러내지 못해요.</li>
        </ul>
      </CollapsibleHint>
    </>
  );
}

function PersonCard({ person, ruleRegistered }: { person: CardDeductionPersonOut; ruleRegistered: boolean }) {
  const { estimate, usage } = person;
  const used = Number(usage.credit) + Number(usage.debit);
  return (
    <section className="card space-y-3" aria-label={`${person.display_name} 연말정산`}>
      <h2 className="text-sm font-semibold text-gray-900 dark:text-gray-50">{person.display_name}</h2>
      {estimate ? (
        <>
          <div>
            <p className="text-xs text-gray-500 dark:text-gray-400">예상 공제액</p>
            <p className="mt-1 text-2xl font-bold text-gray-900 dark:text-gray-50">{formatKrw(estimate.deduction)}</p>
            <p className="text-xs text-gray-500 dark:text-gray-400">기본 한도 {formatKrw(estimate.limit)}</p>
          </div>
          <div className="space-y-1">
            <ProgressBar pct={pctOf(used, Number(estimate.threshold)) ?? 0} />
            <p className="text-xs text-gray-500 dark:text-gray-400">
              문턱(총급여 25%) {formatKrw(estimate.threshold)} ·{" "}
              {Number(estimate.remaining_to_threshold) > 0 ? `${formatKrw(estimate.remaining_to_threshold)} 남음` : "넘었어요"}
            </p>
          </div>
          <p className="text-sm text-gray-700 dark:text-gray-300">{cardDeductionAdvice(estimate)}</p>
        </>
      ) : (
        ruleRegistered && (
          <p className="text-sm text-gray-500 dark:text-gray-400">아래에 총급여를 넣으면 예상 공제액을 계산해요.</p>
        )
      )}
      <UsageRows usage={usage} />
    </section>
  );
}

function UsageRows({ usage }: { usage: CardDeductionUsageOut }) {
  const rows = [
    ["신용카드", usage.credit],
    ["체크카드", usage.debit],
    ["현금·이체 등(계산 제외)", usage.cash],
  ] as const;
  return (
    <div className="space-y-2 border-t border-gray-100 pt-3 dark:border-gray-800">
      <dl className="space-y-1 text-sm">
        {rows.map(([label, amount]) => (
          <div key={label} className="flex justify-between gap-2">
            <dt className="text-gray-500 dark:text-gray-400">{label}</dt>
            <dd className="font-medium text-gray-900 dark:text-gray-50">{formatKrw(amount)}</dd>
          </div>
        ))}
      </dl>
      {usage.excluded.length > 0 && (
        <p className="text-xs text-gray-500 dark:text-gray-400">
          공제 제외로 보고 뺀 카드 결제 {formatKrw(usage.excluded_total)}:{" "}
          {usage.excluded.map((e) => `${e.category_name} ${formatKrw(e.amount)}`).join(", ")}
        </p>
      )}
    </div>
  );
}

const CHILDREN_OPTIONS = [0, 1, 2] as const;

function ProfileForm({ people }: { people: CardDeductionPersonOut[] }) {
  const queryClient = useQueryClient();
  const fieldId = useId();
  const [draft, setDraft] = useState(() =>
    people.map((p) => ({
      user_id: p.user_id,
      salary: Number(p.salary) > 0 ? toAmountInputValue(p.salary) : "",
      children: p.children,
    })),
  );
  const update = (userId: string, patch: { salary?: string; children?: number }) =>
    setDraft((rows) => rows.map((r) => (r.user_id === userId ? { ...r, ...patch } : r)));
  const mutation = useMutation({
    mutationFn: setCardDeductionProfiles,
    onSuccess: () => {
      invalidateKeys(queryClient, [QUERY_KEYS.cardDeductionAll]);
      toast("총급여와 자녀 수를 저장했어요.", "success");
    },
  });

  return (
    <form
      className="card space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        mutation.mutate({ items: draft.map((r) => ({ ...r, salary: r.salary || "0" })) });
      }}
    >
      <h2 className="text-sm font-semibold text-gray-700 dark:text-gray-300">총급여와 자녀 수</h2>
      <p className="text-xs text-gray-500 dark:text-gray-400">
        총급여는 1년 세전 급여에서 비과세를 뺀 금액이에요. 두 사람 모두 볼 수 있고, 비워 두면 그 사람은 계산하지 않아요.
      </p>
      {people.map((person, i) => (
        <div key={person.user_id} className="grid gap-3 sm:grid-cols-2">
          <AmountInput
            id={`${fieldId}-salary-${i}`}
            label={`${person.display_name} 총급여(연)`}
            value={draft[i].salary}
            onChange={(salary) => update(person.user_id, { salary })}
            className="w-full"
          />
          <div>
            <label htmlFor={`${fieldId}-children-${i}`} className={`block mb-1 font-medium ${LABEL_SM}`}>
              {person.display_name} 공제 자녀 수
            </label>
            <select
              id={`${fieldId}-children-${i}`}
              className={`${INPUT_SM} w-full`}
              value={Math.min(draft[i].children, 2)}
              onChange={(e) => update(person.user_id, { children: Number(e.target.value) })}
            >
              {CHILDREN_OPTIONS.map((n) => (
                <option key={n} value={n}>
                  {n === 2 ? "2명 이상" : `${n}명`}
                </option>
              ))}
            </select>
          </div>
        </div>
      ))}
      <Button type="submit" loading={mutation.isPending}>
        저장
      </Button>
    </form>
  );
}
