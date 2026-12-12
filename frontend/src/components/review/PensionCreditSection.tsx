import { Link } from "react-router-dom";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import CollapsibleHint from "@/components/common/CollapsibleHint";
import ProgressBar from "@/components/common/ProgressBar";
import QueryBoundary from "@/components/common/QueryBoundary";
import SkeletonCard from "@/components/common/SkeletonCard";
import { pensionCreditAdvice } from "@/components/review/pensionCreditAdvice";
import { fetchPensionCredit } from "@/api/dashboard";
import { STALE_TIME } from "@/constants/queryConfig";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { accountsSectionLink } from "@/constants/routes";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { formatKrw, pctOf } from "@/utils/format";
import type { PensionCreditOut, PensionCreditPersonOut } from "@/types";

/** 절감 점검 › 연말정산 — 연금저축·IRP에 넣은 돈, 한도까지 남은 금액, 돌려받는 세금(추정). 총급여는 카드 공제와 같은 값을 쓴다. */
export default function PensionCreditSection({ year }: { year: number }) {
  const query = useQuery({
    queryKey: QUERY_KEYS.pensionCredit(year),
    queryFn: () => fetchPensionCredit(year),
    staleTime: STALE_TIME.MEDIUM,
    placeholderData: keepPreviousData,
  });
  return (
    <section
      className={`card space-y-4 ${query.isPlaceholderData ? "opacity-60 transition-opacity" : ""}`}
      aria-label="연금저축·IRP 세액공제"
      aria-busy={query.isPlaceholderData}
    >
      <h2 className="text-sm font-semibold text-gray-900 dark:text-gray-50">연금저축·IRP 세액공제</h2>
      <QueryBoundary
        query={query}
        compact
        errorMessage="연금 세액공제를 불러오지 못했어요."
        loadingFallback={<SkeletonCard bare rows={3} />}
      >
        {(data) => <PensionCreditBody data={data} />}
      </QueryBoundary>
    </section>
  );
}

function PensionCreditBody({ data }: { data: PensionCreditOut }) {
  if (!data.has_products) {
    return (
      <div>
        <p className="text-sm text-gray-500 dark:text-gray-400">
          연금저축이나 IRP가 있으면 자산의 상품 수정에서 표시해 주세요. 올해 한도가 얼마나 남았는지 알려드려요.
        </p>
        <ProductsLink label="저축·투자에서 표시하기" />
      </div>
    );
  }
  return (
    <>
      {data.people.map((person) => (
        <PersonRow key={person.user_id} person={person} canStillPay={data.can_still_pay} />
      ))}
      {!data.rule_registered && (
        <p className="text-sm text-gray-500 dark:text-gray-400">
          {data.year}년 귀속 공제 기준은 아직 앱에 없어요. 넣은 금액만 보여드려요.
        </p>
      )}
      {Number(data.unassigned) > 0 && (
        <div>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            소유자가 공통인 연금 상품에 넣은 {formatKrw(data.unassigned)}은 계산에서 빠졌어요. 공제는 계좌 명의자만 받아요.
          </p>
          <ProductsLink label="상품 소유자 정하기" />
        </div>
      )}
      <CollapsibleHint summary="가계부에 기록한 납입액으로 계산한 추정치예요.">
        <ul className="list-disc space-y-1 pl-4">
          <li>연금저축은 1년에 600만원, IRP와 합쳐 900만원까지 공제돼요.</li>
          <li>
            총급여 5,500만원 이하면 16.5%, 넘으면 13.2%(지방소득세 포함)를 돌려받는 것으로 봤어요. 근로소득만 있을 때
            기준이에요.
          </li>
          <li>낸 세금이 적으면 그만큼까지만 돌려받아요.</li>
          <li>연금 계좌는 중간에 해지하면 공제받은 세금을 다시 낼 수 있어요. 오래 묶어 둘 돈만 넣어 주세요.</li>
          <li>거래로 적지 않고 자산 잔액만 고친 납입은 세지 못해요. 회사가 넣어 준 퇴직연금은 공제 대상이 아니에요.</li>
        </ul>
      </CollapsibleHint>
    </>
  );
}

function ProductsLink({ label }: { label: string }) {
  return (
    <Link
      to={accountsSectionLink("저축·투자")}
      className={`inline-flex ${TOUCH_TARGET_MIN_HEIGHT} items-center text-sm font-medium text-primary`}
    >
      {label}
    </Link>
  );
}

function PersonRow({ person, canStillPay }: { person: PensionCreditPersonOut; canStillPay: boolean }) {
  const { estimate } = person;
  const limit = estimate ? Number(estimate.credited) + Number(estimate.room) : 0;
  return (
    <div className="space-y-1">
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="text-sm font-medium text-gray-900 dark:text-gray-50">{person.display_name}</h3>
        {Number(estimate?.refund ?? 0) > 0 && (
          <p className="text-sm font-semibold text-gray-900 dark:text-gray-50">약 {formatKrw(estimate?.refund)} 돌려받아요</p>
        )}
      </div>
      {estimate && <ProgressBar pct={pctOf(Number(estimate.credited), limit) ?? 0} />}
      <p className="text-xs text-gray-500 dark:text-gray-400">
        연금저축 {formatKrw(person.pension_paid)} · IRP {formatKrw(person.irp_paid)}
        {estimate && ` · 공제 대상 ${formatKrw(estimate.credited)} / ${formatKrw(limit)}`}
      </p>
      {estimate && canStillPay && (
        <p className="text-sm text-gray-700 dark:text-gray-300">{pensionCreditAdvice(estimate)}</p>
      )}
    </div>
  );
}
