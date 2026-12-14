import { useId, useState } from "react";
import { ChevronDown } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { fetchMonthOutlook } from "@/api/dashboard";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { amountToneClass } from "@/utils/colors";
import { formatKrw } from "@/utils/format";
import type { MonthOutlookOut } from "@/types";

/** 홈 "이번 달 흐름" 맨 위 — 이번 달 앞으로 쓸 수 있는 돈과 하루 금액, 누르면 계산 내역. 보조 정보라 로딩 중·실패거나
 * 수입 계획도 기록도 없으면 그리지 않는다. `today`가 쿼리 키에 있어 날이 바뀌면 하루 금액을 새로 받는다. */
export default function MonthOutlook({ today }: { today: string }) {
  const [open, setOpen] = useState(false);
  const detailId = useId();
  const { data } = useQuery({ queryKey: QUERY_KEYS.monthOutlook(today), queryFn: fetchMonthOutlook });
  if (!data || Number(data.expected_income) <= 0) return null;
  const available = Number(data.available);
  const short = available < 0;

  return (
    <div className="border-b border-gray-100 pb-3 dark:border-gray-800">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-controls={detailId}
        className={`flex w-full items-center justify-between gap-2 text-left ${TOUCH_TARGET_MIN_HEIGHT}`}
      >
        <span className="min-w-0">
          <span className="block text-xs text-gray-500 dark:text-gray-400">
            {short ? "이번 달 이대로면 부족한 돈" : "이번 달 앞으로 쓸 수 있는 돈"}
          </span>
          <span className={`block text-xl font-bold ${amountToneClass(short ? "negative" : "default")}`}>
            {formatKrw(Math.abs(available))}
          </span>
          {data.daily !== null && (
            <span className="block text-xs text-gray-500 dark:text-gray-400">
              하루 {formatKrw(data.daily)} · 오늘 포함 {data.days_left}일
            </span>
          )}
        </span>
        <ChevronDown
          size={16}
          className={`shrink-0 text-gray-400 transition-transform ${open ? "rotate-180" : ""}`}
          aria-hidden="true"
        />
      </button>
      <div id={detailId} hidden={!open}>
        <OutlookDetail data={data} />
      </div>
    </div>
  );
}

function deductSign(amount: string): string {
  const n = Number(amount);
  return n > 0 ? "−" : n < 0 ? "+" : "";
}

function OutlookDetail({ data }: { data: MonthOutlookOut }) {
  const rows = [
    ["예상 수입", data.expected_income, false],
    ["쓴 돈", data.spent, true],
    ["저축한 돈", data.saved, true],
    ["남은 고정비", data.remaining_fixed, true],
    ["남은 변동비 반복거래", data.remaining_flexible, true],
    ["남은 큰 비정기 지출", data.remaining_irregular, true],
    ["남은 저축", data.remaining_savings, true],
  ] as const;
  return (
    <div className="mt-2 space-y-2">
      <dl className="space-y-1 text-xs">
        {rows.map(([label, amount, minus]) => (
          <div key={label} className="flex justify-between gap-2">
            <dt className="text-gray-500 dark:text-gray-400">{label}</dt>
            <dd className="tabular-nums text-gray-700 dark:text-gray-300">
              {/* 지난달 구매분 환불이 더 많으면 쓴 돈이 음수 — 돌아온 돈이라 "+" */}
              {minus ? deductSign(amount) : ""}
              {formatKrw(Math.abs(Number(amount)))}
            </dd>
          </div>
        ))}
      </dl>
      <p className="text-xs text-gray-500 dark:text-gray-400">
        수입은 계획과 (들어온 돈 + 남은 반복 수입) 중 큰 쪽, 고정비·비정기·저축은 계획에서 남은 금액과 남은 반복거래 중 큰 쪽이에요.
        매달 나눠 잡은 비정기 예산과 할부는 빼지 않았어요.
      </p>
    </div>
  );
}
