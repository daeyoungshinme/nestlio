import { ExternalLink } from "lucide-react";
import AssetRow from "@/components/accounts/AssetRow";
import { MaturityText, ProductBadges, ReturnAmountText } from "@/components/accounts/productRowParts";
import { GROWLIO_APP_URL, growlioPortfolioUrl, isGrowlioLinkedInvestment } from "@/constants/growlio";
import { formatKrw, resolveOwnerLabel } from "@/utils/format";
import type { FinancialGoalOut, SavingsProductMaturityOut, SavingsProductOut, UserOut } from "@/types";

interface Props {
  product: SavingsProductOut;
  /** 이번 달 계획액 — 계획을 불러오기 전이면 null(표시 안 함). */
  monthlyPlan: string | null;
  /** 만기일을 넣은 예적금만 — 없거나 아직 못 불러왔으면 null. */
  maturity: SavingsProductMaturityOut | null;
  users: UserOut[] | undefined;
  linkedGoals: FinancialGoalOut[];
  syncPending: boolean;
  onSync: () => void;
  onEdit: () => void;
  onDelete: () => void;
}

/** 자산 › 저축·투자 한 행 — 유형·목표 배지, 이번 달 계획, 원금·평가손익, growlio 동기화·포트폴리오 링크. 월별 계획 링크는
 * 모든 행이 같은 곳(계획 › 이번 달)이라 섹션 위에 한 번만 둔다(`SavingsProductsSection`). */
export default function SavingsProductRow({
  product,
  monthlyPlan,
  maturity,
  users,
  linkedGoals,
  syncPending,
  onSync,
  onEdit,
  onDelete,
}: Props) {
  const showsExternalLink = isGrowlioLinkedInvestment(product) && !!GROWLIO_APP_URL;

  return (
    <AssetRow
      name={product.name}
      linked={!!product.growlio_account_id}
      meta={
        <>
          <ProductBadges product={product} linkedGoals={linkedGoals} />
          <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
            {resolveOwnerLabel(product.owner_user_id, users)}
            {monthlyPlan !== null && ` · 월 ${formatKrw(monthlyPlan)}`}
            <ReturnAmountText product={product} label="원금" />
          </p>
          {maturity && <MaturityText maturity={maturity} />}
        </>
      }
      amount={<p className="mt-1 text-base font-bold text-gray-900 dark:text-gray-50">{formatKrw(product.current_balance)}</p>}
      lastSyncedAt={product.last_synced_at}
      sync={{ onSync, pending: syncPending }}
      actions={
        showsExternalLink
          ? [
              {
                icon: <ExternalLink size={16} />,
                label: "growlio에서 포트폴리오 보기",
                href: growlioPortfolioUrl(product.growlio_account_id as string),
              },
            ]
          : []
      }
      onEdit={onEdit}
      onDelete={onDelete}
      deleteLabel="비활성화"
      menuAriaLabel={`${product.name} 작업 더 보기`}
    />
  );
}
