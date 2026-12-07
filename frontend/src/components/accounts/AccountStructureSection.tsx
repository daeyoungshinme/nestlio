import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowDown } from "lucide-react";
import AssignSlotModal from "@/components/accounts/AssignSlotModal";
import Button from "@/components/common/Button";
import CollapsibleHint from "@/components/common/CollapsibleHint";
import MonthPicker from "@/components/common/MonthPicker";
import QueryBoundary from "@/components/common/QueryBoundary";
import StatusBadge from "@/components/common/StatusBadge";
import { fetchAccountStructure } from "@/api/accounts";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { ROUTES, accountsSectionLink } from "@/constants/routes";
import { useAccounts } from "@/hooks/useReferenceData";
import {
  accountSlotStatusBadgeClass,
  amountToneClass,
  cautionCalloutClass,
  cautionCalloutTextClass,
  cautionTextClass,
} from "@/utils/colors";
import { currentYearMonth } from "@/utils/date";
import { formatKrw } from "@/utils/format";
import type {
  AccountStructureMemberOut,
  AccountStructureOut,
  AccountStructureSlotOut,
  AccountStructureSlotStatus,
  IncomeBasis,
} from "@/types";

const SLOT_STATUS_LABEL: Record<AccountStructureSlotStatus, string> = {
  ok: "지정됨",
  missing: "없음",
  duplicate: "여러 개",
  optional: "선택",
};

const BASIS_LABEL: Record<IncomeBasis, string> = {
  plan: "이번 달 수입 계획",
  recent_average: "최근 3개월 실제 수입 평균",
  equal: "수입 정보가 없어 똑같이",
};

/** 자산 › 통장 구성 — 추천 구성(각자 월급·용돈 통장 + 공동 고정비·생활비 통장)에 지금 통장을 맞춰 보고,
 * 그 달 계획으로 누가 어느 통장에 얼마를 보낼지 보여준다. 이체 자체는 은행 앱에서 하고 기록하지 않는다. */
export default function AccountStructureSection() {
  const [yearMonth, setYearMonth] = useState(currentYearMonth);
  const query = useQuery({
    queryKey: QUERY_KEYS.accountStructure(yearMonth),
    queryFn: () => fetchAccountStructure(yearMonth),
  });

  return (
    <div className="space-y-5">
      <div className="flex justify-end">
        <MonthPicker yearMonth={yearMonth} onChange={setYearMonth} />
      </div>
      <QueryBoundary query={query} errorMessage="통장 구성을 불러오지 못했어요" compact>
        {(data) => (
          <>
            <StructureDiagram data={data} />
            <DistributionTable data={data} />
          </>
        )}
      </QueryBoundary>
      <CollapsibleHint summary="월급이 들어오면 공동 몫을 각자 수입 비율대로 공동 통장에 보내고, 용돈은 각자 통장으로 나눠요.">
        고정비 통장에서는 월세·관리비·보험료처럼 정해진 돈이, 생활비 통장에서는 장보기·외식처럼 함께 쓰는 돈이 나가요.
        생활비 카드의 결제계좌를 생활비 통장으로 정해 두면 생활비가 그 통장에서만 빠져 남은 돈을 보기 쉬워요.
        적금·투자·비상금은 저축·투자 상품으로 관리하고, 금액은 계획의 저축·투자 계획을 따라요.
      </CollapsibleHint>
    </div>
  );
}

function StructureDiagram({ data }: { data: AccountStructureOut }) {
  const accountsQuery = useAccounts();
  const [assigning, setAssigning] = useState<AccountStructureSlotOut | null>(null);
  const slotsOf = (role: AccountStructureSlotOut["role"]) => data.slots.filter((s) => s.role === role);
  const ratio = data.members.map((m) => `${m.display_name} ${m.ratio_pct}%`).join(" : ");
  const onAssign = accountsQuery.data ? setAssigning : undefined;

  return (
    <section aria-label="추천 통장 구성" className="space-y-2">
      <SlotGrid slots={slotsOf("salary")} onAssign={onAssign} />
      <FlowArrow label={data.members.length > 1 ? `공동 몫은 수입 비율대로 (${ratio})` : "공동 몫"} />
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
        {[...slotsOf("fixed"), ...slotsOf("living")].map((slot) => (
          <SlotCard key={`${slot.role}-${slot.owner_user_id}`} slot={slot} onAssign={onAssign} />
        ))}
        <div className="rounded-lg border border-gray-200 dark:border-gray-700 p-3">
          <p className="text-sm font-medium text-gray-800 dark:text-gray-100">저축·투자·비상금</p>
          <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">저축·투자 상품으로 관리해요.</p>
          <Link to={accountsSectionLink("저축·투자")} className="mt-1 inline-flex min-h-[44px] items-center text-xs font-medium text-primary">
            상품 보기
          </Link>
        </div>
      </div>
      <FlowArrow label="각자 월급통장에서 용돈" />
      <SlotGrid slots={slotsOf("allowance")} onAssign={onAssign} />
      {assigning && accountsQuery.data && (
        <AssignSlotModal slot={assigning} accounts={accountsQuery.data} onClose={() => setAssigning(null)} />
      )}
    </section>
  );
}

function FlowArrow({ label }: { label: string }) {
  return (
    <div className="flex items-center justify-center gap-1 text-xs text-gray-500 dark:text-gray-400">
      <ArrowDown size={14} aria-hidden />
      <span>{label}</span>
    </div>
  );
}

function SlotGrid({ slots, onAssign }: { slots: AccountStructureSlotOut[]; onAssign?: (slot: AccountStructureSlotOut) => void }) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
      {slots.map((slot) => (
        <SlotCard key={`${slot.role}-${slot.owner_user_id}`} slot={slot} onAssign={onAssign} />
      ))}
    </div>
  );
}

function SlotCard({ slot, onAssign }: { slot: AccountStructureSlotOut; onAssign?: (slot: AccountStructureSlotOut) => void }) {
  const title = slot.owner_name ? `${slot.owner_name} ${slot.label}` : `공동 ${slot.label}`;
  return (
    <div className="rounded-lg border border-gray-200 dark:border-gray-700 p-3">
      <div className="flex items-center justify-between gap-2">
        <p className="text-sm font-medium text-gray-800 dark:text-gray-100">{title}</p>
        <StatusBadge
          label={SLOT_STATUS_LABEL[slot.status]}
          toneClassName={accountSlotStatusBadgeClass(slot.status)}
          size="chip"
        />
      </div>
      {slot.accounts.length > 0 && (
        <p className="mt-1 text-xs text-gray-600 dark:text-gray-300">{slot.accounts.map((a) => a.name).join(", ")}</p>
      )}
      {slot.status === "duplicate" && (
        <p className={`mt-1 text-xs ${cautionTextClass()}`}>한 통장으로 모으면 남은 돈을 보기 쉬워요.</p>
      )}
      {slot.hint && <p className={`mt-1 text-xs ${cautionTextClass()}`}>{slot.hint}</p>}
      {slot.accounts.length === 0 && onAssign && (
        <Button variant="secondary" size="sm" className="mt-2" onClick={() => onAssign(slot)}>
          통장 지정하기
        </Button>
      )}
    </div>
  );
}

function DistributionTable({ data }: { data: AccountStructureOut }) {
  const { shared, emergency_fund: emergencyFund } = data;
  const sharedTotal = Number(shared.fixed) + Number(shared.living) + Number(shared.savings);
  return (
    <section aria-label="이번 달 통장별 배분" className="space-y-3">
      <div>
        <h3 className="text-sm font-semibold text-gray-800 dark:text-gray-100">통장별로 보낼 돈</h3>
        <p className="mt-0.5 text-xs text-gray-500 dark:text-gray-400">
          비율 근거: {BASIS_LABEL[data.basis]} · 공동 몫 {formatKrw(sharedTotal)}
          {Number(shared.shared_income) > 0 && ` (공동 수입 ${formatKrw(shared.shared_income)}을 먼저 채운 뒤)`}
        </p>
      </div>

      {data.notes.map((note) => (
        <p key={note} className={`rounded-lg p-3 text-xs ${cautionCalloutClass()} ${cautionCalloutTextClass()}`}>
          {note}
          {note.includes("계획이 비어") && (
            <>
              {" "}
              <Link to={ROUTES.plan} className="font-medium underline">
                계획 열기
              </Link>
            </>
          )}
        </p>
      ))}

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {data.members.map((member) => (
          <MemberCard key={member.user_id} member={member} />
        ))}
      </div>

      {emergencyFund && Number(emergencyFund.shortfall) > 0 && (
        <p className={`rounded-lg p-3 text-xs ${cautionCalloutClass()} ${cautionCalloutTextClass()}`}>
          비상금이 목표({emergencyFund.target_months}개월치 고정지출 {formatKrw(emergencyFund.target)})보다{" "}
          {formatKrw(emergencyFund.shortfall)} 부족해요. 남는 돈은 비상금부터 채워 보세요.
        </p>
      )}
    </section>
  );
}

function MemberCard({ member }: { member: AccountStructureMemberOut }) {
  const short = Number(member.remaining) < 0;
  const rows: [string, string][] = [
    ["고정비 통장으로", member.fixed],
    ["생활비 통장으로", member.living],
    ["저축·투자로", member.savings],
    ["내 용돈 통장으로", member.allowance],
  ];
  return (
    <div className="rounded-lg border border-gray-200 dark:border-gray-700 p-3">
      <div className="flex items-baseline justify-between">
        <p className="text-sm font-medium text-gray-800 dark:text-gray-100">{member.display_name}</p>
        <p className="text-xs text-gray-500 dark:text-gray-400">수입 {formatKrw(member.income)}</p>
      </div>
      <dl className="mt-2 space-y-1 text-sm">
        {rows.map(([label, amount]) => (
          <div key={label} className="flex justify-between">
            <dt className="text-gray-600 dark:text-gray-300">{label}</dt>
            <dd className="text-gray-900 dark:text-gray-50">{formatKrw(amount)}</dd>
          </div>
        ))}
        <div className="flex justify-between border-t border-gray-100 dark:border-gray-800 pt-1 font-medium">
          <dt className="text-gray-700 dark:text-gray-200">{short ? "부족한 돈" : "남는 돈"}</dt>
          <dd className={amountToneClass(short ? "negative" : "default")}>
            {formatKrw(short ? -Number(member.remaining) : member.remaining)}
          </dd>
        </div>
      </dl>
    </div>
  );
}
