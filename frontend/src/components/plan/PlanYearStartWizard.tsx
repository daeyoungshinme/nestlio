import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CalendarDays, CalendarRange, History, Repeat } from "lucide-react";
import { type ReactNode, useState } from "react";
import { fetchAnnualPlanSeedPreview, seedAnnualPlan } from "@/api/annualPlan";
import Button from "@/components/common/Button";
import QueryBoundary from "@/components/common/QueryBoundary";
import { SECTIONS } from "@/constants/planSections";
import { PLAN_RELATED_KEYS, QUERY_KEYS } from "@/constants/queryKeys";
import { neutralBadgeClass } from "@/utils/colors";
import { formatKrw, formatKrwCompact } from "@/utils/format";
import { invalidateKeys } from "@/utils/queryClient";
import { toast } from "@/utils/toast";
import type { AnnualPlanSeedCandidateOut, AnnualPlanSeedPreviewOut, AnnualPlanSeedSource } from "@/types";

const OPTIONS: { source: AnnualPlanSeedSource; icon: ReactNode; title: string; description: string }[] = [
  {
    source: "previous_year",
    icon: <History size={18} aria-hidden="true" />,
    title: "작년 계획 이어가기",
    description: "작년 연간계획의 항목과 월별 금액을 그대로 가져와요.",
  },
  {
    source: "recent_year_average",
    icon: <CalendarDays size={18} aria-hidden="true" />,
    title: "최근 1년 평균으로 채우기",
    description: "가계부의 최근 12개월 카테고리별 월평균으로 채워요. 명절비처럼 가끔 나가는 돈은 쓴 달에 그대로 넣어요.",
  },
  {
    source: "recent_average",
    icon: <CalendarRange size={18} aria-hidden="true" />,
    title: "최근 3개월 평균으로 채우기",
    description: "가계부의 최근 3개월 카테고리별 평균으로 매달 같은 금액을 채워요.",
  },
  {
    source: "recurring",
    icon: <Repeat size={18} aria-hidden="true" />,
    title: "반복 거래로 채우기",
    description: "월급·월세·구독처럼 등록된 반복 거래로 고정 수입·지출을 채워요.",
  },
];

/** 연간계획이 비어 있는 해에 보여주는 "새해 계획 시작" 카드. 빈 화면에서 항목을 하나씩 만드는 대신 이미 가진
 * 데이터(작년 계획/최근 실적/반복 거래)로 초안을 만든다 — 방법을 고르면 만들 항목을 미리 보여 주고, 부부가 고른
 * 항목만 넣는다. 금액은 넣은 뒤 아코디언에서 고친다. 백엔드는 이미 항목이 있으면 409로 막는다(annual_plan_service.seed_year). */
export default function PlanYearStartWizard({ year }: { year: number }) {
  const [source, setSource] = useState<AnnualPlanSeedSource | null>(null);
  const option = OPTIONS.find((o) => o.source === source);

  return (
    <div className="card space-y-3">
      <div>
        <h3 className="text-base font-bold text-gray-900 dark:text-gray-50">{year}년 계획을 시작해요</h3>
        <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
          {option
            ? "넣을 항목을 고르세요. 금액은 넣은 뒤 아래 섹션에서 부부가 함께 고치면 돼요."
            : "가진 기록으로 초안을 만들고 부부가 함께 금액을 조정하면 돼요. 직접 항목을 하나씩 추가해도 좋아요."}
        </p>
      </div>
      {option ? (
        <SeedPreview key={option.source} year={year} source={option.source} title={option.title} onBack={() => setSource(null)} />
      ) : (
        <div className="grid gap-2">
          {OPTIONS.map((o) => (
            <button
              key={o.source}
              type="button"
              onClick={() => setSource(o.source)}
              className="flex items-start gap-3 w-full text-left rounded-xl border border-gray-200 dark:border-gray-700 px-4 py-3 min-h-[56px] hover:border-primary-300 hover:bg-primary-50 dark:hover:border-primary-700 dark:hover:bg-primary-950 transition-colors"
            >
              <span className="mt-0.5 text-primary-600 dark:text-primary-400">{o.icon}</span>
              <span>
                <span className="block text-sm font-semibold text-gray-900 dark:text-gray-50">{o.title}</span>
                <span className="block text-xs text-gray-500 dark:text-gray-400">{o.description}</span>
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** 몇 달에만 나가는 목돈(명절비·자동차세) — 월 금액보다 한 해 합과 나가는 달이 중요하다. */
function isLump(item: AnnualPlanSeedCandidateOut): boolean {
  return item.months <= 4;
}

/** ["2027-02", "2027-09"] → "2·9월" */
function monthNames(yearMonths: string[]): string {
  return `${yearMonths.map((ym) => Number(ym.slice(5))).join("·")}월`;
}

function SeedPreview({
  year,
  source,
  title,
  onBack,
}: {
  year: number;
  source: AnnualPlanSeedSource;
  title: string;
  onBack: () => void;
}) {
  const query = useQuery({
    queryKey: QUERY_KEYS.annualPlanSeedPreview(year, source),
    queryFn: () => fetchAnnualPlanSeedPreview(year, source),
  });
  return (
    <div className="space-y-3">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex items-center gap-1 min-h-[36px] text-sm text-gray-600 dark:text-gray-300 hover:text-primary-600 dark:hover:text-primary-400"
      >
        <ArrowLeft size={16} aria-hidden="true" />
        다른 방법 고르기
      </button>
      <p className="text-sm font-semibold text-gray-900 dark:text-gray-50">{title}</p>
      <QueryBoundary query={query} errorMessage="초안을 만들지 못했어요" compact>
        {(data) => <SeedChecklist data={data} year={year} source={source} />}
      </QueryBoundary>
    </div>
  );
}

function SeedChecklist({
  data,
  year,
  source,
}: {
  data: AnnualPlanSeedPreviewOut;
  year: number;
  source: AnnualPlanSeedSource;
}) {
  const queryClient = useQueryClient();
  // 기본은 전부 넣는다 — 뺀 항목만 기억한다
  const [excluded, setExcluded] = useState<Set<string>>(() => new Set());
  const seed = useMutation({
    mutationFn: (keys: string[]) => seedAnnualPlan({ year, source, keys }),
    onSuccess: () => {
      invalidateKeys(queryClient, PLAN_RELATED_KEYS);
      toast(`${year}년 계획 초안을 만들었어요. 항목별로 금액을 조정해 보세요.`, "success");
    },
  });

  if (data.items.length === 0) {
    return <p className="text-sm text-gray-500 dark:text-gray-400">가져올 항목이 없어요. 다른 방법을 골라 보세요.</p>;
  }
  const chosen = data.items.filter((item) => !excluded.has(item.key));
  const monthly = (section: "income" | "expense") =>
    chosen
      .filter((item) => (section === "income") === (item.section === "income"))
      .reduce((sum, item) => sum + Number(item.year_total), 0) / 12;
  const toggle = (key: string) =>
    setExcluded((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });

  return (
    <div className="space-y-3">
      {SECTIONS.map(({ key: section, label }) => {
        const rows = data.items.filter((item) => item.section === section);
        if (rows.length === 0) return null;
        return (
          <fieldset key={section} className="space-y-1">
            <legend className="text-xs font-semibold text-gray-500 dark:text-gray-400">{label}</legend>
            {rows.map((item) => (
              <label
                key={item.key}
                className="flex items-center gap-3 min-h-[44px] rounded-lg px-2 hover:bg-gray-50 dark:hover:bg-gray-800"
              >
                <input type="checkbox" checked={!excluded.has(item.key)} onChange={() => toggle(item.key)} />
                <span className="flex-1 min-w-0 text-sm text-gray-900 dark:text-gray-50 truncate">
                  {item.name}
                  {item.recurring_linked && <span className={`ml-1.5 ${neutralBadgeClass()}`}>반복 거래 연동</span>}
                </span>
                <span className="text-right text-sm tabular-nums text-gray-700 dark:text-gray-300">
                  {isLump(item) ? "연 " : "월 "}
                  {formatKrw(isLump(item) ? item.year_total : item.monthly_average)}
                  {item.months < 12 && (
                    <span className="block text-[11px] text-gray-500 dark:text-gray-400">
                      {isLump(item) ? monthNames(item.year_months) : `${item.months}개월`}
                    </span>
                  )}
                </span>
              </label>
            ))}
          </fieldset>
        );
      })}
      <p className="text-sm text-gray-700 dark:text-gray-300">
        고른 항목 한 달 평균 — 수입 {formatKrwCompact(monthly("income"))} · 지출 {formatKrwCompact(monthly("expense"))}
      </p>
      {data.has_items ? (
        <p className="text-sm text-gray-500 dark:text-gray-400">{year}년 계획에 이미 항목이 있어요.</p>
      ) : (
        <Button
          type="button"
          className="w-full"
          disabled={chosen.length === 0}
          loading={seed.isPending}
          onClick={() => seed.mutate(chosen.map((item) => item.key))}
        >
          고른 {chosen.length}개로 {year}년 계획 만들기
        </Button>
      )}
    </div>
  );
}
