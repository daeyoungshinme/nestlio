import StatusBadge from "@/components/common/StatusBadge";
import { cautionTextClass, linkedGoalBadgeStyle, neutralBadgeClass, returnRateTextColor, savingsProductTypeBadgeStyle, savingsProductTypeLabel } from "@/utils/colors";
import { formatDate, formatKrw, formatReturnPct } from "@/utils/format";
import { isMaturityNear, maturityLabel } from "@/utils/maturity";
import type { FinancialGoalOut, SavingsProductMaturityOut, SavingsProductOut } from "@/types";

/** 저축·투자/부동산 행이 함께 쓰는 조각 — 두 섹션이 같은 마크업을 복붙하던 것을 모았다. */

/** 이 상품을 자금원으로 연동한 목표들. */
export function goalsLinkedToProduct(goals: FinancialGoalOut[] | undefined, productId: number): FinancialGoalOut[] {
  return goals?.filter((g) => g.funding_sources.some((fs) => fs.type === "savings_product" && fs.id === productId)) ?? [];
}

/** growlio 가져오기 모달이 "이미 가져온 계좌"를 거르는 id 집합. */
export function growlioIdSet(ids: (string | null)[]): Set<string> {
  return new Set(ids.filter((id): id is string => !!id));
}

/** 유형 칩 · 연동 목표 배지 · 수익률 — 행 이름 아래 첫 줄. */
export function ProductBadges({ product, linkedGoals }: { product: SavingsProductOut; linkedGoals: FinancialGoalOut[] }) {
  return (
    <div className="flex items-center gap-1.5 flex-wrap mt-1">
      <StatusBadge
        size="chip"
        label={savingsProductTypeLabel(product.product_type)}
        toneClassName={savingsProductTypeBadgeStyle(product.product_type)}
        className="shrink-0"
      />
      {(product.pension_type || product.is_housing_subscription) && (
        <StatusBadge
          size="chip"
          label={product.is_housing_subscription ? "주택청약" : product.pension_type === "irp" ? "IRP" : "연금저축"}
          toneClassName={neutralBadgeClass()}
          className="shrink-0"
        />
      )}
      {linkedGoals.length > 0 && (
        <StatusBadge
          size="chip"
          label={`목표: ${linkedGoals[0].name}${linkedGoals.length > 1 ? ` 외 ${linkedGoals.length - 1}건` : ""}`}
          toneClassName={linkedGoalBadgeStyle()}
          className="shrink-0 max-w-[140px] sm:max-w-[220px] truncate"
          title={`목표: ${linkedGoals.map((g) => g.name).join(", ")}`}
        />
      )}
      {product.return_rate_pct !== null && (
        <span className={`shrink-0 text-[11px] font-semibold ${returnRateTextColor(Number(product.return_rate_pct))}`}>
          {formatReturnPct(product.return_rate_pct, true)}
        </span>
      )}
    </div>
  );
}

/** " · 원금 X (+Y)" — 평가손익이 있을 때만. 부동산은 label="매입가". */
export function ReturnAmountText({ product, label }: { product: SavingsProductOut; label: string }) {
  if (product.return_amount === null) return null;
  return (
    <span className={returnRateTextColor(Number(product.return_rate_pct))}>
      {" "}
      · {label} {formatKrw(product.principal_amount)} ({Number(product.return_amount) > 0 ? "+" : ""}
      {formatKrw(product.return_amount)})
    </span>
  );
}

/** 예적금 만기 한 줄 — 남은 날과 예상 수령액(추정). 만기가 됐으면 할 일을 안내한다. */
export function MaturityText({ maturity }: { maturity: SavingsProductMaturityOut }) {
  const { estimate, days_left } = maturity;
  return (
    <div className="mt-1 text-xs">
      <p className={isMaturityNear(days_left) ? cautionTextClass() : "text-gray-500 dark:text-gray-400"}>
        {maturityLabel(days_left)} · {formatDate(maturity.maturity_date)}
      </p>
      {estimate && (
        <p className="text-gray-500 dark:text-gray-400">
          받을 돈 약 {formatKrw(estimate.total_after_tax)} (세후 이자 {formatKrw(estimate.interest_after_tax)} · 단리·일반과세 추정)
        </p>
      )}
      {days_left <= 0 && (
        <p className="text-gray-500 dark:text-gray-400">
          다시 맡겼으면 만기일을 새로 넣고, 찾았으면 비활성화해 주세요.
        </p>
      )}
    </div>
  );
}
