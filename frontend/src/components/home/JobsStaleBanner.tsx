import { Link } from "react-router-dom";
import { AlertTriangle } from "lucide-react";
import { ROUTES } from "@/constants/routes";
import { cautionCalloutClass, cautionCalloutTextClass } from "@/utils/colors";

/** 트리거가 부를 때마다 도는 예약 작업이 하루 넘게 성공하지 않았을 때(bootstrap `jobs_stale`) — GitHub은 60일 비활성 저장소의
 * 예약 워크플로를 조용히 끈다. 반복거래 자동 기록·알림·백업이 모두 멈추므로 홈 맨 위에 알린다. */
export default function JobsStaleBanner() {
  return (
    <div role="status" className={`rounded-xl p-3 text-sm ${cautionCalloutClass()} ${cautionCalloutTextClass()}`}>
      <p className="flex items-center gap-2 font-semibold">
        <AlertTriangle size={16} aria-hidden="true" />
        자동 작업이 멈췄어요
      </p>
      <p className="mt-1 text-xs">
        알림·백업 같은 자동 작업이 하루 넘게 돌지 않았어요. Supabase의 예약 작업(nestlio-tick)과 GitHub Actions의
        “nestlio scheduled jobs”가 켜져 있는지 확인해 주세요.{" "}
        <Link to={ROUTES.settings} className="underline">
          작업별 기록 보기
        </Link>
      </p>
    </div>
  );
}
