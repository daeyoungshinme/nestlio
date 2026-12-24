import { useMutation, useQuery } from "@tanstack/react-query";
import { Download, RotateCcw } from "lucide-react";
import Button from "@/components/common/Button";
import CappedList from "@/components/common/CappedList";
import QueryBoundary from "@/components/common/QueryBoundary";
import SkeletonCard from "@/components/common/SkeletonCard";
import ErrorEventList from "@/components/settings/ErrorEventList";
import JobStatusList from "@/components/settings/JobStatusList";
import { SettingsSectionCard } from "@/components/settings/shared";
import { SETTINGS_LIST_VISIBLE } from "@/constants/settings";
import { fetchHouseholdExport } from "@/api/settings";
import { fetchDeletedTransactions } from "@/api/transactions";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { useRestoreDeletedTransaction } from "@/hooks/useInvalidateTransactionRelated";
import { currentDateIso } from "@/utils/date";
import { triggerBlobDownload } from "@/utils/download";
import { formatDate, formatKrw } from "@/utils/format";
import { absAmount, amountSign, isRefund } from "@/utils/refund";
import type { DeletedTransactionOut } from "@/types";

/** 데이터 지키기 — 가구 데이터 전체 내려받기(JSON), 최근 30일 안에 지운 거래 되돌리기, 예약 작업 기록, 최근 오류.
 * 주간 자동 백업(Supabase Storage)은 서버가 하므로 여기서는 안내와 마지막 성공 시각만 보인다. */
export default function DataSafetySection() {
  const exportMutation = useMutation({
    mutationFn: fetchHouseholdExport,
    onSuccess: (blob) => triggerBlobDownload(blob, `nestlio-backup-${currentDateIso().replaceAll("-", "")}.json`),
  });

  return (
    <SettingsSectionCard title="데이터 지키기">
      <div className="space-y-2">
        <p className="text-xs text-gray-500 dark:text-gray-400">
          가계부·계획·목표·일정 등 우리 집 데이터 전체를 파일 하나로 내려받아요. 매주 월요일 새벽에는 자동 백업도
          남겨요(최근 8주).
        </p>
        <Button
          variant="secondary"
          size="sm"
          icon={<Download size={14} />}
          loading={exportMutation.isPending}
          onClick={() => exportMutation.mutate()}
        >
          전체 데이터 내려받기
        </Button>
      </div>
      <DeletedTransactionsList />
      <JobStatusList />
      <ErrorEventList />
    </SettingsSectionCard>
  );
}

function DeletedTransactionsList() {
  const query = useQuery({ queryKey: QUERY_KEYS.deletedTransactions, queryFn: fetchDeletedTransactions });
  const restore = useRestoreDeletedTransaction();

  return (
    <div className="space-y-2 border-t border-gray-100 dark:border-gray-800 pt-3">
      <h3 className="text-xs font-semibold text-gray-600 dark:text-gray-300">최근 삭제한 거래 (30일)</h3>
      <QueryBoundary query={query} compact loadingFallback={<SkeletonCard bare rows={2} />}>
        {(rows) =>
          rows.length === 0 ? (
            <p className="text-xs text-gray-500 dark:text-gray-400">최근 30일 안에 지운 거래가 없어요.</p>
          ) : (
            // 서버는 100건까지 준다 — 한꺼번에 지운 뒤엔 아래 자동 작업·오류 기록이 한참 밀려 앞 몇 건만 보인다.
            <CappedList items={rows} limit={SETTINGS_LIST_VISIBLE}>
              {(visible) => (
                <ul className="divide-y divide-gray-100 dark:divide-gray-800">
                  {visible.map((row) => (
                    <DeletedRow
                      key={row.id}
                      row={row}
                      restoring={restore.isPending && restore.variables === row.id}
                      onRestore={() => restore.mutate(row.id)}
                    />
                  ))}
                </ul>
              )}
            </CappedList>
          )
        }
      </QueryBoundary>
    </div>
  );
}

function DeletedRow({
  row,
  restoring,
  onRestore,
}: {
  row: DeletedTransactionOut;
  restoring: boolean;
  onRestore: () => void;
}) {
  const label = row.description || row.category_name || "내역";
  return (
    <li className="flex items-center justify-between gap-2 py-2">
      <div className="min-w-0">
        <p className="truncate text-sm text-gray-700 dark:text-gray-300">
          {label} · {isRefund(row) && "환불 "}
          {amountSign(row)}
          {formatKrw(absAmount(row.amount))}
        </p>
        <p className="text-xs text-gray-500 dark:text-gray-400">
          {formatDate(row.transaction_date)} 거래
          {row.category_name && row.description ? ` · ${row.category_name}` : ""} · {formatDate(row.deleted_at.slice(0, 10))}
          {row.deleted_by_name ? ` ${row.deleted_by_name}님이` : ""} 삭제
        </p>
      </div>
      <Button
        size="sm"
        variant="secondary"
        icon={<RotateCcw size={14} />}
        loading={restoring}
        onClick={onRestore}
        aria-label={`${label} 되돌리기`}
      >
        되돌리기
      </Button>
    </li>
  );
}
