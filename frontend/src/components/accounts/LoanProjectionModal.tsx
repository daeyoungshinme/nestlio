import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import AmountInput from "@/components/common/AmountInput";
import Button from "@/components/common/Button";
import CollapsibleHint from "@/components/common/CollapsibleHint";
import Modal from "@/components/common/Modal";
import QueryBoundary from "@/components/common/QueryBoundary";
import SkeletonCard from "@/components/common/SkeletonCard";
import { fetchLoanProjection } from "@/api/loans";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { useDebouncedValue } from "@/hooks/useDebouncedValue";
import { formatKrw, formatYearMonth } from "@/utils/format";
import type { LoanOut, LoanProjectionField, LoanProjectionOut, LoanProjectionUnavailableReason } from "@/types";

/** 대출 폼(LoanFormModal)의 칸 이름과 같게 적는다. */
const FIELD_LABEL: Record<LoanProjectionField, string> = {
  interest_rate: "이자율",
  monthly_payment: "월납입금액",
  origination_year_month: "대출연월",
  term_months: "대출기간",
  grace_months: "거치 기간",
};

const UNAVAILABLE_MESSAGE: Record<Exclude<LoanProjectionUnavailableReason, "missing_fields">, string> = {
  matured: "입력한 대출기간이 이미 끝났어요. 연장했다면 대출연월이나 기간을 고쳐 주세요.",
  payment_too_small: "월납입금액으로는 원금이 거의 줄지 않아요. 월납입금액과 이자율을 확인해 주세요.",
  paid_off: "남은 잔액이 없어요.",
};

/** 개월 수를 "N년 M개월"로. */
function formatMonths(months: number): string {
  const years = Math.floor(months / 12);
  const rest = months % 12;
  return [years > 0 ? `${years}년` : "", rest > 0 || years === 0 ? `${rest}개월` : ""].filter(Boolean).join(" ");
}

/** 자산 › 대출 "상환 전망" — 다 갚는 달·남은 이자와, 매달 더 갚으면 줄어드는 기간·이자(추정, 저장하지 않음). */
export default function LoanProjectionModal({ loan, onClose, onEdit }: { loan: LoanOut; onClose: () => void; onEdit: () => void }) {
  const [extra, setExtra] = useState("");
  const extraMonthly = useDebouncedValue(extra);
  const query = useQuery({
    queryKey: QUERY_KEYS.loanProjection(loan.id, extraMonthly),
    queryFn: () => fetchLoanProjection(loan.id, extraMonthly),
    placeholderData: keepPreviousData,
  });

  return (
    <Modal onClose={onClose} title={`${loan.name} 상환 전망`}>
      <div className="p-6 overflow-y-auto space-y-4">
        <QueryBoundary
          query={query}
          compact
          errorMessage="상환 전망을 불러오지 못했어요"
          loadingFallback={<SkeletonCard bare rows={4} />}
        >
          {(data) =>
            data.unavailable_reason ? (
              <div className="space-y-3">
                <p className="text-sm text-gray-700 dark:text-gray-300">
                  {data.unavailable_reason === "missing_fields"
                    ? `${data.missing_fields.map((f) => FIELD_LABEL[f]).join("·")}을(를) 확인해 주세요. 값이 있어야 계산할 수 있어요.`
                    : UNAVAILABLE_MESSAGE[data.unavailable_reason]}
                </p>
                {data.unavailable_reason !== "paid_off" && <Button onClick={onEdit}>대출 정보 고치기</Button>}
              </div>
            ) : (
              <>
                <BaseSummary data={data} balance={loan.balance} />
                <div className="space-y-2 border-t border-gray-100 pt-4 dark:border-gray-800">
                  <AmountInput label="매달 더 갚으면" value={extra} onChange={setExtra} className="w-full" />
                  <ExtraSummary data={data} stale={query.isPlaceholderData || extra !== extraMonthly} />
                </div>
                <CollapsibleHint summary="입력한 잔액에서 다음 달 상환부터 계산한 추정치예요.">
                  <ul className="list-disc space-y-1 pl-4">
                    <li>금리가 바뀌거나 은행의 날짜 계산 방식에 따라 실제와 다를 수 있어요.</li>
                    <li>중도상환수수료는 빠져 있어요. 더 갚기 전에 은행에서 확인해 주세요.</li>
                    <li>잔액이 오래됐으면 먼저 고쳐 주세요. 가계부나 반복 거래에서 '대출 상환'으로 이 대출을 고르면 원금만큼 저절로 줄어요.</li>
                  </ul>
                </CollapsibleHint>
              </>
            )
          }
        </QueryBoundary>
      </div>
    </Modal>
  );
}

function BaseSummary({ data, balance }: { data: LoanProjectionOut; balance: string }) {
  const { base } = data;
  if (!base) return null;
  const hasBalloon = Number(base.balloon) > 0;
  const rows: [string, string][] = [
    ["지금 잔액", formatKrw(balance)],
    ["남은 이자 합계", formatKrw(base.total_interest)],
    ["다음 달 이자", formatKrw(data.next_interest)],
    ["다음 달 원금", formatKrw(data.next_principal)],
    ...(data.payment_after_grace
      ? ([["거치 끝난 뒤 월 납입(추정)", formatKrw(data.payment_after_grace)]] as [string, string][])
      : []),
    ...(hasBalloon ? ([["만기에 한꺼번에 갚을 원금", formatKrw(base.balloon)]] as [string, string][]) : []),
  ];
  return (
    <div className="space-y-3">
      <div>
        <p className="text-xs text-gray-500 dark:text-gray-400">{hasBalloon ? "만기" : "다 갚는 달"}</p>
        <p className="mt-1 text-2xl font-bold text-gray-900 dark:text-gray-50">{formatYearMonth(base.payoff_month)}</p>
        <p className="text-xs text-gray-500 dark:text-gray-400">{formatMonths(base.months)} 남음</p>
      </div>
      <dl className="space-y-1 text-sm">
        {rows.map(([label, value]) => (
          <div key={label} className="flex justify-between gap-2">
            <dt className="text-gray-500 dark:text-gray-400">{label}</dt>
            <dd className="font-medium text-gray-900 dark:text-gray-50">{value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function ExtraSummary({ data, stale }: { data: LoanProjectionOut; stale: boolean }) {
  const faster = data.with_extra;
  if (!faster) {
    return (
      <p className="text-xs text-gray-500 dark:text-gray-400">금액을 넣으면 기간과 이자가 얼마나 줄어드는지 보여드려요.</p>
    );
  }
  return (
    <p
      role="status"
      aria-busy={stale}
      className={`text-sm text-gray-700 dark:text-gray-300 ${stale ? "opacity-60 transition-opacity" : ""}`}
    >
      {faster.months_saved > 0 && (
        <>
          <strong>{formatMonths(faster.months_saved)}</strong> 빨리({formatYearMonth(faster.payoff_month)}) 끝나고{" "}
        </>
      )}
      이자가 <strong>{formatKrw(faster.interest_saved)}</strong> 줄어요.
      {Number(faster.balloon) > 0 && <> 만기에 갚을 원금은 {formatKrw(faster.balloon)}이 돼요.</>}
    </p>
  );
}
