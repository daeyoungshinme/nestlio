import { useQuery } from "@tanstack/react-query";
import QueryBoundary from "@/components/common/QueryBoundary";
import SkeletonCard from "@/components/common/SkeletonCard";
import { fetchJobStatus } from "@/api/settings";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { cautionTextClass } from "@/utils/colors";
import { formatSyncedAt } from "@/utils/format";
import type { JobStatusOut } from "@/types";

/** JOB_REGISTRY 이름 → 화면 이름 — 키 집합은 tests/test_dev_tooling.py가 JOB_REGISTRY와 대조한다. */
export const JOB_LABELS: Record<string, string> = {
  "daily-due-date-check": "반복거래 자동 기록 (매일 7시)",
  "weekly-summary-email": "주간 요약 (월 8시)",
  "monthly-summary-email": "월간 요약 (1일 8시)",
  "daily-threshold-safety-net": "예산·목표 확인 (매일 20시)",
  "monthly-net-worth-snapshot": "순자산 기록 (1일)",
  "event-reminder-check": "일정 리마인더 (수시)",
  "weekly-backup": "자동 백업 (월 3시)",
};

/** 예약 작업별 마지막 성공 시각 — 멈춤 여부를 부부가 직접 확인하는 곳(홈 배너는 일정 리마인더 기준). */
export default function JobStatusList() {
  const query = useQuery({ queryKey: QUERY_KEYS.jobStatus, queryFn: fetchJobStatus });
  return (
    <div className="space-y-2 border-t border-gray-100 dark:border-gray-800 pt-3">
      <h3 className="text-xs font-semibold text-gray-600 dark:text-gray-300">자동 작업 기록</h3>
      <QueryBoundary query={query} compact loadingFallback={<SkeletonCard bare rows={3} />}>
        {(rows) => (
          <ul className="space-y-1">
            {rows.map((row) => (
              <JobRow key={row.job_name} row={row} />
            ))}
          </ul>
        )}
      </QueryBoundary>
    </div>
  );
}

function JobRow({ row }: { row: JobStatusOut }) {
  // 마지막 실패가 마지막 성공보다 나중이면 지금 실패 중
  // (ISO 문자열 사전순 비교는 소수 초 자릿수가 다르면 틀린다 — 시각으로 비교)
  const failing =
    row.last_failed_at !== null &&
    (row.last_succeeded_at === null || Date.parse(row.last_failed_at) > Date.parse(row.last_succeeded_at));
  return (
    <li className="flex items-start justify-between gap-2 text-xs">
      <span className="text-gray-700 dark:text-gray-300">{JOB_LABELS[row.job_name] ?? row.job_name}</span>
      <span className={`shrink-0 text-right ${failing ? cautionTextClass() : "text-gray-500 dark:text-gray-400"}`}>
        {row.last_succeeded_at ? `${formatSyncedAt(row.last_succeeded_at)} 성공` : "기록 없음"}
        {failing && row.last_failed_at && (
          <span className="block" title={row.last_error ?? undefined}>
            {formatSyncedAt(row.last_failed_at)} 실패
          </span>
        )}
      </span>
    </li>
  );
}
