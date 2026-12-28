import { useQuery } from "@tanstack/react-query";
import { CalendarRange } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import EmptyState from "@/components/common/EmptyState";
import InlineStatsBar from "@/components/common/InlineStatsBar";
import QueryBoundary from "@/components/common/QueryBoundary";
import RangeStepper from "@/components/common/RangeStepper";
import SkeletonCard from "@/components/common/SkeletonCard";
import { ReviewLink } from "@/components/review/SavingsReviewLinkCard";
import { fetchYearReview } from "@/api/reports";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { SECTIONS } from "@/constants/planSections";
import { ROUTES, annualPlanLink, goalDetailLink, ledgerTagLink } from "@/constants/routes";
import { useMe } from "@/hooks/useReferenceData";
import { amountToneClass } from "@/utils/colors";
import { currentYearMonth } from "@/utils/date";
import { formatDate, formatKrw, formatKrwCompact, formatMonthOnly } from "@/utils/format";
import { GIFT_EVENT_KIND_LABEL } from "@/utils/gifts";
import { netExpenseCompactLabel, netExpenseLabel } from "@/utils/refund";
import type {
  CashflowSection,
  OwnerTotalsOut,
  YearReviewGiftsOut,
  YearReviewOut,
  YearReviewPlanCategoryOut,
  YearReviewPlanOut,
} from "@/types";

const SECTION_TITLE = "text-sm font-semibold text-gray-700 dark:text-gray-300";
const MUTED = "text-xs text-gray-500 dark:text-gray-400";

/** `?year=`이 숫자면 그해, 아니면 올해(앞으로의 해는 올해로). */
function yearFrom(raw: string | null, thisYear: number): number {
  const year = Number(raw);
  return Number.isInteger(year) && year >= 2000 && year <= thisYear ? year : thisYear;
}

/** 연말 부부 결산 — 한 해를 한 장으로(수입·지출·저축률, 각자 모은 돈, 많이 쓴 달·카테고리·태그, 이룬 목표, 순자산, 정산).
 * 계획 › 연간 실적 분석이 계획 대비 숫자라면 이쪽은 함께 돌아보는 요약이다. */
export default function YearReviewPage() {
  const thisYear = Number(currentYearMonth().slice(0, 4));
  const [searchParams, setSearchParams] = useSearchParams();
  const year = yearFrom(searchParams.get("year"), thisYear);
  const query = useQuery({ queryKey: QUERY_KEYS.yearReview(year), queryFn: () => fetchYearReview(year) });
  const goTo = (next: number) => setSearchParams({ year: String(Math.min(next, thisYear)) }, { replace: true });

  return (
    <div className="space-y-4">
      <RangeStepper
        size="lg"
        label={`${year}년`}
        onPrev={() => goTo(year - 1)}
        onNext={() => goTo(year + 1)}
        prevAriaLabel="이전 해"
        nextAriaLabel="다음 해"
      />
      <QueryBoundary query={query} loadingFallback={<SkeletonCard rows={6} />} errorMessage="결산을 불러오지 못했어요.">
        {(data) =>
          data.months_with_records === 0 ? (
            <EmptyState title={`${year}년에는 기록이 없어요`} description="가계부에 적은 수입·지출로 한 해를 돌아봐요." />
          ) : (
            <>
              <YearReview data={data} />
              {/* 돌아본 해의 다음 해가 올해·내년일 때만 — 지난 몇 해 전 결산에서 그다음 해 계획으로 갈 일은 없다 */}
              {year + 1 >= thisYear && (
                <ReviewLink
                  to={annualPlanLink(year + 1)}
                  icon={CalendarRange}
                  title={`${year + 1}년 계획 세우기`}
                  hint="돌아본 한 해를 바탕으로 새해 수입·지출 계획을 함께 세워요"
                />
              )}
            </>
          )
        }
      </QueryBoundary>
    </div>
  );
}

function YearReview({ data }: { data: YearReviewOut }) {
  const { data: me } = useMe();
  const { totals } = data;
  const kept = Number(totals.savings);
  const people = data.owner_totals
    .filter((o) => o.owner_user_id !== null)
    .sort((a, b) => Number(b.owner_user_id === me?.id) - Number(a.owner_user_id === me?.id));
  const shared = data.owner_totals.find((o) => o.owner_user_id === null);

  return (
    <div className="space-y-4">
      <section className="card space-y-3" aria-labelledby="year-review-summary">
        <h2 id="year-review-summary" className={SECTION_TITLE}>
          {data.year}년 한눈에{data.in_progress ? ` (${Number(data.end.slice(5, 7))}월 ${Number(data.end.slice(8, 10))}일까지)` : ""}
        </h2>
        <InlineStatsBar
          columns={3}
          items={[
            { label: "수입", value: formatKrwCompact(Number(totals.income)), tone: "positive" },
            { label: "지출", value: netExpenseCompactLabel(totals.expense), tone: Number(totals.expense) < 0 ? "default" : "negative" },
            { label: "남긴 돈", value: formatKrwCompact(kept), tone: kept < 0 ? "negative" : "default" },
          ]}
        />
        <p className={MUTED}>
          {data.savings_rate_pct !== null && <>수입의 {Number(data.savings_rate_pct).toFixed(1)}%를 남겼어요 · </>}
          저축·투자 {formatKrw(data.savings_investment)} · 기록한 달 {data.months_with_records}개월
        </p>
        {data.previous_year && <PreviousYearLine data={data} />}
      </section>

      {people.length > 0 && (
        <section className="card space-y-2" aria-labelledby="year-review-people">
          <h2 id="year-review-people" className={SECTION_TITLE}>
            각자 한 해
          </h2>
          <ul className="space-y-2">
            {people.map((o) => (
              <PersonRow key={o.owner_user_id} row={o} label={o.owner_user_id === me?.id ? "나" : o.display_name} />
            ))}
          </ul>
          {shared && Number(shared.expense) !== 0 && <p className={MUTED}>공통 지출 {netExpenseLabel(shared.expense)}</p>}
        </section>
      )}

      <section className="card space-y-2" aria-labelledby="year-review-spending">
        <h2 id="year-review-spending" className={SECTION_TITLE}>
          어디에 썼나
        </h2>
        <p className={MUTED}>
          {data.biggest_expense_month && (
            <>
              가장 많이 쓴 달은 {formatMonthOnly(data.biggest_expense_month.year_month)}(
              {formatKrw(data.biggest_expense_month.expense)})
            </>
          )}
          {data.monthly_average_expense !== null && <> · 한 달 평균 {formatKrw(data.monthly_average_expense)}</>}
        </p>
        {data.top_categories.length > 0 && (
          <ol aria-label="많이 쓴 카테고리" className="space-y-1 text-sm">
            {data.top_categories.map((c, i) => (
              <li key={c.category_id} className="flex justify-between gap-3">
                <span className="truncate text-gray-700 dark:text-gray-300">
                  {i + 1}. {c.name}
                </span>
                <span className="shrink-0">{netExpenseLabel(c.amount)}</span>
              </li>
            ))}
          </ol>
        )}
        {data.top_tags.length > 0 && (
          <div className="flex flex-wrap gap-1.5 pt-1" role="group" aria-label="많이 쓴 태그">
            {data.top_tags.map((t) => (
              <Link
                key={t.id}
                to={ledgerTagLink(t)}
                className="rounded-full border border-gray-200 dark:border-gray-700 px-3 py-1 text-xs text-gray-600 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-800"
              >
                #{t.name} {formatKrwCompact(Number(t.expense))}
              </Link>
            ))}
          </div>
        )}
      </section>

      {data.plan && <PlanSection plan={data.plan} inProgress={data.in_progress} />}

      {data.goals_achieved.length > 0 && (
        <section className="card space-y-2" aria-labelledby="year-review-goals">
          <h2 id="year-review-goals" className={SECTION_TITLE}>
            함께 이룬 목표 {data.goals_achieved.length}개
          </h2>
          <ul className="space-y-1 text-sm">
            {data.goals_achieved.map((g) => (
              <li key={g.goal_id} className="flex justify-between gap-3">
                <Link to={goalDetailLink(g.goal_id)} className="truncate text-gray-700 dark:text-gray-300 hover:underline">
                  {g.name}
                </Link>
                <span className={`shrink-0 ${MUTED}`}>
                  {formatDate(g.achieved_on)} ·{" "}
                  {g.target_days != null
                    ? `무지출 ${g.target_days}일`
                    : g.challenge_metric === "category_cap"
                      ? `상한 ${formatKrwCompact(Number(g.required_amount))} 지킴`
                      : formatKrwCompact(Number(g.required_amount))}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {data.net_worth && (
        <section className="card space-y-1" aria-labelledby="year-review-net-worth">
          <h2 id="year-review-net-worth" className={SECTION_TITLE}>
            순자산
          </h2>
          <p className="text-sm text-gray-700 dark:text-gray-300">
            {formatKrwCompact(Number(data.net_worth.start))} → {formatKrwCompact(Number(data.net_worth.end))}{" "}
            <span className={amountToneClass(Number(data.net_worth.change) < 0 ? "negative" : "positive")}>
              ({Number(data.net_worth.change) < 0 ? "" : "+"}
              {formatKrwCompact(Number(data.net_worth.change))})
            </span>
          </p>
          <p className={MUTED}>
            {data.net_worth.start_date} ~ {data.net_worth.end_date} 기록 기준
          </p>
        </section>
      )}

      {data.gifts && <GiftsSection gifts={data.gifts} />}

      {data.settled_months > 0 && (
        <p className={`card ${MUTED}`}>
          부부 정산 {data.settled_months}번 · 보낸 돈 {formatKrw(data.settled_total)}
        </p>
      )}
    </div>
  );
}

/** 그해 경조사 장부 — 낸 돈·받은 돈 합과 건수, 몇 분과 주고받았는지, 행사 종류별 건수. */
function GiftsSection({ gifts }: { gifts: YearReviewGiftsOut }) {
  return (
    <section className="card space-y-1" aria-labelledby="year-review-gifts">
      <div className="flex items-center justify-between gap-3">
        <h2 id="year-review-gifts" className={SECTION_TITLE}>
          경조사
        </h2>
        <Link to={ROUTES.gifts} className="shrink-0 text-xs font-medium text-primary-600 hover:underline dark:text-primary-400">
          장부 보기
        </Link>
      </div>
      <ul className="space-y-1 text-sm text-gray-700 dark:text-gray-300">
        {gifts.given_count > 0 && (
          <li className="flex justify-between gap-3">
            <span>낸 돈 {gifts.given_count}번</span>
            <span>{formatKrw(gifts.given_total)}</span>
          </li>
        )}
        {gifts.received_count > 0 && (
          <li className="flex justify-between gap-3">
            <span>받은 돈 {gifts.received_count}번</span>
            <span>{formatKrw(gifts.received_total)}</span>
          </li>
        )}
      </ul>
      <p className={MUTED}>
        {gifts.people_count}분과 주고받음 ·{" "}
        {gifts.by_kind.map((k) => `${GIFT_EVENT_KIND_LABEL[k.event_kind]} ${k.count}번`).join(" · ")}
      </p>
    </section>
  );
}

const SECTION_LABEL = Object.fromEntries(SECTIONS.map((s) => [s.key, s.label])) as Record<CashflowSection, string>;

/** 그해 연간계획 대비 실적 — 섹션별 계획·실제와, 계획보다 많이 쓴 곳·계획에 없던 지출·덜 쓴 곳(끝난 해만). */
function PlanSection({ plan, inProgress }: { plan: YearReviewPlanOut; inProgress: boolean }) {
  const groups: { title: string; rows: YearReviewPlanCategoryOut[]; amount: (r: YearReviewPlanCategoryOut) => string }[] = [
    { title: "계획보다 많이 쓴 곳", rows: plan.over_categories, amount: (r) => signedCompact(Number(r.actual) - Number(r.budget)) },
    { title: "계획에 없던 지출", rows: plan.unplanned_categories, amount: (r) => formatKrwCompact(Number(r.actual)) },
    { title: "계획보다 덜 쓴 곳", rows: plan.under_categories, amount: (r) => signedCompact(Number(r.actual) - Number(r.budget)) },
  ];
  return (
    <section className="card space-y-3" aria-labelledby="year-review-plan">
      <h2 id="year-review-plan" className={SECTION_TITLE}>
        계획 대비
      </h2>
      <ul className="space-y-1" aria-label="섹션별 계획 대비">
        {plan.sections.map((s) => (
          <li key={s.section} className="flex items-center justify-between gap-3 text-sm">
            <span className="text-gray-700 dark:text-gray-300">{SECTION_LABEL[s.section]}</span>
            <span className={`text-right ${MUTED}`}>
              {`계획 ${formatKrwCompact(Number(s.planned))} · 실제 ${formatKrwCompact(Number(s.actual))} (${signedCompact(Number(s.actual) - Number(s.planned))})`}
            </span>
          </li>
        ))}
      </ul>
      {groups
        .filter((g) => g.rows.length > 0)
        .map((g) => (
          <div key={g.title} className="space-y-1">
            <h3 className="text-xs font-semibold text-gray-500 dark:text-gray-400">{g.title}</h3>
            <ul className="space-y-1" aria-label={g.title}>
              {g.rows.map((r) => (
                <li key={r.category_id} className="flex items-center justify-between gap-3 text-sm">
                  <span className="text-gray-700 dark:text-gray-300">{r.name}</span>
                  <span className="text-gray-900 dark:text-gray-50 tabular-nums">{g.amount(r)}</span>
                </li>
              ))}
            </ul>
          </div>
        ))}
      <p className={MUTED}>
        {inProgress ? "섹션은 지나간 달까지의 계획과, 카테고리는 한 해 예산과 비교했어요." : "카테고리는 한 해 예산과 비교했어요."}
      </p>
    </section>
  );
}

/** 차이를 부호와 함께 — "+100만원", "-40만원", 같으면 "그대로". */
function signedCompact(diff: number): string {
  if (diff === 0) return "그대로";
  return `${diff > 0 ? "+" : ""}${formatKrwCompact(diff)}`;
}

/** 지난해(같은 기간) 대비 수입·지출 증감과 저축률 변화 한 줄 — 메일의 `year_review_compare_line`과 같은 내용. */
function PreviousYearLine({ data }: { data: YearReviewOut }) {
  const prev = data.previous_year!;
  const rateChange =
    prev.savings_rate_pct !== null && data.savings_rate_pct !== null
      ? ` · 저축률 ${Number(prev.savings_rate_pct).toFixed(1)}% → ${Number(data.savings_rate_pct).toFixed(1)}%`
      : "";
  const income = signedCompact(Number(data.totals.income) - Number(prev.income));
  const expense = signedCompact(Number(data.totals.expense) - Number(prev.expense));
  return (
    <p className={MUTED}>
      {`${data.in_progress ? "지난해 같은 기간" : "지난해"} 대비 수입 ${income} · 지출 ${expense}${rateChange}`}
    </p>
  );
}

function PersonRow({ row, label }: { row: OwnerTotalsOut; label: string }) {
  return (
    <li className="flex items-start justify-between gap-3 text-sm">
      <span className="text-gray-700 dark:text-gray-300">{label}</span>
      <span className={`text-right ${MUTED}`}>
        수입 {formatKrwCompact(Number(row.income))} · 지출 {netExpenseCompactLabel(row.expense)}
        <br />
        저축·투자 {formatKrwCompact(Number(row.savings_investment))}
      </span>
    </li>
  );
}
