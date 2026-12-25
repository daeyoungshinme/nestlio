import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import AmountInput from "@/components/common/AmountInput";
import Button from "@/components/common/Button";
import QueryBoundary from "@/components/common/QueryBoundary";
import SkeletonCard from "@/components/common/SkeletonCard";
import { SettingsSectionCard, ToggleRow } from "@/components/settings/shared";
import { fetchAllowances, setAllowances } from "@/api/settings";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { toAmountInputValue } from "@/utils/format";
import { invalidateKeys } from "@/utils/queryClient";
import { toast } from "@/utils/toast";
import type { AllowanceOut } from "@/types";

/** 부부 각자의 월 용돈 — 그 사람이 쓴 변동·비정기 지출(공통·고정비·저축 제외)과 비교해 홈에 보여준다.
 * 0원(비움)이면 그 사람은 용돈 예산을 쓰지 않는다. */
export default function AllowanceSection() {
  const query = useQuery({ queryKey: QUERY_KEYS.allowances, queryFn: fetchAllowances });
  return (
    <SettingsSectionCard title="각자 용돈">
      <QueryBoundary query={query} compact loadingFallback={<SkeletonCard bare rows={2} />}>
        {/* 저장된 값이 바뀔 때만 폼을 새로 그린다 — dataUpdatedAt을 key로 두면 포커스 복귀 refetch(값은 그대로)마다
            입력 중인 금액이 날아간다. 배우자가 바꾼 값·저장 직후 값은 반영된다. */}
        {(rows) => <AllowanceForm key={rows.map((r) => `${r.user_id}:${r.amount}:${r.rollover}`).join("|")} rows={rows} />}
      </QueryBoundary>
    </SettingsSectionCard>
  );
}

function AllowanceForm({ rows }: { rows: AllowanceOut[] }) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<Record<string, string>>(() =>
    Object.fromEntries(rows.map((r) => [r.user_id, Number(r.amount) > 0 ? toAmountInputValue(r.amount) : ""])),
  );
  const [rollover, setRollover] = useState<Record<string, boolean>>(() =>
    Object.fromEntries(rows.map((r) => [r.user_id, r.rollover ?? false])),
  );
  const mutation = useMutation({
    mutationFn: setAllowances,
    onSuccess: () => {
      invalidateKeys(queryClient, [QUERY_KEYS.allowances, QUERY_KEYS.dashboardAll, QUERY_KEYS.accountStructureAll]);
      toast("용돈을 저장했어요.", "success");
    },
  });

  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        mutation.mutate({
          items: rows.map((r) => ({ user_id: r.user_id, amount: draft[r.user_id] || "0", rollover: rollover[r.user_id] })),
        });
      }}
    >
      <p className="text-xs text-gray-500 dark:text-gray-400">
        각자 쓴 변동·비정기 지출(공통 지출·고정비·저축 제외)을 이 금액과 비교해 홈에 보여줘요. 비워 두면 쓰지 않아요.
        넘기기를 켜면 지난달 용돈도 지금 정한 금액으로 계산해요 — 이번 달에 금액을 바꾸면 지난달 몫도 바뀐 금액으로 봐요.
      </p>
      <div className="grid gap-3 sm:grid-cols-2">
        {rows.map((r) => (
          <div key={r.user_id} className="space-y-2">
            <AmountInput
              label={`${r.display_name} 월 용돈`}
              value={draft[r.user_id] ?? ""}
              onChange={(value) => setDraft((d) => ({ ...d, [r.user_id]: value }))}
              className="w-full"
            />
            <ToggleRow
              label="남은 용돈 다음 달로 넘기기"
              hint="남으면 다음 달에 더하고, 넘치면 그만큼 빼요(0원 아래로는 안 내려가요)."
              checked={rollover[r.user_id] ?? false}
              onChange={(next) => setRollover((d) => ({ ...d, [r.user_id]: next }))}
            />
          </div>
        ))}
      </div>
      <Button type="submit" loading={mutation.isPending}>
        저장
      </Button>
    </form>
  );
}
