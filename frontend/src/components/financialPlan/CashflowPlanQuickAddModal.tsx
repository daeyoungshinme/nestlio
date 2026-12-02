import Modal from "@/components/common/Modal";
import QueryBoundary from "@/components/common/QueryBoundary";
import SkeletonCard from "@/components/common/SkeletonCard";
import TransactionForm from "@/components/transactions/TransactionForm";
import { useAuthStore } from "@/stores/authStore";
import { useCreateTransaction } from "@/hooks/useInvalidateTransactionRelated";
import { useAccounts, useSavingsProducts, useUsers } from "@/hooks/useReferenceData";
import { currentDateIso } from "@/utils/date";
import { toast } from "@/utils/toast";
import type { CashflowPlanItemOut, CategoryOut } from "@/types";
import { cautionTextClass } from "@/utils/colors";

interface Props {
  item: CashflowPlanItemOut;
  /** 수입 계획 항목도 등록할 수 있어야 하므로 지출 전용이 아닌 전체 카테고리를 받는다. */
  categories: CategoryOut[];
  onClose: () => void;
  /** 거래 등록이 끝난 뒤 호출 — 부모가 현금흐름계획/예산 쿼리를 무효화한다
   * (거래 목록/대시보드 등은 useCreateTransaction이 직접 처리). */
  onAdded: () => void;
}

export default function CashflowPlanQuickAddModal({ item, categories, onClose, onAdded }: Props) {
  const accountsQuery = useAccounts();
  const savingsProductsQuery = useSavingsProducts();
  const usersQuery = useUsers();
  const currentUserId = useAuthStore((s) => s.userId);

  const quickAddMutation = useCreateTransaction(() => {
    onAdded();
    onClose();
    toast("가계부에 추가했습니다.", "success");
  });

  return (
    <Modal onClose={onClose} title="가계부에 추가">
      <div className="p-6 overflow-y-auto">
        {item.category_id === null && (
          <p className={`mb-3 text-xs ${cautionTextClass()}`}>
            이 계획 항목엔 카테고리가 없어요. 아래에서 카테고리를 확인해 주세요.
          </p>
        )}
        {/* 조회가 실패하면 스켈레톤에 갇히지 않고 다시 시도할 수 있어야 한다. */}
        <QueryBoundary
          queries={[accountsQuery, savingsProductsQuery, usersQuery]}
          loadingFallback={<SkeletonCard rows={4} />}
          errorMessage="입력 양식을 불러오지 못했습니다."
        >
          {() => (
            <TransactionForm
              categories={categories}
              accounts={accountsQuery.data!}
              savingsProducts={savingsProductsQuery.data!}
              users={usersQuery.data!}
              currentUserId={currentUserId ?? undefined}
              // 새 거래다 — 카테고리 없는 항목은 메모(항목 이름)로 카테고리를 제안하고, 마지막 결제를 기억한다.
              // 금액·카테고리는 계획 항목으로 이미 채웠으니 "자주 쓰는 항목" 칩은 숨긴다.
              isNew
              showQuickPicks={false}
              submitLabel="추가"
              submitting={quickAddMutation.isPending}
              initialValues={{
                amount: item.amount,
                type: item.section === "income" ? "income" : "expense",
                category_id: item.category_id !== null ? String(item.category_id) : "",
                transaction_date: currentDateIso(),
                description: item.category_id === null ? item.name : "",
                // 계획 항목의 사람을 그대로 — 없으면 지출은 나, 수입은 공통(가계부 새 입력과 같은 기본값)
                owner_user_id:
                  item.owner_user_id ?? (item.section === "income" ? "" : (currentUserId ?? "")),
              }}
              onSubmit={(payload) => quickAddMutation.mutateAsync(payload)}
            />
          )}
        </QueryBoundary>
      </div>
    </Modal>
  );
}
