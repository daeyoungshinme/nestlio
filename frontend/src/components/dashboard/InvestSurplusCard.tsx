import { useId, useState } from "react";
import { ExternalLink, PlusCircle, ShieldCheck, TrendingUp } from "lucide-react";
import { GROWLIO_APP_URL, growlioPortfolioUrl, isGrowlioLinkedInvestment } from "@/constants/growlio";
import { formatKrw } from "@/utils/format";
import type { GoalAcceleration } from "@/utils/goalAcceleration";
import type { SavingsProductOut, SurplusAllocationOut } from "@/types";
import { cautionCalloutClass, cautionCalloutTextClass, cautionTextClass } from "@/utils/colors";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { INPUT_SM, LABEL_SM } from "@/constants/inputStyles";

interface Props {
  surplusAllocation: SurplusAllocationOut;
  investmentProducts: SavingsProductOut[];
  /** 고른 상품에 여유자금을 저축·투자 내역으로 바로 기록하는 콜백 — 대시보드가 빠른 추가 모달을
   * 그 상품·금액으로 미리 채워 연다. growlio 연동 상품이면 저장 시 growlio 입금에도 반영된다
   * (transaction_service._push_growlio). */
  onRecordInvestment?: (product: SavingsProductOut, amount: string) => void;
  /** 대시보드 대표 목표(우선순위 1위)의 growlio 연동 계좌 id와, 이번 여유자금을 넣었을 때의
   * 예상 단축 개월 수 — 그 계좌를 고르면(기본 선택) "목표를 N개월 앞당길 수 있어요" 문구를
   * 덧붙인다. 목표가 growlio에 연동돼 있지 않거나 앞당길 수 없으면 null. */
  topGoalGrowlioAccountId?: string | null;
  topGoalAcceleration?: GoalAcceleration | null;
  /** 다른 카드(홈 MonthFlowCard) 안에 붙일 때 — 카드 테두리 대신 위쪽 구분선만 쓴다. */
  embedded?: boolean;
}

/** 이번달 여유자금(coaching_engine.recommend_surplus_allocation)을 비상금 보충분과 투자
 * 가능분으로 나눠 보여준다. 투자 계좌는 몇 개든 고르는 칸 하나 + 버튼 두 개로 — 계좌마다
 * 버튼 줄을 그리면 계좌가 열 개를 넘을 때 홈 한 화면을 다 차지했다. */
export default function InvestSurplusCard({
  surplusAllocation,
  investmentProducts,
  onRecordInvestment,
  topGoalGrowlioAccountId,
  topGoalAcceleration,
  embedded = false,
}: Props) {
  const selectId = useId();
  const [pickedId, setPickedId] = useState<number | null>(null);
  if (!GROWLIO_APP_URL) return null;
  const emergencyFundPortion = Number(surplusAllocation.emergency_fund_portion);
  const investablePortion = Number(surplusAllocation.investable_portion);
  const isGoalLinked = (p: SavingsProductOut) =>
    !!topGoalGrowlioAccountId && p.growlio_account_id === topGoalGrowlioAccountId;
  // 목표에 연결된 계좌를 맨 앞(기본 선택)으로 — 나머지는 서버 순서 그대로.
  const linked = investmentProducts.filter(isGrowlioLinkedInvestment);
  const targets = [...linked.filter(isGoalLinked), ...linked.filter((p) => !isGoalLinked(p))];
  const showInvestSection = investablePortion > 0 && targets.length > 0;
  if (emergencyFundPortion <= 0 && !showInvestSection) return null;
  // 고른 계좌가 목록에서 빠졌으면(보관·연동 해제) 기본값으로 되돌린다.
  const selected = targets.find((p) => p.id === pickedId) ?? targets[0];

  return (
    <div className={embedded ? "pt-3 border-t border-gray-100 dark:border-gray-800 space-y-3" : "card space-y-3"}>
      <div className="flex items-center gap-2 text-sm">
        <TrendingUp size={16} className="text-primary-600 dark:text-primary-400 shrink-0" />
        <span className="font-medium text-gray-700 dark:text-gray-300">
          이번 달 아직 저축·투자로 옮기지 않은 여유자금
        </span>
      </div>

      {emergencyFundPortion > 0 && (
        <div className={`flex items-start gap-2 rounded-lg ${cautionCalloutClass()} px-3 py-2`}>
          <ShieldCheck size={16} className={`${cautionTextClass()} shrink-0 mt-0.5`} />
          <p className={`text-xs ${cautionCalloutTextClass()}`}>
            비상금이 목표치보다 부족해요. {formatKrw(surplusAllocation.emergency_fund_portion)}은 비상금으로
            먼저 채워보세요.
          </p>
        </div>
      )}

      {showInvestSection && selected && (
        <>
          <p className="text-2xl font-bold text-gray-900 dark:text-gray-50">
            {formatKrw(surplusAllocation.investable_portion)}
          </p>
          <div className="space-y-2 pt-1">
            {targets.length > 1 ? (
              <div>
                <label htmlFor={selectId} className={`block mb-1 ${LABEL_SM}`}>
                  넣을 계좌
                </label>
                <select
                  id={selectId}
                  value={selected.id}
                  onChange={(e) => setPickedId(Number(e.target.value))}
                  className={`w-full ${INPUT_SM}`}
                >
                  {targets.map((product) => (
                    <option key={product.id} value={product.id}>
                      {isGoalLinked(product) ? `${product.name} · 목표 연결` : product.name}
                    </option>
                  ))}
                </select>
              </div>
            ) : (
              <p className="text-sm text-gray-700 dark:text-gray-300">
                넣을 계좌 <span className="font-semibold">{selected.name}</span>
              </p>
            )}
            <div className="flex flex-wrap items-center gap-2">
              {onRecordInvestment && (
                <button
                  type="button"
                  onClick={() => onRecordInvestment(selected, surplusAllocation.investable_portion)}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 ${TOUCH_TARGET_MIN_HEIGHT} rounded-lg text-xs font-semibold text-white bg-primary-600 hover:bg-primary-700 transition-colors`}
                >
                  <PlusCircle size={12} />
                  {/* 금액은 바로 위 큰 숫자, 계좌는 바로 위 칸에 보여 버튼 문구에선 뺀다. */}
                  저축 기록
                </button>
              )}
              <a
                href={growlioPortfolioUrl(selected.growlio_account_id!)}
                target="_blank"
                rel="noopener noreferrer"
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 ${TOUCH_TARGET_MIN_HEIGHT} rounded-lg text-xs font-semibold text-primary-600 dark:text-primary-400 bg-primary-50 dark:bg-primary-950 hover:bg-primary-100 dark:hover:bg-primary-900 transition-colors`}
              >
                <ExternalLink size={12} />
                포트폴리오 열기
              </a>
            </div>
          </div>
          {topGoalAcceleration && isGoalLinked(selected) && (
            <p className="text-xs text-primary-600 dark:text-primary-400">
              지금 넣으면 우리 부부 목표 달성을 {topGoalAcceleration.monthsSaved}개월 앞당길 수 있어요
            </p>
          )}
        </>
      )}
    </div>
  );
}
