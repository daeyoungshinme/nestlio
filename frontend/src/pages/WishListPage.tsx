import { useState } from "react";
import { ArrowLeft, Plus, ShoppingBag } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { dropWishItem, fetchWishItems, makeWishItemGoal, reopenWishItem, voteWishItem } from "@/api/wishItems";
import Button from "@/components/common/Button";
import CollapsibleGroup from "@/components/common/CollapsibleGroup";
import ConfirmModal from "@/components/common/ConfirmModal";
import EmptyState from "@/components/common/EmptyState";
import QueryBoundary from "@/components/common/QueryBoundary";
import WishBuyModal from "@/components/wishItems/WishBuyModal";
import WishItemCard from "@/components/wishItems/WishItemCard";
import WishItemFormModal from "@/components/wishItems/WishItemFormModal";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { goalDetailLink, ROUTES } from "@/constants/routes";
import { TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { useGoals, useUsers } from "@/hooks/useReferenceData";
import { useAuthStore } from "@/stores/authStore";
import { formatKrw } from "@/utils/format";
import { invalidateKeys } from "@/utils/queryClient";
import { toast } from "@/utils/toast";
import { groupWishItemsByPriority, WISH_PRIORITY_LABEL } from "@/utils/wishItems";
import type { WishItemOut, WishVote } from "@/types";

type FormState = { item?: WishItemOut } | null;

/** 함께 사기 목록 — 부부가 사고 싶은 물건을 올리고 의견을 남긴다. 주 메뉴에 없고 목표 화면 위·알림함에서 들어온다. */
export default function WishListPage() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const meId = useAuthStore((s) => s.userId) ?? undefined;
  const { data: users = [] } = useUsers();
  const { data: goals } = useGoals();
  const [form, setForm] = useState<FormState>(null);
  const [buying, setBuying] = useState<WishItemOut | null>(null);
  const [goalTarget, setGoalTarget] = useState<WishItemOut | null>(null);
  const listQuery = useQuery({ queryKey: QUERY_KEYS.wishItems, queryFn: fetchWishItems });

  const refresh = () => invalidateKeys(queryClient, [QUERY_KEYS.wishItems]);
  const voteMutation = useMutation({
    mutationFn: ({ id, vote }: { id: number; vote: WishVote }) => voteWishItem(id, vote),
    onSuccess: refresh,
  });
  const dropMutation = useMutation({
    mutationFn: dropWishItem,
    onSuccess: () => {
      refresh();
      toast("접어 뒀어요. 아래 '접은 것'에서 되살릴 수 있어요.", "success");
    },
  });
  const reopenMutation = useMutation({
    mutationFn: reopenWishItem,
    onSuccess: () => {
      refresh();
      toast("다시 목록에 올렸어요.", "success");
    },
  });
  const goalMutation = useMutation({
    mutationFn: makeWishItemGoal,
    onSuccess: (item) => {
      invalidateKeys(queryClient, [
        QUERY_KEYS.wishItems,
        QUERY_KEYS.financialGoals,
        QUERY_KEYS.dashboardBootstrap,
        QUERY_KEYS.dashboardAll,
      ]);
      setGoalTarget(null);
      toast("목표로 만들었어요.", "success");
      if (item.goal_id != null) navigate(goalDetailLink(item.goal_id));
    },
  });

  const renderCard = (item: WishItemOut) => (
    <li key={item.id}>
      <WishItemCard
        item={item}
        users={users}
        meId={meId}
        goal={item.goal_id != null ? goals?.find((g) => g.id === item.goal_id) : undefined}
        voting={voteMutation.isPending}
        onEdit={() => setForm({ item })}
        onVote={(vote) => voteMutation.mutate({ id: item.id, vote })}
        onBuy={() => setBuying(item)}
        onMakeGoal={() => setGoalTarget(item)}
        onDrop={() => dropMutation.mutate(item.id)}
        onReopen={() => reopenMutation.mutate(item.id)}
      />
    </li>
  );

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <Link
          to={ROUTES.goals}
          className={`inline-flex items-center gap-1 ${TOUCH_TARGET_MIN_HEIGHT} text-sm text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200`}
        >
          <ArrowLeft size={16} aria-hidden="true" />
          목표
        </Link>
        <Button size="sm" icon={<Plus size={14} />} onClick={() => setForm({})}>
          물건 올리기
        </Button>
      </div>

      <QueryBoundary query={listQuery} errorMessage="함께 사기 목록을 불러오지 못했어요.">
        {(list) => {
          if (list.open.length + list.bought.length + list.dropped.length === 0) {
            return (
              <EmptyState
                icon={ShoppingBag}
                title="아직 올린 물건이 없어요"
                description="사고 싶은 물건을 올려 두면 배우자가 좋아요·다시 생각해요로 의견을 남겨요. 큰 물건은 목표로 만들어 모아 가요."
              />
            );
          }
          const groups = groupWishItemsByPriority(list.open);
          return (
            <div className="space-y-4">
              <p className="text-sm text-gray-700 dark:text-gray-300">
                {list.open.length > 0
                  ? `열린 것 ${list.open.length}개, 모두 사면 ${formatKrw(list.open_total)}`
                  : "열린 물건이 없어요."}
              </p>
              {groups.map((group) => (
                <section key={group.priority} className="space-y-2">
                  <h2 className="text-sm font-medium text-gray-900 dark:text-gray-50">
                    {WISH_PRIORITY_LABEL[group.priority]} · {group.items.length}개
                  </h2>
                  <ul className="space-y-2">{group.items.map(renderCard)}</ul>
                </section>
              ))}
              {list.bought.length > 0 && (
                <CollapsibleGroup
                  defaultOpen={false}
                  header={
                    <span className="text-sm font-medium text-gray-900 dark:text-gray-50">산 것 · {list.bought.length}개</span>
                  }
                >
                  <ul className="space-y-2">{list.bought.map(renderCard)}</ul>
                </CollapsibleGroup>
              )}
              {list.dropped.length > 0 && (
                <CollapsibleGroup
                  defaultOpen={false}
                  header={
                    <span className="text-sm font-medium text-gray-900 dark:text-gray-50">접은 것 · {list.dropped.length}개</span>
                  }
                >
                  <ul className="space-y-2">{list.dropped.map(renderCard)}</ul>
                </CollapsibleGroup>
              )}
            </div>
          );
        }}
      </QueryBoundary>

      {form !== null && <WishItemFormModal item={form.item} onClose={() => setForm(null)} />}
      {buying && <WishBuyModal item={buying} onClose={() => setBuying(null)} />}
      {goalTarget && (
        <ConfirmModal
          message={`${formatKrw(goalTarget.price)}을 목표 금액으로 '${goalTarget.name}' 장기 목표를 만들까요? 목표 화면에서 날짜·연결 계좌를 정할 수 있어요.`}
          confirmLabel="목표로 만들기"
          loading={goalMutation.isPending}
          onConfirm={() => goalMutation.mutate(goalTarget.id)}
          onCancel={() => setGoalTarget(null)}
        />
      )}
    </div>
  );
}
