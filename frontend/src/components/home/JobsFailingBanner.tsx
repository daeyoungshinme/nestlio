import { Link } from "react-router-dom";
import { AlertTriangle } from "lucide-react";
import { JOB_LABELS } from "@/constants/jobs";
import { ROUTES } from "@/constants/routes";
import { cautionCalloutClass, cautionCalloutTextClass } from "@/utils/colors";

/** 트리거는 도는데 예약 작업이 연달아 실패할 때(bootstrap `failing_jobs`) — 예: 백업 버킷 설정 오류. 주 트리거(Supabase
 * pg_cron)의 실패는 아무도 받아보지 않으므로 홈에 알린다. 모르는 잡 이름(없앤 잡의 남은 기록)은 그리지 않는다. */
export default function JobsFailingBanner({ jobs }: { jobs: string[] }) {
  const labels = jobs.filter((job) => job in JOB_LABELS).map((job) => JOB_LABELS[job]);
  if (labels.length === 0) return null;
  return (
    <div role="status" className={`rounded-xl p-3 text-sm ${cautionCalloutClass()} ${cautionCalloutTextClass()}`}>
      <p className="flex items-center gap-2 font-semibold">
        <AlertTriangle size={16} aria-hidden="true" />
        자동 작업이 계속 실패해요
      </p>
      <p className="mt-1 text-xs">
        {labels.join(", ")} 작업이 여러 번 연달아 실패했어요. 오류 내용을 확인해 주세요.{" "}
        <Link to={ROUTES.settings} className="underline">
          작업별 기록·최근 오류 보기
        </Link>
      </p>
    </div>
  );
}
