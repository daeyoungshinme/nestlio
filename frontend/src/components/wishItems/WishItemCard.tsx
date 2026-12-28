import { ExternalLink } from "lucide-react";
import { Link } from "react-router-dom";
import Button from "@/components/common/Button";
import { goalDetailLink } from "@/constants/routes";
import { TOUCH_TARGET_COMPACT_MOBILE_ONLY } from "@/constants/uiSizes";
import { personLabel } from "@/utils/ownerSpending";
import { neutralBadgeClass, todoPriorityBadgeClass, wishVoteBadgeClass } from "@/utils/colors";
import { formatDate, formatKrw } from "@/utils/format";
import { myVote, otherVotes, WISH_PRIORITY_LABEL, WISH_VOTE_LABEL } from "@/utils/wishItems";
import type { FinancialGoalOut, UserOut, WishItemOut, WishVote } from "@/types";

const VOTES: readonly WishVote[] = ["like", "rethink"];

interface Props {
  item: WishItemOut;
  users: readonly UserOut[];
  meId: string | undefined;
  /** 이어 둔 목표 — 목표 목록 캐시에서 찾는다(지웠으면 없음). */
  goal?: FinancialGoalOut;
  voting: boolean;
  onEdit: () => void;
  onVote: (vote: WishVote) => void;
  onBuy: () => void;
  onMakeGoal: () => void;
  onDrop: () => void;
  onReopen: () => void;
}

/** 함께 사기 목록의 물건 한 장 — 열린 것은 의견·샀어요·목표로 만들기·접기, 접은 것은 되살리기. */
export default function WishItemCard({
  item,
  users,
  meId,
  goal,
  voting,
  onEdit,
  onVote,
  onBuy,
  onMakeGoal,
  onDrop,
  onReopen,
}: Props) {
  const creator = users.find((u) => u.id === item.created_by_id);
  const isMine = item.created_by_id === meId;
  const mine = myVote(item, meId);
  const votes = otherVotes(item);
  const isOpen = item.status === "open";

  return (
    <div className="card space-y-2">
      <div className="flex items-start justify-between gap-3">
        <button type="button" onClick={onEdit} className="min-w-0 text-left">
          <span className="block truncate text-sm font-medium text-gray-900 dark:text-gray-50">{item.name}</span>
          <span className="block text-xs text-gray-500 dark:text-gray-400">
            {creator ? `올린 사람 ${personLabel(creator, meId)}` : "가구에서 나간 사람이 올림"}
            {item.status === "bought" && item.bought_at && ` · ${formatDate(item.bought_at)}에 샀어요`}
          </span>
        </button>
        <span className="shrink-0 text-sm font-semibold text-gray-900 dark:text-gray-50">{formatKrw(item.price)}</span>
      </div>

      <div className="flex flex-wrap items-center gap-1.5">
        {isOpen && item.priority !== "normal" && (
          <span className={`rounded-full px-2 py-0.5 text-xs ${todoPriorityBadgeClass(item.priority)}`}>
            {WISH_PRIORITY_LABEL[item.priority]}
          </span>
        )}
        {votes.map((v) => {
          const voter = users.find((u) => u.id === v.user_id);
          return (
            <span key={v.user_id} className={`rounded-full px-2 py-0.5 text-xs ${wishVoteBadgeClass(v.vote)}`}>
              {voter ? `${personLabel(voter, meId)}: ` : ""}
              {WISH_VOTE_LABEL[v.vote]}
            </span>
          );
        })}
        {item.transaction_id != null && (
          <span className={`rounded-full px-2 py-0.5 text-xs ${neutralBadgeClass()}`}>가계부에 적음</span>
        )}
      </div>

      {item.memo && <p className="text-xs text-gray-600 dark:text-gray-300 line-clamp-2">{item.memo}</p>}
      {item.url && (
        <a
          href={item.url}
          target="_blank"
          rel="noopener noreferrer"
          className={`inline-flex items-center gap-1 ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} text-xs text-primary-600 dark:text-primary-400 hover:underline`}
        >
          <ExternalLink size={12} aria-hidden="true" />
          링크 열기
        </a>
      )}
      {item.goal_id != null && (
        <Link
          to={goalDetailLink(item.goal_id)}
          className={`flex items-center ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} text-xs text-primary-600 dark:text-primary-400 hover:underline`}
        >
          {goal ? `목표 '${goal.name}' ${Math.floor(Number(goal.progress_pct))}% 모았어요 →` : "이어 둔 목표 보기 →"}
        </Link>
      )}

      {isOpen && !isMine && (
        <div className="flex gap-2" role="group" aria-label={`${item.name}에 의견 남기기`}>
          {VOTES.map((vote) => (
            <Button
              key={vote}
              size="sm"
              variant={mine === vote ? "primary" : "secondary"}
              aria-pressed={mine === vote}
              disabled={voting}
              onClick={() => onVote(vote)}
            >
              {WISH_VOTE_LABEL[vote]}
            </Button>
          ))}
        </div>
      )}

      {isOpen ? (
        <div className="flex flex-wrap gap-2 pt-1">
          <Button size="sm" onClick={onBuy}>
            샀어요
          </Button>
          {item.goal_id == null && (
            <Button size="sm" variant="secondary" onClick={onMakeGoal}>
              목표로 만들기
            </Button>
          )}
          <Button size="sm" variant="ghost" onClick={onDrop}>
            접기
          </Button>
        </div>
      ) : (
        item.status === "dropped" && (
          <Button size="sm" variant="secondary" onClick={onReopen}>
            되살리기
          </Button>
        )
      )}
    </div>
  );
}
