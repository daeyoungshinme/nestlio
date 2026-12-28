import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Bell, PiggyBank, Settings } from "lucide-react";
import Modal from "@/components/common/Modal";
import EmptyState from "@/components/common/EmptyState";
import ShowMoreToggle from "@/components/common/ShowMoreToggle";
import {
  markAllNotificationsRead,
  markNotificationRead,
  reactToNotification,
} from "@/api/notifications";
import { useNotifications } from "@/hooks/useNotifications";
import { useMe } from "@/hooks/useReferenceData";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { PAGE_TITLE_ID } from "@/constants/layout";
import { pageTitleFor } from "@/constants/nav";
import { accountsSectionLink, giftPersonLink, goalDetailLink, ledgerAskLink, ledgerQuestionLink, recurringManageLink, ROUTES, savingsReviewLink, yearReviewLink } from "@/constants/routes";
import { TOUCH_TARGET_COMPACT_MOBILE_ONLY, TOUCH_TARGET_MIN, TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { unreadCountBadgeClass } from "@/utils/colors";
import { currentDateIso } from "@/utils/date";
import { formatDate } from "@/utils/format";
import { splitInbox } from "@/utils/notificationInbox";
import type { NotificationOut, NotificationReactionOut, NotifType } from "@/types";
// 축하·저축 알림에만 응원 반응을 남길 수 있다 — 예산 경고 등은 축하할 대상이 아니라 반응 UI를 노출하지 않는다.
import { CHEER_EMOJIS, REACTABLE_NOTIF_TYPES } from "@/utils/cheers";

const NOTIF_TYPE_LABEL: Record<NotifType, string> = {
  email_weekly: "주간 요약",
  email_monthly: "월간 요약",
  threshold_alert: "예산 초과 경고",
  goal_milestone: "목표 마일스톤 달성",
  challenge_success: "챌린지 성공",
  event_reminder: "일정 알림",
  event_change: "일정 변경",
  goal_cheer: "목표 응원",
  savings_pace_reminder: "월말 저축 리마인더",
  partner_saving: "배우자 저축",
  allowance_alert: "용돈 사용",
  settlement_reminder: "부부 정산",
  insurance_renewal: "보험 갱신",
  recurring_reminder: "반복 내역 미리 알림",
  savings_maturity: "예적금 만기",
  loan_maturity: "대출 만기",
  low_balance: "통장 잔액 부족",
  deduction_deadline: "연말 공제 마감",
  loan_paid_off: "대출 완납",
  partner_daily_spending: "배우자 오늘 지출",
  todo: "부부 할일",
  transaction_question: "배우자가 물어본 내역",
  big_expense: "평소보다 큰 지출",
  transaction_answer: "물어본 내역의 답",
  google_reauth: "Gmail 연동 만료",
  app_error: "앱 오류",
  year_review: "연말 부부 결산",
  gift_event_upcoming: "내일 경조사",
  cap_challenge_warning: "챌린지 지출 상한",
  wish_item: "함께 사기",
  wish_item_vote: "함께 사기 의견",
  other: "알림",
};


function notificationTitle(n: NotificationOut): string {
  return NOTIF_TYPE_LABEL[n.notif_type];
}

const ISO_DATE_PREFIX = /^\d{4}-\d{2}-\d{2}/;
const YEAR_MONTH = /^\d{4}-\d{2}$/;
const YEAR = /^\d{4}$/;

/** 알림에서 바로 갈 화면 — 배우자 지출 하루 요약은 그날 가계부(키 앞 10자가 날짜, notification_inbox_service). */
function notificationLink(n: NotificationOut): { to: string; label: string } | null {
  if (n.notif_type === "partner_daily_spending" && n.year_month && ISO_DATE_PREFIX.test(n.year_month)) {
    return { to: `${ROUTES.transactions}?date=${n.year_month.slice(0, 10)}`, label: "그날 가계부 보기" };
  }
  // 지난달 정산 알림 — 키가 그 달(YYYY-MM), 가계부가 그 달로 가서 정산 창을 연다(useLedgerDeepLinks).
  if (n.notif_type === "settlement_reminder" && n.year_month && YEAR_MONTH.test(n.year_month)) {
    return { to: `${ROUTES.transactions}?settlement=${n.year_month}`, label: "정산하기" };
  }
  // 반복 내역 미리 알림 — 키가 적힐 날(YYYY-MM-DD), 그날 가계부의 예정 카드에서 미리 적거나 건너뛴다.
  if (n.notif_type === "recurring_reminder" && n.year_month && ISO_DATE_PREFIX.test(n.year_month)) {
    return { to: `${ROUTES.transactions}?date=${n.year_month.slice(0, 10)}`, label: "그날 가계부 보기" };
  }
  // 거래 확인 요청·답 — related_id가 질문 id, 가계부가 그 질문 창을 연다(useLedgerDeepLinks).
  if ((n.notif_type === "transaction_question" || n.notif_type === "transaction_answer") && n.related_id) {
    return { to: ledgerQuestionLink(n.related_id), label: n.notif_type === "transaction_question" ? "답하기" : "답 보기" };
  }
  // 평소보다 큰 지출 — related_id가 거래 id, 가계부가 그 거래의 "배우자에게 물어보기" 창을 연다.
  if (n.notif_type === "big_expense" && n.related_id) {
    return { to: ledgerAskLink(n.related_id), label: "물어보기" };
  }
  if (n.notif_type === "insurance_renewal") {
    return { to: savingsReviewLink("보험"), label: "보험 점검 보기" };
  }
  if (n.notif_type === "savings_maturity") {
    return { to: accountsSectionLink("저축·투자"), label: "저축·투자 보기" };
  }
  if (n.notif_type === "loan_maturity") {
    return { to: accountsSectionLink("대출"), label: "대출 보기" };
  }
  if (n.notif_type === "low_balance") {
    return { to: accountsSectionLink("계좌"), label: "계좌 보기" };
  }
  if (n.notif_type === "deduction_deadline") {
    return { to: savingsReviewLink("연말정산"), label: "연말정산 점검 보기" };
  }
  if (n.notif_type === "loan_paid_off") {
    return { to: recurringManageLink(), label: "반복 내역 관리" };
  }
  // 경조사 전날 — 서버가 그 일정의 지금 사람 이름을 붙여 준다(지운 일정이면 없음 → 장부만)
  if (n.notif_type === "gift_event_upcoming") {
    return n.gift_person_name
      ? { to: giftPersonLink(n.gift_person_name), label: "지난 기록 보기" }
      : { to: ROUTES.gifts, label: "장부 보기" };
  }
  // 지출 상한 챌린지 경고 — related_id가 목표 id
  if (n.notif_type === "cap_challenge_warning" && n.related_id) {
    return { to: goalDetailLink(n.related_id), label: "챌린지 보기" };
  }
  // 함께 사기 — 배우자가 올렸거나 내가 올린 물건에 의견을 남겼다
  if (n.notif_type === "wish_item" || n.notif_type === "wish_item_vote") {
    return { to: ROUTES.wishlist, label: "목록 보기" };
  }
  // 연말 결산 — 키가 그해(YYYY)
  if (n.notif_type === "year_review" && n.year_month && YEAR.test(n.year_month)) {
    return { to: yearReviewLink(Number(n.year_month)), label: "결산 보기" };
  }
  return null;
}

/** 알림의 응원 줄. 안 읽었고 아직 응원하지 않은 알림만 이모지 버튼 다섯 개를 펼치고, 읽었거나 이미 응원한 알림은
 * 남긴 응원 요약 한 줄("👏 나 · 🎉 배우자") + "응원하기"/"바꾸기"만 둔다 — 지난 알림마다 이모지 줄(36px)이 남아 창이 길었다. */
function CheerRow({
  n,
  meId,
  onReact,
}: {
  n: NotificationOut;
  meId: string | undefined;
  onReact: (emoji: string) => void;
}) {
  const myReaction = meId ? n.reactions.find((r) => r.user_id === meId) : undefined;
  const [picking, setPicking] = useState(!n.is_read && !myReaction);
  const who = (r: NotificationReactionOut) => (r.user_id === meId ? "나" : r.display_name);

  if (!picking) {
    return (
      <div className="mt-1 flex items-center flex-wrap gap-x-2 text-xs text-gray-500 dark:text-gray-400">
        {n.reactions.length > 0 && <span>{n.reactions.map((r) => `${r.emoji} ${who(r)}`).join(" · ")}</span>}
        <button
          type="button"
          onClick={() => setPicking(true)}
          aria-label={`${notificationTitle(n)} ${myReaction ? "응원 바꾸기" : "응원하기"}`}
          className={`inline-flex items-center ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} font-medium text-primary-600 dark:text-primary-400 hover:underline`}
        >
          {myReaction ? "바꾸기" : "응원하기"}
        </button>
      </div>
    );
  }

  const otherReactions = n.reactions.filter((r) => r.user_id !== meId);
  return (
    <div className="mt-2 flex items-center flex-wrap gap-1.5">
      {CHEER_EMOJIS.map((emoji) => (
        <button
          key={emoji}
          type="button"
          onClick={() => {
            onReact(emoji);
            setPicking(false);
          }}
          aria-label={`${emoji}로 응원하기`}
          aria-pressed={myReaction?.emoji === emoji}
          className={`${TOUCH_TARGET_COMPACT_MOBILE_ONLY} rounded-full text-sm transition-colors ${
            myReaction?.emoji === emoji
              ? "bg-primary-100 dark:bg-primary-900 ring-2 ring-primary-400 dark:ring-primary-600"
              : "bg-gray-100 dark:bg-gray-800 hover:bg-gray-200 dark:hover:bg-gray-700"
          }`}
        >
          {emoji}
        </button>
      ))}
      {otherReactions.length > 0 && (
        <span className="text-xs text-gray-500 dark:text-gray-400">
          {otherReactions.map((r) => `${r.emoji} ${r.display_name}`).join(" · ")}
        </span>
      )}
    </div>
  );
}

export default function Header() {
  const [showInbox, setShowInbox] = useState(false);
  const [showOlder, setShowOlder] = useState(false);
  const location = useLocation();
  const pageLabel = pageTitleFor(location.pathname);
  const queryClient = useQueryClient();

  const { data, isLoading: notificationsLoading, isError: notificationsError } = useNotifications();
  const { data: me } = useMe();

  const invalidate = () => queryClient.invalidateQueries({ queryKey: QUERY_KEYS.notifications });

  const readMutation = useMutation({
    mutationFn: markNotificationRead,
    onSuccess: () => void invalidate(),
  });

  const readAllMutation = useMutation({
    mutationFn: markAllNotificationsRead,
    onSuccess: () => void invalidate(),
  });

  const reactMutation = useMutation({
    mutationFn: reactToNotification,
    onSuccess: () => void invalidate(),
  });

  const unreadCount = data?.unread_count ?? 0;
  // 열 때마다 오늘 기준으로 — 창을 닫으면 "지난 알림"도 다시 접힌다
  const inbox = showInbox && data ? splitInbox(data.items, currentDateIso()) : null;
  const closeInbox = () => {
    setShowInbox(false);
    setShowOlder(false);
  };

  return (
    <header className="flex items-center justify-between px-3 pt-[calc(0.5rem+env(safe-area-inset-top))] pb-2 lg:px-6 lg:py-3 border-b border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900">
      {/* 페이지 제목은 모바일·데스크톱 모두 헤더 한 곳에서 보여준다(페이지 안에 h1을 따로 두지 않는다).
          로고는 데스크톱에선 사이드바에 있으므로 모바일에서만. */}
      <div className="flex items-center gap-2 min-w-0">
        <PiggyBank className="lg:hidden text-primary-600 dark:text-primary-400 shrink-0" size={20} aria-hidden="true" />
        {pageLabel && (
          // tabIndex=-1: 화면을 옮기면 AppLayout이 포커스를 여기로 옮겨 스크린리더가 새 화면 제목부터 읽는다.
          <h1
            id={PAGE_TITLE_ID}
            tabIndex={-1}
            className="font-bold text-base lg:text-lg text-gray-900 dark:text-gray-50 truncate focus:outline-none"
          >
            {pageLabel}
          </h1>
        )}
      </div>
      <div className="flex items-center gap-1">
      <button
        type="button"
        onClick={() => setShowInbox(true)}
        aria-label={unreadCount > 0 ? `알림, 읽지 않음 ${unreadCount}건` : "알림"}
        className={`relative ${TOUCH_TARGET_MIN} p-2 text-gray-500 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800 rounded-lg transition-colors`}
      >
        <Bell size={20} aria-hidden="true" />
        {unreadCount > 0 && (
          <span
            className={`absolute top-1 right-1 min-w-[18px] h-[18px] px-1 rounded-full ${unreadCountBadgeClass()} text-[11px] font-semibold flex items-center justify-center`}
            aria-hidden="true"
          >
            {unreadCount > 99 ? "99+" : unreadCount}
          </span>
        )}
      </button>
      <Link
        to={ROUTES.settings}
        aria-label="설정"
        className={`flex items-center justify-center ${TOUCH_TARGET_MIN} p-2 text-gray-500 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800 rounded-lg transition-colors`}
      >
        <Settings size={20} aria-hidden="true" />
      </Link>
      </div>

      {showInbox && (
        <Modal onClose={closeInbox} title="알림" size="sm" closeOnBackdrop>
          <div className="flex flex-col max-h-[70dvh]">
            {unreadCount > 0 && (
              <div className="flex justify-end px-4 pt-3">
                <button
                  type="button"
                  onClick={() => readAllMutation.mutate()}
                  disabled={readAllMutation.isPending}
                  className={`${TOUCH_TARGET_MIN_HEIGHT} px-2 text-xs font-medium text-primary-600 dark:text-primary-400 hover:underline`}
                >
                  모두 읽음
                </button>
              </div>
            )}
            <div className="overflow-y-auto px-2 py-2">
              {notificationsLoading && (
                <p className="px-3 py-6 text-center text-sm text-gray-400 dark:text-gray-500">불러오는 중…</p>
              )}
              {notificationsError && data === undefined && (
                <p className="px-3 py-6 text-center text-sm text-gray-500 dark:text-gray-400">
                  알림을 불러오지 못했습니다.
                </p>
              )}
              {data && data.items.length === 0 && (
                <EmptyState icon={Bell} title="알림이 없습니다" compact />
              )}
              {inbox && [...inbox.recent, ...(showOlder ? inbox.older : [])].map((n) => {
                const link = notificationLink(n);
                return (
                  <div
                    key={n.id}
                    className={`px-3 py-3 rounded-lg ${
                      n.is_read
                        ? "text-gray-500 dark:text-gray-400"
                        : "bg-primary-50 dark:bg-primary-950 text-gray-900 dark:text-gray-50"
                    }`}
                  >
                    <button
                      type="button"
                      disabled={n.is_read}
                      onClick={() => readMutation.mutate(n.id)}
                      className="w-full text-left rounded-md transition-colors enabled:hover:bg-gray-100 dark:enabled:hover:bg-gray-800 disabled:cursor-default -mx-1 px-1 py-0.5"
                    >
                      <span className="flex items-center justify-between gap-2">
                        <span className="text-sm font-medium">{notificationTitle(n)}</span>
                        <span className="text-xs text-gray-400 dark:text-gray-500 shrink-0">
                          {formatDate(n.sent_at.slice(0, 10))}
                        </span>
                      </span>
                      {n.detail && (
                        <span className="mt-1 block text-xs text-gray-500 dark:text-gray-400 whitespace-pre-line line-clamp-2">
                          {n.detail}
                        </span>
                      )}
                    </button>
                    {link && (
                      <Link
                        to={link.to}
                        onClick={() => {
                          if (!n.is_read) readMutation.mutate(n.id);
                          closeInbox();
                        }}
                        className={`mt-1 inline-flex items-center ${TOUCH_TARGET_COMPACT_MOBILE_ONLY} text-xs font-medium text-primary-600 dark:text-primary-400 hover:underline`}
                      >
                        {link.label}
                      </Link>
                    )}
                    {REACTABLE_NOTIF_TYPES.has(n.notif_type) && (
                      <CheerRow n={n} meId={me?.id} onReact={(emoji) => reactMutation.mutate({ id: n.id, emoji })} />
                    )}
                  </div>
                );
              })}
              {inbox && inbox.older.length > 0 && (
                <ShowMoreToggle
                  expanded={showOlder}
                  hiddenCount={inbox.older.length}
                  noun="지난 알림"
                  onToggle={() => setShowOlder((v) => !v)}
                />
              )}
            </div>
          </div>
        </Modal>
      )}
    </header>
  );
}
