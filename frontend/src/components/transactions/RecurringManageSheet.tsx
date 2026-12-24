import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import type { ReactNode } from "react";
import { ChevronLeft, Plus, Power, RotateCcw } from "lucide-react";
import { fetchRecurringAmountSuggestions, fetchRecurringCandidates } from "@/api/recurring";
import Button from "@/components/common/Button";
import CollapsibleGroup from "@/components/common/CollapsibleGroup";
import ConfirmModal from "@/components/common/ConfirmModal";
import EmptyState from "@/components/common/EmptyState";
import QueryBoundary from "@/components/common/QueryBoundary";
import Modal from "@/components/common/Modal";
import RowActionButtons from "@/components/common/RowActionButtons";
import ShowMoreToggle from "@/components/common/ShowMoreToggle";
import HolidayRuleNudge from "@/components/transactions/HolidayRuleNudge";
import RecurringForm, { buildRecurringPayload } from "@/components/transactions/RecurringForm";
import type { RecurringFormValues } from "@/components/transactions/RecurringForm";
import { INPUT_SM } from "@/constants/inputStyles";
import { useAccounts, useRecurringAll } from "@/hooks/useReferenceData";
import { useRecurringMutations } from "@/hooks/useRecurringMutations";
import { useRecurringWithoutAccount } from "@/hooks/useRecurringWithoutAccount";
import { cautionCalloutClass, cautionCalloutTextClass, transactionTypeBadgeStyle } from "@/utils/colors";
import { formatDate, formatKrw, formatKrwCompact } from "@/utils/format";
import { monthlyShare, recurringFlow, recurringMonthlyTotals } from "@/utils/recurringMonthly";
import { HOLIDAY_RULE_LABEL, nextPostDate, recurringScheduleLabel } from "@/utils/recurringSchedule";
import type { RecurringFlow, RecurringMonthlyTotals } from "@/utils/recurringMonthly";
import type { AccountWithBalanceOut, CategoryOut, RecurringAmountSuggestionOut, RecurringCandidateOut, RecurringOut } from "@/types";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { ledgerSearchLink } from "@/constants/routes";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";

/** "매달 적고 있는 내역" 후보는 서버가 다 주는데 실제 반복 내역 목록보다 위에 있어, 앞 몇 건만 보이고 나머지는 펼친다. */
const CANDIDATES_VISIBLE = 3;

/** 켜진 반복 내역 묶음 — 위 "한 달로 치면" 합계와 같은 순서·기준. */
const FLOW_GROUPS: { flow: RecurringFlow; label: string }[] = [
  { flow: "expense", label: "나가는 돈" },
  { flow: "savings", label: "저축" },
  { flow: "income", label: "들어오는 돈" },
];

/** 켜진 반복 내역이 이보다 많으면 묶음을 접은 채 시작한다 — 부부면 20~30개가 흔하고 한 줄이 휴대폰에서 80px쯤이라
 * 다 펼치면 화면 서너 장이다. 손볼 게 있는 줄(통장 선택·예상 금액 제안·건너뛴 회차)이 든 묶음은 그래도 펼친다. */
const GROUPS_OPEN_MAX = 10;

/** 켜진 반복 내역이 한 달에 움직이는 돈 — 매주·매년이 섞여 있어도 한 달 기준으로 견줄 수 있게. */
function MonthlyTotalsLine({ totals }: { totals: RecurringMonthlyTotals }) {
  const parts = [
    totals.expense > 0 && `나가는 돈 ${formatKrw(totals.expense)}`,
    totals.savings > 0 && `저축 ${formatKrw(totals.savings)}`,
    totals.income > 0 && `들어오는 돈 ${formatKrw(totals.income)}`,
  ].filter(Boolean);
  if (parts.length === 0) return null;
  return (
    <div className="rounded-lg bg-gray-50 dark:bg-gray-800/60 px-3 py-2.5">
      <p className="text-sm text-gray-900 dark:text-gray-50">한 달로 치면 {parts.join(" · ")}</p>
      {totals.approximate && (
        <p className="mt-0.5 text-xs text-gray-500 dark:text-gray-400">
          어림값이에요 — 매주는 한 달 4.3번, 매년은 12로 나눠 셌고, 금액이 매번 다른 내역은 예상 금액으로 셌어요.
        </p>
      )}
    </div>
  );
}

interface Props {
  categories: CategoryOut[];
  onClose: () => void;
}

/** 통장이 정해지지 않은 반복 내역 줄의 [통장 선택 | 정하기] — 폼을 열지 않고 그 자리에서 고른다. */
function AccountPicker({
  item,
  accounts,
  saving,
  onSave,
}: {
  item: RecurringOut;
  accounts: AccountWithBalanceOut[];
  saving: boolean;
  onSave: (accountId: number) => void;
}) {
  const [accountId, setAccountId] = useState("");
  return (
    <div className="mt-1.5 flex items-center gap-2">
      <select
        aria-label={`${item.name} 통장`}
        className={`${INPUT_SM} min-w-0 max-w-48`}
        value={accountId}
        onChange={(e) => setAccountId(e.target.value)}
      >
        <option value="">{item.type === "income" ? "어느 통장에 들어오나요?" : "어느 통장에서 나가나요?"}</option>
        {accounts.map(({ account }) => (
          <option key={account.id} value={account.id}>
            {account.name}
          </option>
        ))}
      </select>
      <Button size="sm" variant="outline" disabled={!accountId} loading={saving} onClick={() => onSave(Number(accountId))}>
        정하기
      </Button>
    </div>
  );
}

function RecurringRow({
  item,
  onEdit,
  action,
  suggestion,
  onApplySuggestion,
  applying = false,
  accountPicker,
  onUnskip,
  unskipping = false,
  onShowHistory,
}: {
  item: RecurringOut;
  onEdit?: () => void;
  action: { label: string; icon: ReactNode; onClick: () => void };
  suggestion?: RecurringAmountSuggestionOut;
  onApplySuggestion?: () => void;
  applying?: boolean;
  accountPicker?: ReactNode;
  onUnskip?: (dueDate: string) => void;
  unskipping?: boolean;
  /** "적힌 내역 보기"를 누르면(가계부로 옮겨 가기 전에) 시트를 닫는다 */
  onShowHistory: () => void;
}) {
  return (
    <div className="py-3 flex items-center justify-between gap-3">
      <div className="min-w-0">
        <div className="flex items-center gap-2">
          <span
            className={`shrink-0 px-1.5 py-0.5 rounded-sm text-[11px] font-medium ${transactionTypeBadgeStyle(item.type)}`}
          >
            {item.type === "income" ? "수입" : "지출"}
          </span>
          <span className="text-sm font-medium text-gray-900 dark:text-gray-50 truncate">{item.name}</span>
          <span className="shrink-0 text-xs text-gray-400 dark:text-gray-500">
            {recurringScheduleLabel(item)}
            {item.holiday_rule && item.holiday_rule !== "none" && ` · 휴일이면 ${HOLIDAY_RULE_LABEL[item.holiday_rule]}`}
          </span>
        </div>
        <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
          {item.category.name} · {formatKrw(item.amount)}
          {item.amount_varies && " (예상)"} · 다음 예정일 {nextPostDate(item)}
          {nextPostDate(item) !== item.next_due_date && ` (${formatDate(item.next_due_date)}이 휴일이라 옮김)`} ·{" "}
          {/* 자동으로 적힌 거래의 메모는 반복 내역 이름이다 — 전체 기간에서 그 이름으로 찾는다(금액이 달마다 어땠는지 보게).
              따로 한 줄을 두면 줄마다 36px씩 늘어 글 끝에 잇는다 — 인라인 세로 여백은 줄 높이를 늘리지 않고 누를 자리만 키운다. */}
          <Link
            to={ledgerSearchLink(item.name)}
            onClick={onShowHistory}
            aria-label={`${item.name} 적힌 내역 보기`}
            className="whitespace-nowrap py-2.5 font-medium text-primary-600 hover:underline dark:text-primary-400"
          >
            적힌 내역
          </Link>
        </p>
        {suggestion && onApplySuggestion && (
          <div className="mt-1.5 flex flex-wrap items-center gap-2">
            <span className="text-xs text-gray-600 dark:text-gray-300">
              최근 {suggestion.sample_count}번 실제 평균 {formatKrw(suggestion.suggested_amount)}
            </span>
            <Button size="sm" variant="outline" loading={applying} onClick={onApplySuggestion}>
              예상 금액으로
            </Button>
          </div>
        )}
        {item.skipped_due_date && onUnskip && (
          <div className="mt-1.5 flex flex-wrap items-center gap-2">
            <span className="text-xs text-gray-600 dark:text-gray-300">
              {item.skipped_due_date} 회차는 자동으로 적지 않아요
            </span>
            <Button
              size="sm"
              variant="outline"
              loading={unskipping}
              aria-label={`${item.name} 건너뛴 회차 되살리기`}
              onClick={() => onUnskip(item.skipped_due_date!)}
            >
              되살리기
            </Button>
          </div>
        )}
        {accountPicker}
      </div>
      <RowActionButtons
        onEdit={onEdit}
        onDelete={action.onClick}
        deleteLabel={action.label}
        deleteIcon={action.icon}
      />
    </div>
  );
}

export default function RecurringManageSheet({ categories, onClose }: Props) {
  const [formTarget, setFormTarget] = useState<"new" | RecurringOut | null>(null);
  /** "새로 등록" 폼을 채울 후보 — 목록의 "등록"으로 열었을 때만. */
  const [prefill, setPrefill] = useState<RecurringCandidateOut | null>(null);
  const openNew = (candidate: RecurringCandidateOut | null) => {
    setPrefill(candidate);
    setFormTarget("new");
  };
  const [deactivateTarget, setDeactivateTarget] = useState<RecurringOut | null>(null);

  const recurringQuery = useRecurringAll();
  const { data: accounts = [] } = useAccounts();
  const withoutAccount = useRecurringWithoutAccount();
  const withoutAccountIds = useMemo(() => new Set(withoutAccount.map((item) => item.id)), [withoutAccount]);
  // 금액이 매번 다른 반복거래의 예상 금액이 실제와 벌어지면 계획·남은 돈·자동 기록이 계속 어긋난다.
  const suggestionsQuery = useQuery({
    queryKey: QUERY_KEYS.recurringAmountSuggestions,
    queryFn: fetchRecurringAmountSuggestions,
  });
  const suggestions = useMemo(
    () => new Map((suggestionsQuery.data ?? []).map((s) => [s.recurring_id, s])),
    [suggestionsQuery.data],
  );

  const { data: candidates = [] } = useQuery({
    queryKey: QUERY_KEYS.recurringCandidates,
    queryFn: fetchRecurringCandidates,
  });
  const [candidatesExpanded, setCandidatesExpanded] = useState(false);

  const {
    createMutation,
    updateMutation,
    removeMutation: deactivateMutation,
    reactivateMutation,
    unskipMutation,
  } = useRecurringMutations({
    messages: {
      create: "반복 내역을 등록했습니다.",
      update: "수정했습니다.",
      remove: "비활성화했습니다.",
      reactivate: "다시 활성화했습니다.",
    },
    onCreateSuccess: () => setFormTarget(null),
    onUpdateSuccess: () => setFormTarget(null),
    onRemoveSuccess: () => setDeactivateTarget(null),
  });

  const handleSubmit = (values: RecurringFormValues) => {
    const payload = buildRecurringPayload(values, categories);
    if (formTarget && formTarget !== "new") {
      updateMutation.mutate({ id: formTarget.id, payload });
    } else {
      createMutation.mutate(payload);
    }
  };

  const showingForm = formTarget !== null;
  const items = recurringQuery.data?.items;
  const activeItems = useMemo(() => (items ?? []).filter((item) => item.is_active), [items]);
  const inactiveItems = useMemo(() => (items ?? []).filter((item) => !item.is_active), [items]);
  const monthly = useMemo(() => recurringMonthlyTotals(activeItems), [activeItems]);
  const activeGroups = useMemo(
    () =>
      FLOW_GROUPS.map(({ flow, label }) => {
        const rows = activeItems.filter((item) => recurringFlow(item) === flow);
        return { flow, label, rows, monthly: Math.round(rows.reduce((sum, item) => sum + monthlyShare(item), 0)) };
      }).filter((group) => group.rows.length > 0),
    [activeItems],
  );
  const needsAttention = (item: RecurringOut) =>
    suggestions.has(item.id) || Boolean(item.skipped_due_date) || withoutAccountIds.has(item.id);

  const renderActiveRow = (item: RecurringOut) => (
    <RecurringRow
      key={item.id}
      item={item}
      onEdit={() => setFormTarget(item)}
      suggestion={suggestions.get(item.id)}
      onApplySuggestion={() => {
        const suggestion = suggestions.get(item.id);
        if (suggestion) updateMutation.mutate({ id: item.id, payload: { amount: suggestion.suggested_amount } });
      }}
      applying={updateMutation.isPending && updateMutation.variables?.id === item.id}
      onUnskip={(dueDate) => unskipMutation.mutate({ id: item.id, dueDate })}
      unskipping={unskipMutation.isPending && unskipMutation.variables?.id === item.id}
      onShowHistory={onClose}
      accountPicker={
        withoutAccountIds.has(item.id) && (
          <AccountPicker
            item={item}
            accounts={accounts}
            saving={updateMutation.isPending && updateMutation.variables?.id === item.id}
            // 비활성이 된 카드가 남아 있으면 함께 뗀다 — 카드가 있으면 서버가 계좌를 저장된 값으로 되돌린다.
            onSave={(account_id) =>
              updateMutation.mutate({
                id: item.id,
                payload: item.card_id ? { card_id: null, account_id } : { account_id },
              })
            }
          />
        )
      }
      action={{
        label: "비활성화",
        icon: <Power size={16} />,
        onClick: () => setDeactivateTarget(item),
      }}
    />
  );

  return (
    <>
      <Modal
        onClose={onClose}
        title={showingForm ? (formTarget === "new" ? "반복 내역 추가" : "반복 내역 수정") : "반복 내역 관리"}
        size={showingForm ? "sm" : "md"}
        // 폼을 쓰는 중엔 바깥을 잘못 눌러도 입력이 사라지지 않게 닫지 않는다(목록일 땐 닫힘).
        closeOnBackdrop={!showingForm}
      >
        {showingForm ? (
          <div className="p-4 overflow-y-auto">
            <button
              type="button"
              onClick={() => setFormTarget(null)}
              className={`mb-3 flex items-center gap-1 ${TOUCH_TARGET_MIN_HEIGHT} text-sm text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-300`}
            >
              <ChevronLeft size={16} aria-hidden="true" /> 목록으로
            </button>
            <RecurringForm
              categories={categories}
              initial={
                formTarget !== "new"
                  ? formTarget
                  : prefill
                    ? { ...prefill, frequency: "monthly", days_of_month: [prefill.day_of_month] }
                    : undefined
              }
              submitLabel={formTarget === "new" ? "추가" : "저장"}
              submitting={createMutation.isPending || updateMutation.isPending}
              onSubmit={handleSubmit}
              editing={formTarget !== "new"}
            />
          </div>
        ) : (
          <div className="p-4 space-y-3 overflow-y-auto">
            <Button size="sm" icon={<Plus size={14} />} onClick={() => openNew(null)}>
              반복 내역 추가
            </Button>

            {/* 조회 실패를 "등록된 반복 내역이 없습니다"로 보여주면 중복 등록을 유발하므로 에러는 따로 표시한다. */}
            <QueryBoundary
              query={recurringQuery}
              compact
              errorMessage="반복 내역을 불러오지 못했어요"
              loadingFallback={<p className="text-sm text-gray-400 dark:text-gray-500 py-4 text-center">불러오는 중...</p>}
            >
              {(data) => (data.items.length === 0 ? <EmptyState title="등록된 반복 내역이 없습니다" compact /> : null)}
            </QueryBoundary>

            {candidates.length > 0 && (
              <section aria-label="매달 적고 있는 내역" className="rounded-lg border border-gray-200 dark:border-gray-700 p-3">
                <p className="text-sm font-medium text-gray-900 dark:text-gray-50">매달 적고 있는 내역이에요</p>
                <p className="mt-0.5 text-xs text-gray-500 dark:text-gray-400">
                  반복 내역으로 등록하면 다음부터 자동으로 적혀요. 이미 적은 내역은 그대로예요.
                </p>
                <ul className="mt-2 divide-y divide-gray-100 dark:divide-gray-800">
                  {(candidatesExpanded ? candidates : candidates.slice(0, CANDIDATES_VISIBLE)).map((c) => (
                    <li key={`${c.type}:${c.name}`} className="flex items-center justify-between gap-3 py-2">
                      <div className="min-w-0">
                        <p className="truncate text-sm text-gray-900 dark:text-gray-50">{c.name}</p>
                        <p className="text-xs text-gray-500 dark:text-gray-400">
                          {c.category_name} · 매월 {c.day_of_month}일쯤 · {c.amount_varies && "평균 "}
                          {formatKrw(c.amount)}
                        </p>
                      </div>
                      <Button size="sm" variant="outline" onClick={() => openNew(c)} aria-label={`${c.name} 등록`}>
                        등록
                      </Button>
                    </li>
                  ))}
                </ul>
                {candidates.length > CANDIDATES_VISIBLE && (
                  <ShowMoreToggle
                    expanded={candidatesExpanded}
                    hiddenCount={candidates.length - CANDIDATES_VISIBLE}
                    onToggle={() => setCandidatesExpanded((v) => !v)}
                  />
                )}
              </section>
            )}

            {withoutAccount.length > 0 && (
              <p className={`rounded-lg px-3 py-2.5 text-xs ${cautionCalloutClass()} ${cautionCalloutTextClass()}`}>
                통장이 정해지지 않은 반복 내역이 {withoutAccount.length}건 있어요. 통장을 고르면 다음에 기록될 때부터 그 통장
                잔액에 반영되고, 잔액이 모자랄 때 미리 알려 드려요. 카드로 내는 것은 수정에서 카드를 골라 주세요.
              </p>
            )}

            <HolidayRuleNudge items={activeItems} />

            {monthly && <MonthlyTotalsLine totals={monthly} />}

            {activeGroups.map(({ flow, label, rows, monthly: groupMonthly }) => (
              <CollapsibleGroup
                key={flow}
                defaultOpen={activeItems.length <= GROUPS_OPEN_MAX || rows.some(needsAttention)}
                header={
                  <span className="text-sm font-semibold text-gray-700 dark:text-gray-300">
                    {label} {rows.length}건
                  </span>
                }
                amount={groupMonthly > 0 ? `한 달 ${formatKrwCompact(groupMonthly)}` : undefined}
              >
                <div className="divide-y divide-gray-100 dark:divide-gray-800">{rows.map(renderActiveRow)}</div>
              </CollapsibleGroup>
            ))}

            {inactiveItems.length > 0 && (
              <CollapsibleGroup
                defaultOpen={false}
                header={
                  <span className="text-sm font-semibold text-gray-500 dark:text-gray-400">
                    중지된 반복 내역 ({inactiveItems.length})
                  </span>
                }
              >
                <div className="divide-y divide-gray-100 dark:divide-gray-800 opacity-60">
                  {inactiveItems.map((item) => (
                    <RecurringRow
                      key={item.id}
                      item={item}
                      onUnskip={(dueDate) => unskipMutation.mutate({ id: item.id, dueDate })}
                      unskipping={unskipMutation.isPending && unskipMutation.variables?.id === item.id}
                      onShowHistory={onClose}
                      action={{
                        label: "재활성화",
                        icon: <RotateCcw size={16} />,
                        onClick: () => reactivateMutation.mutate(item.id),
                      }}
                    />
                  ))}
                </div>
              </CollapsibleGroup>
            )}
          </div>
        )}
      </Modal>

      {deactivateTarget && (
        <ConfirmModal
          message={`"${deactivateTarget.name}" 반복 내역을 비활성화할까요? 더 이상 새 내역이 자동 생성되지 않습니다.`}
          confirmLabel="비활성화"
          loading={deactivateMutation.isPending}
          onConfirm={() => deactivateMutation.mutate(deactivateTarget.id)}
          onCancel={() => setDeactivateTarget(null)}
        />
      )}
    </>
  );
}
