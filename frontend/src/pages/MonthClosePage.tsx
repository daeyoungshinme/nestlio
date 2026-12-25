import { useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Circle, MinusCircle } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import BalanceCheckModal from "@/components/accounts/BalanceCheckModal";
import Button from "@/components/common/Button";
import ConfirmModal from "@/components/common/ConfirmModal";
import MonthPicker from "@/components/common/MonthPicker";
import QueryBoundary from "@/components/common/QueryBoundary";
import SkeletonCard from "@/components/common/SkeletonCard";
import { DuplicateReviewModal } from "@/components/transactions/DuplicateReviewCard";
import { EstimatedAmountModal } from "@/components/transactions/EstimatedAmountCard";
import { fetchBalanceChecks } from "@/api/accounts";
import { copyPreviousMonthCashflowPlan } from "@/api/cashflowPlan";
import { fetchMonthClose } from "@/api/dashboard";
import { fetchEstimatedTransactions, fetchTransactionDuplicates } from "@/api/transactions";
import { PLAN_RELATED_KEYS, QUERY_KEYS } from "@/constants/queryKeys";
import { annualPlanLink, ledgerSettlementLink, planMonthLink } from "@/constants/routes";
import { cautionTextClass, successCalloutClass, successCalloutTextClass } from "@/utils/colors";
import { currentDateIso } from "@/utils/date";
import { formatKrw, formatMonthOnly, formatYearMonth } from "@/utils/format";
import { monthCloseDefaultMonth } from "@/utils/monthEnd";
import { invalidateKeys } from "@/utils/queryClient";
import { toast } from "@/utils/toast";
import type { MonthCloseOut, MonthCloseStepOut, MonthCloseStepStatus } from "@/types";

type OpenModal = "estimated" | "duplicates" | "balances" | "copy" | null;

const YEAR_MONTH_RE = /^\d{4}-(0[1-9]|1[0-2])$/;
const MUTED = "text-xs text-gray-500 dark:text-gray-400";
const LINK_CLASS = "shrink-0 text-xs font-medium text-primary-600 hover:underline dark:text-primary-400";

/** `?month=`이 올바른 달이고 이번 달을 넘지 않으면 그 달, 아니면 기본 달(1~7일엔 지난달). */
function monthFrom(raw: string | null, today: string): string {
  const thisMonth = today.slice(0, 7);
  return raw && YEAR_MONTH_RE.test(raw) && raw <= thisMonth ? raw : monthCloseDefaultMonth(today);
}

function StatusIcon({ status }: { status: MonthCloseStepStatus }) {
  if (status === "done") {
    return <CheckCircle2 aria-label="끝냈어요" className="h-5 w-5 shrink-0 text-primary-600 dark:text-primary-400" />;
  }
  if (status === "skip") return <MinusCircle aria-label="해당 없음" className="h-5 w-5 shrink-0 text-gray-400" />;
  return <Circle aria-label="남았어요" className={`h-5 w-5 shrink-0 ${cautionTextClass()}`} />;
}

function StepRow({ step, title, detail, action }: { step: MonthCloseStepOut; title: string; detail: string; action?: ReactNode }) {
  return (
    <li className="flex items-center gap-3 py-3 first:pt-0 last:pb-0">
      <StatusIcon status={step.status} />
      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold text-gray-700 dark:text-gray-300">{title}</p>
        <p className={`mt-0.5 ${step.status === "todo" ? cautionTextClass() : "text-gray-500 dark:text-gray-400"} text-xs`}>
          {detail}
        </p>
      </div>
      {action}
    </li>
  );
}

/** 월말 정리 — 그 달을 닫으며 볼 다섯 단계(예상 금액·두 번 적은 내역·통장 잔액·부부 정산·다음 달 계획)를 한 장에서 차례로.
 * 판정은 서버(`GET /dashboard/month-close`)가 각 화면과 같은 기준으로 하고, 여기서는 그 화면의 모달·링크로 바로 잇는다. */
export default function MonthClosePage() {
  const today = currentDateIso();
  const [searchParams, setSearchParams] = useSearchParams();
  const month = monthFrom(searchParams.get("month"), today);
  const query = useQuery({ queryKey: QUERY_KEYS.monthClose(month), queryFn: () => fetchMonthClose(month) });
  const goTo = (next: string) => {
    if (next > today.slice(0, 7)) return;
    const params = new URLSearchParams(searchParams);
    params.set("month", next);
    setSearchParams(params, { replace: true });
  };

  return (
    <div className="space-y-4">
      <MonthPicker yearMonth={month} onChange={goTo} />
      <QueryBoundary query={query} loadingFallback={<SkeletonCard rows={5} />} errorMessage="월말 정리를 불러오지 못했어요.">
        {(data) => <MonthCloseSteps data={data} today={today} />}
      </QueryBoundary>
    </div>
  );
}

function MonthCloseSteps({ data, today }: { data: MonthCloseOut; today: string }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState<OpenModal>(null);
  // 모달 안의 저장(넘기기·정산 등)은 제 키만 무효화하기도 해서, 닫을 때 단계를 다시 받는다.
  const close = () => {
    setOpen(null);
    void qc.invalidateQueries({ queryKey: QUERY_KEYS.monthCloseAll });
  };
  const estimated = useQuery({
    queryKey: QUERY_KEYS.estimatedTransactions,
    queryFn: fetchEstimatedTransactions,
    enabled: open === "estimated",
  });
  const duplicates = useQuery({
    queryKey: QUERY_KEYS.transactionDuplicates,
    queryFn: fetchTransactionDuplicates,
    enabled: open === "duplicates",
  });
  const balances = useQuery({
    queryKey: QUERY_KEYS.balanceChecks,
    queryFn: fetchBalanceChecks,
    enabled: open === "balances",
  });
  const copy = useMutation({
    mutationFn: () => copyPreviousMonthCashflowPlan(data.next_year_month),
    onSuccess: (result) => {
      invalidateKeys(qc, PLAN_RELATED_KEYS);
      setOpen(null);
      toast(
        result.copied > 0
          ? `${formatMonthOnly(data.next_year_month)} 계획에 ${result.copied}건을 옮겼어요.`
          : "옮길 계획 항목이 없어요.",
        "success",
      );
    },
  });

  const monthLabel = formatMonthOnly(data.year_month);
  const nextLabel = formatMonthOnly(data.next_year_month);
  const step = (key: MonthCloseStepOut["key"]) => data.steps.find((s) => s.key === key);
  const rows: ReactNode[] = [];

  const est = step("estimated");
  if (est) {
    rows.push(
      <StepRow
        key="estimated"
        step={est}
        title="예상 금액으로 적힌 내역"
        detail={est.status === "todo" ? `${est.count}건의 실제 금액을 확인해요.` : "모두 실제 금액으로 적혀 있어요."}
        action={
          est.status === "todo" && (
            <Button size="sm" variant="outline" className="shrink-0" onClick={() => setOpen("estimated")}>
              확인하기
            </Button>
          )
        }
      />,
    );
  }
  const dup = step("duplicates");
  if (dup) {
    rows.push(
      <StepRow
        key="duplicates"
        step={dup}
        title="두 번 적은 것 같은 내역"
        detail={dup.status === "todo" ? `${monthLabel} 내역 중 ${dup.count}쌍이 겹쳐 보여요.` : "겹쳐 보이는 내역이 없어요."}
        action={
          dup.status === "todo" && (
            <Button size="sm" variant="outline" className="shrink-0" onClick={() => setOpen("duplicates")}>
              살펴보기
            </Button>
          )
        }
      />,
    );
  }
  const bal = step("balances");
  if (bal) {
    rows.push(
      <StepRow
        key="balances"
        step={bal}
        title="통장 잔액 맞추기"
        detail={
          bal.status === "skip"
            ? "등록한 통장이 없어요."
            : bal.status === "todo"
              ? `통장 ${bal.count}개를 ${monthLabel} 들어 실제 잔액과 맞추지 않았어요.`
              : `${monthLabel} 들어 모든 통장을 실제 잔액과 맞췄어요.`
        }
        action={
          bal.status === "todo" && (
            <Button size="sm" variant="outline" className="shrink-0" onClick={() => setOpen("balances")}>
              잔액 맞추기
            </Button>
          )
        }
      />,
    );
  }
  const settle = step("settlement");
  if (settle) {
    rows.push(
      <StepRow
        key="settlement"
        step={settle}
        title="부부 정산"
        detail={
          settle.status === "skip"
            ? "두 사람이 함께 쓸 때만 정산해요."
            : settle.status === "todo"
              ? `${settle.amount ? `${formatKrw(settle.amount)} ` : ""}보낼 정산이 남았어요.`
              : `${monthLabel} 정산을 마쳤어요.`
        }
        action={
          settle.status === "todo" && (
            <Link to={ledgerSettlementLink(data.year_month)} className={LINK_CLASS}>
              정산 보기
            </Link>
          )
        }
      />,
    );
  }
  const plan = step("next_plan");
  if (plan) {
    const nextYear = Number(data.next_year_month.slice(0, 4));
    let action: ReactNode = (
      <Link to={planMonthLink(data.next_year_month)} className={LINK_CLASS}>
        {plan.status === "todo" ? "계획 세우기" : "계획 보기"}
      </Link>
    );
    let detail = `${nextLabel} 계획이 있어요.`;
    if (plan.status === "todo") {
      detail = `${nextLabel} 계획이 아직 비어 있어요.`;
      if (plan.action === "copy_previous_month") {
        detail = `${nextLabel} 계획이 비어 있어요. ${monthLabel} 계획을 그대로 옮겨 올 수 있어요.`;
        action = (
          <Button size="sm" variant="outline" className="shrink-0" onClick={() => setOpen("copy")}>
            {monthLabel} 계획 옮기기
          </Button>
        );
      } else if (plan.action === "new_year_wizard") {
        detail = `${nextYear}년 계획이 비어 있어요. 지난 한 해를 바탕으로 새해 계획을 세워요.`;
        action = (
          <Link to={annualPlanLink(nextYear)} className={LINK_CLASS}>
            새해 계획 세우기
          </Link>
        );
      }
    }
    rows.push(<StepRow key="next_plan" step={plan} title={`${nextLabel} 계획`} detail={detail} action={action} />);
  }

  return (
    <>
      {data.remaining === 0 ? (
        <div className={`rounded-lg p-3 ${successCalloutClass()}`}>
          <p className={`text-sm font-medium ${successCalloutTextClass()}`}>{formatYearMonth(data.year_month)} 정리를 마쳤어요.</p>
        </div>
      ) : (
        <p className={MUTED}>
          {formatYearMonth(data.year_month)}을 닫기 전에 {data.remaining}가지가 남았어요. 위에서부터 차례로 보면 돼요.
        </p>
      )}
      <ul className="card divide-y divide-gray-100 dark:divide-gray-800">
        {rows}
      </ul>

      {open === "estimated" && estimated.data && <EstimatedAmountModal data={estimated.data} onClose={close} />}
      {open === "duplicates" && duplicates.data && <DuplicateReviewModal data={duplicates.data} onClose={close} />}
      {open === "balances" && balances.data && <BalanceCheckModal rows={balances.data} today={today} onClose={close} />}
      {open === "copy" && (
        <ConfirmModal
          message={`${monthLabel} 계획을 ${nextLabel} 계획으로 옮길까요? 옮긴 뒤 계획 화면에서 고칠 수 있어요.`}
          confirmLabel="옮기기"
          onConfirm={() => copy.mutate()}
          onCancel={() => setOpen(null)}
          loading={copy.isPending}
        />
      )}
    </>
  );
}
