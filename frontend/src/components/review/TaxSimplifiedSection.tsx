import { useId, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown } from "lucide-react";
import AmountInput from "@/components/common/AmountInput";
import Button from "@/components/common/Button";
import QueryBoundary from "@/components/common/QueryBoundary";
import SkeletonCard from "@/components/common/SkeletonCard";
import { fetchTaxSimplified } from "@/api/dashboard";
import { setTaxSimplified } from "@/api/settings";
import { STALE_TIME } from "@/constants/queryConfig";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { cautionTextClass } from "@/utils/colors";
import { currentYearMonth } from "@/utils/date";
import { formatDate, formatKrw, toAmountInputValue } from "@/utils/format";
import { toast } from "@/utils/toast";
import type { TaxSimplifiedField, TaxSimplifiedItemOut, TaxSimplifiedOut, TaxSimplifiedPersonOut } from "@/types";

export const TAX_SIMPLIFIED_LABELS: Record<TaxSimplifiedField, string> = {
  credit: "신용카드",
  debit_cash: "체크카드·현금영수증",
  medical: "의료비",
  pension: "연금저축·IRP",
};
const FIELDS = Object.keys(TAX_SIMPLIFIED_LABELS) as TaxSimplifiedField[];
const MUTED = "text-xs text-gray-500 dark:text-gray-400";

/** 홈택스 간소화 자료가 열리는 1~2월엔 펼쳐서 보인다. */
function isSimplifiedSeason(yearMonth: string): boolean {
  const month = Number(yearMonth.slice(5, 7));
  return month === 1 || month === 2;
}

/** 절감 점검 › 연말정산 — 사람별 홈택스 간소화 금액을 적어 앱 추정과 견준다. 앱에 덜 적힌 항목에서 빠진 거래를 찾으라고.
 * 접혀 있으면 묻지 않는다. */
export default function TaxSimplifiedSection({ year }: { year: number }) {
  const [open, setOpen] = useState(() => isSimplifiedSeason(currentYearMonth()));
  const bodyId = useId();
  const query = useQuery({
    queryKey: QUERY_KEYS.taxSimplified(year),
    queryFn: () => fetchTaxSimplified(year),
    staleTime: STALE_TIME.MEDIUM,
    enabled: open,
  });

  return (
    <section className="card space-y-3" aria-label="홈택스 간소화 자료와 맞춰 보기">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={bodyId}
        onClick={() => setOpen((v) => !v)}
        className={`flex w-full items-center justify-between gap-2 text-left ${TOUCH_TARGET_MIN_HEIGHT}`}
      >
        <span>
          <span className="block text-sm font-semibold text-gray-900 dark:text-gray-50">홈택스 간소화 자료와 맞춰 보기</span>
          <span className={`block ${MUTED}`}>1월 15일부터 홈택스에서 사람별 금액을 볼 수 있어요</span>
        </span>
        <ChevronDown aria-hidden className={`h-4 w-4 shrink-0 text-gray-400 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      {open && (
        <div id={bodyId} className="space-y-4">
          <QueryBoundary
            query={query}
            compact
            errorMessage="간소화 대조를 불러오지 못했어요."
            loadingFallback={<SkeletonCard bare rows={3} />}
          >
            {(data) => <TaxSimplifiedBody data={data} />}
          </QueryBoundary>
        </div>
      )}
    </section>
  );
}

function TaxSimplifiedBody({ data }: { data: TaxSimplifiedOut }) {
  return (
    <>
      <p className={MUTED}>
        홈택스 › 연말정산 간소화의 항목별 합계를 적으면 {formatDate(data.as_of)}까지 가계부와 견줘요. 신용카드·체크카드는
        전통시장·대중교통 몫까지 더한 금액으로 적어 주세요. 빈 칸은 견주지 않아요.
      </p>
      {data.people.map((person) => (
        // 저장된 값이 바뀔 때만 폼을 새로 그린다(CardDeductionSection ProfileForm과 같은 이유).
        <PersonBlock
          key={`${person.user_id}:${person.items.map((i) => i.simplified ?? "").join(",")}`}
          year={data.year}
          person={person}
        />
      ))}
      {Number(data.unassigned_card_spent) > 0 && (
        <p className={MUTED}>
          명의자를 정하지 않은 카드로 쓴 {formatKrw(data.unassigned_card_spent)}은 어느 쪽 대조에도 넣지 않았어요.
        </p>
      )}
    </>
  );
}

function PersonBlock({ year, person }: { year: number; person: TaxSimplifiedPersonOut }) {
  const queryClient = useQueryClient();
  const fieldId = useId();
  const [draft, setDraft] = useState<Record<TaxSimplifiedField, string>>(() => {
    const values = {} as Record<TaxSimplifiedField, string>;
    for (const item of person.items) values[item.key] = item.simplified === null ? "" : toAmountInputValue(item.simplified);
    return values;
  });
  const mutation = useMutation({
    mutationFn: () =>
      setTaxSimplified({
        year,
        user_id: person.user_id,
        ...Object.fromEntries(FIELDS.map((f) => [f, draft[f] === "" ? null : draft[f]])),
      }),
    onSuccess: (result) => {
      queryClient.setQueryData(QUERY_KEYS.taxSimplified(year), result);
      toast(`${person.display_name}의 간소화 금액을 저장했어요.`, "success");
    },
  });
  const entered = person.items.filter((item) => item.simplified !== null);

  return (
    <div className="space-y-3 border-t border-gray-100 pt-3 first:border-t-0 first:pt-0 dark:border-gray-800">
      <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300">{person.display_name}</h3>
      {entered.length > 0 && (
        <ul className="space-y-2" aria-label={`${person.display_name} 대조 결과`}>
          {entered.map((item) => (
            <ResultRow key={item.key} item={item} />
          ))}
        </ul>
      )}
      {person.cards.length > 0 && (
        <div>
          <p className={MUTED}>명의 카드별 공제 대상 사용액 — 간소화의 카드사별 금액과 견줘 보세요</p>
          <ul className="mt-1 space-y-0.5 text-xs text-gray-700 dark:text-gray-300">
            {person.cards.map((card) => (
              <li key={card.card_id} className="flex justify-between gap-2">
                <span className="truncate">{card.name}</span>
                <span className="shrink-0">{formatKrw(card.spent)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          mutation.mutate();
        }}
      >
        <div className="grid gap-3 sm:grid-cols-2">
          {FIELDS.map((field) => (
            <AmountInput
              key={field}
              id={`${fieldId}-${field}`}
              label={`${person.display_name} ${TAX_SIMPLIFIED_LABELS[field]}`}
              value={draft[field]}
              onChange={(value) => setDraft((d) => ({ ...d, [field]: value }))}
              className="w-full"
            />
          ))}
        </div>
        <Button type="submit" variant="outline" loading={mutation.isPending}>
          {person.display_name} 저장
        </Button>
      </form>
    </div>
  );
}

function resultMessage(item: TaxSimplifiedItemOut): string {
  const gap = formatKrw(String(Math.abs(Number(item.diff ?? "0"))));
  if (item.direction === "app_short") {
    return `앱에 ${gap} 덜 적혀 있어요. 빠진 거래가 있는지 가계부에서 찾아보세요.`;
  }
  if (item.direction === "app_over") {
    if (item.key === "debit_cash") return `앱이 ${gap} 많아요. 현금·이체는 현금영수증을 받은 것만 잡혀서 그럴 수 있어요.`;
    return `앱에 ${gap} 더 적혀 있어요. 공제가 안 되는 지출이나 다른 사람 명의로 잡힌 것일 수 있어요.`;
  }
  return "거의 같아요.";
}

function ResultRow({ item }: { item: TaxSimplifiedItemOut }) {
  return (
    <li>
      <p className="text-sm text-gray-700 dark:text-gray-300">
        {TAX_SIMPLIFIED_LABELS[item.key]} · 간소화 {formatKrw(item.simplified ?? "0")} · 앱 {formatKrw(item.app)}
        {item.key === "debit_cash" ? "(최대)" : ""}
      </p>
      <p className={`text-xs ${item.direction === "app_short" ? cautionTextClass() : "text-gray-500 dark:text-gray-400"}`}>
        {resultMessage(item)}
      </p>
    </li>
  );
}
