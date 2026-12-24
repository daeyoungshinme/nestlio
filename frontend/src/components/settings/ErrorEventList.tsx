import { useQuery } from "@tanstack/react-query";
import CappedList from "@/components/common/CappedList";
import QueryBoundary from "@/components/common/QueryBoundary";
import { SETTINGS_LIST_VISIBLE } from "@/constants/settings";
import SkeletonCard from "@/components/common/SkeletonCard";
import { fetchErrorEvents } from "@/api/settings";
import { JOB_LABELS } from "@/constants/jobs";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { formatSyncedAt } from "@/utils/format";
import type { ErrorEventOut } from "@/types";

const API_PREFIX = "/api/v1";

/** "job:weekly-backup" → 자동 작업 이름, "GET /api/v1/transactions/{tx_id}" → "GET /transactions/{tx_id}". */
export function errorSourceLabel(source: string): string {
  if (source.startsWith("job:")) {
    const job = source.slice("job:".length);
    return `자동 작업 · ${JOB_LABELS[job] ?? job}`;
  }
  return source.replace(` ${API_PREFIX}/`, " /");
}

/** 처리 안 된 서버 오류·실패한 예약 작업 — 같은 오류는 한 줄에 횟수만(서버가 90일 지난 것은 지운다). */
export default function ErrorEventList() {
  const query = useQuery({ queryKey: QUERY_KEYS.errorEvents, queryFn: fetchErrorEvents });
  return (
    <div className="space-y-2 border-t border-gray-100 dark:border-gray-800 pt-3">
      <h3 className="text-xs font-semibold text-gray-600 dark:text-gray-300">최근 오류</h3>
      <QueryBoundary query={query} compact loadingFallback={<SkeletonCard bare rows={2} />}>
        {(rows) =>
          rows.length === 0 ? (
            <p className="text-xs text-gray-500 dark:text-gray-400">최근 90일 동안 난 오류가 없어요.</p>
          ) : (
            <CappedList items={rows} limit={SETTINGS_LIST_VISIBLE}>
              {(visible) => (
                <ul className="space-y-1.5">
                  {visible.map((row) => (
                    <ErrorRow key={row.id} row={row} />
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

function ErrorRow({ row }: { row: ErrorEventOut }) {
  return (
    <li className="text-xs">
      <div className="flex items-start justify-between gap-2">
        <span className="min-w-0 break-all text-gray-700 dark:text-gray-300">{errorSourceLabel(row.source)}</span>
        <span className="shrink-0 text-right text-gray-500 dark:text-gray-400">
          {formatSyncedAt(row.last_seen_at)}
          {row.count > 1 && ` · ${row.count}번`}
        </span>
      </div>
      <p className="break-all text-gray-500 dark:text-gray-400" title={row.last_request_id ?? undefined}>
        {row.error_type}
        {row.last_message && ` — ${row.last_message}`}
      </p>
    </li>
  );
}
