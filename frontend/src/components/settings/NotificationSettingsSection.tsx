import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Mail, UserPlus, XCircle } from "lucide-react";
import Button from "@/components/common/Button";
import CollapsibleGroup from "@/components/common/CollapsibleGroup";
import FormInput from "@/components/common/FormInput";
import StatusBadge from "@/components/common/StatusBadge";
import { SettingsSectionCard, ToggleRow } from "@/components/settings/shared";
import { setNotificationPrefs, setNotifyEmails, testMonthlyEmail, testWeeklyEmail } from "@/api/settings";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { invalidateKeys } from "@/utils/queryClient";
import { MAX_NOTIFY_RECIPIENTS } from "@/constants/settings";
import { cautionTextClass, connectionStatusBadgeClass, connectionStatusLabel, dangerActionClass } from "@/utils/colors";
import { toast } from "@/utils/toast";
import type { NotificationPrefsOut, SettingsOut } from "@/types";

/** 알림 토글 묶음 — 모든 NOTIF_PREF_FIELDS 키가 정확히 한 묶음에 있어야 한다(테스트가 가드 — 빠지면 그 토글이 화면에서 사라진다). */
export const NOTIF_PREF_GROUPS: { label: string; keys: (keyof NotificationPrefsOut)[] }[] = [
  { label: "요약 메일", keys: ["email_weekly", "email_monthly"] },
  {
    label: "돈·일정 알림",
    keys: [
      "threshold_alert",
      "savings_pace_reminder",
      "settlement_reminder",
      "recurring_reminder",
      "gift_event_upcoming",
      "low_balance",
      "insurance_renewal",
      "savings_maturity",
      "loan_maturity",
      "deduction_deadline",
      "event_reminder",
    ],
  },
  {
    label: "부부 소식",
    keys: [
      "goal_milestone",
      "challenge_success",
      "partner_saving",
      "partner_daily_spending",
      "big_expense",
      "todo",
      "transaction_question",
      "wish_item",
    ],
  },
];

export const NOTIF_PREF_FIELDS: { key: keyof NotificationPrefsOut; label: string; hint: string }[] = [
  { key: "email_weekly", label: "주간 요약", hint: "매주 가계부 요약 이메일" },
  { key: "email_monthly", label: "월간 요약", hint: "매달 가계부 요약 + 코칭 인사이트 이메일" },
  { key: "threshold_alert", label: "예산 초과 경고", hint: "카테고리 예산이 주의/위험 기준을 넘으면 알림" },
  { key: "goal_milestone", label: "목표 마일스톤 달성", hint: "재무목표가 25/50/75/100%에 도달하면 축하 알림" },
  { key: "challenge_success", label: "챌린지 성공", hint: "부부 챌린지를 달성하면 축하 알림" },
  { key: "event_reminder", label: "일정 알림", hint: "일정이 등록·변경되거나 리마인더 시각이 되면 알림함과 이메일로 알려줘요" },
  {
    key: "savings_pace_reminder",
    label: "월말 저축 리마인더",
    hint: "월말 3일 전, 이번 달 저축·투자 계획을 다 못 채웠으면 남은 금액을 알려줘요",
  },
  {
    key: "settlement_reminder",
    label: "지난달 정산 알림",
    hint: "매달 3일까지 지난달 부부 정산이 남아 있으면 누가 얼마를 보내면 되는지 알려줘요",
  },
  {
    key: "recurring_reminder",
    label: "반복 내역 미리 알림",
    hint: "반복 내역이 적히기 며칠 전(반복 내역마다 정한 날, 0이면 끔)에 알림함으로 알려줘요 — 주말·공휴일이면 옮긴 날 기준",
  },
  {
    key: "gift_event_upcoming",
    label: "경조사 전날 알림",
    hint: "경조사 일정 전날 저녁, 그분께 지난번 받은 돈(없으면 낸 돈)을 알림함으로 알려줘요 — 장부에 이미 낸 돈을 적었으면 알리지 않아요",
  },
  {
    key: "insurance_renewal",
    label: "보험 갱신 알림",
    hint: "갱신형·자동차보험 갱신일 30일 전에 알림함과 이메일로 알려줘요(절감 점검 › 보험에 갱신일을 넣은 계약만)",
  },
  {
    key: "savings_maturity",
    label: "예적금 만기 알림",
    hint: "만기일을 넣은 예금·적금을 만기 30일 전과 만기일에 알림함과 이메일로 알려줘요",
  },
  {
    key: "loan_maturity",
    label: "대출 만기 알림",
    hint: "만기에 한꺼번에 갚거나 연장할 대출을 3개월 전과 1개월 전에 알림함과 이메일로 알려줘요(대출연월·대출기간을 넣은 대출만)",
  },
  {
    key: "low_balance",
    label: "통장 잔액 부족 알림",
    hint: "일주일 안에 나갈 반복 내역·미리 적은 지출보다 앱 잔액이 적은 통장을 알림함과 이메일로 알려줘요(신용카드 결제 제외)",
  },
  {
    key: "deduction_deadline",
    label: "연말 공제 마감 알림",
    hint: "12월에 연금저축·IRP·청약저축 공제 한도가 남아 있으면 얼마를 더 넣을 수 있는지 두 번(1일·26일부터) 알려줘요",
  },
  {
    key: "partner_saving",
    label: "배우자 저축 소식",
    hint: "한 사람이 저축·투자 내역을 기록하면 알림함에 알려줘요 — 바로 응원 반응을 남길 수 있어요",
  },
  {
    key: "partner_daily_spending",
    label: "배우자 지출 하루 요약",
    hint: "매일 저녁 8시, 배우자가 그날 기록한 지출 건수·합계를 알림함에 알려줘요(반복 지출·저축 제외)",
  },
  {
    key: "big_expense",
    label: "평소보다 큰 지출",
    hint: "배우자가 직접 적은 지출이 그 카테고리에서 평소 한 번에 쓰던 돈보다 훨씬 크면 알림함에 알려줘요 — 기준은 설정 › 고급 › 코칭 민감도",
  },
  {
    key: "todo",
    label: "부부 할일",
    hint: "배우자가 할일을 맡기면 알림함과 이메일로, 완료하거나 삭제하면 알림함으로 알려줘요",
  },
  {
    key: "transaction_question",
    label: "가계부 내역 물어보기",
    hint: "배우자가 내역을 물어보거나 내 질문에 답하면 알림함과 이메일로 알려줘요",
  },
  {
    key: "wish_item",
    label: "함께 사기 목록",
    hint: "배우자가 사고 싶은 물건을 올리거나 내가 올린 물건에 의견을 남기면 알림함에 알려줘요",
  },
];

interface Props {
  prefs: NotificationPrefsOut;
  notifyEmails: string[];
  /** 메일을 보내는 Gmail 계정 연결 여부 — 예전엔 상태 배지 하나뿐인 별도 카드였다. */
  gmailConnected: boolean;
}

export default function NotificationSettingsSection({ prefs, notifyEmails, gmailConnected }: Props) {
  const gmailStatus = gmailConnected ? "connected" : "disconnected";
  const queryClient = useQueryClient();
  const [newNotifyEmail, setNewNotifyEmail] = useState("");
  /** 저장 응답(최신 설정 전체)을 캐시에 바로 넣는다 — 재조회가 끝나기 전에 다음 변경을 하면 옛 prefs에
   * 덮어써 앞 변경이 되돌아가던 문제를 막는다. */
  const applySavedSettings = (saved: SettingsOut) => {
    queryClient.setQueryData(QUERY_KEYS.settings, saved);
    invalidateKeys(queryClient, [QUERY_KEYS.settings, QUERY_KEYS.dashboardBootstrap]);
  };

  const weeklyEmailMutation = useMutation({
    mutationFn: testWeeklyEmail,
    onSuccess: (res) => toast(res.message, res.sent ? "success" : "info"),
  });

  const monthlyEmailMutation = useMutation({
    mutationFn: testMonthlyEmail,
    onSuccess: (res) => toast(res.message, res.sent ? "success" : "info"),
  });

  const notifyEmailsMutation = useMutation({
    mutationFn: setNotifyEmails,
    onSuccess: (saved) => {
      applySavedSettings(saved);
      setNewNotifyEmail("");
    },
  });

  const notificationPrefsMutation = useMutation({
    mutationFn: setNotificationPrefs,
    onSuccess: (saved) => {
      applySavedSettings(saved);
      toast("알림 설정을 저장했습니다.", "success");
    },
  });

  // 저장 중엔 보낸 값을 먼저 보여 주고 모든 토글을 잠근다 — 동시에 두 요청이 나가면 늦게 끝난 쪽이 앞 변경을 덮는다.
  const savingPrefs = notificationPrefsMutation.isPending ? notificationPrefsMutation.variables : undefined;
  const shownPrefs = savingPrefs ?? prefs;

  const isRemovingEmail =
    notifyEmailsMutation.isPending &&
    !!notifyEmailsMutation.variables &&
    notifyEmailsMutation.variables.length < notifyEmails.length;
  const pendingRemovedEmail = isRemovingEmail
    ? notifyEmails.find((e) => !notifyEmailsMutation.variables!.includes(e))
    : undefined;
  const isAddingEmail = notifyEmailsMutation.isPending && !isRemovingEmail;

  return (
    <SettingsSectionCard
      title="알림"
      badge={
        <StatusBadge
          label={`메일 ${connectionStatusLabel(gmailStatus)}`}
          toneClassName={connectionStatusBadgeClass(gmailStatus)}
          icon={gmailConnected ? <CheckCircle2 size={12} aria-hidden="true" /> : <XCircle size={12} aria-hidden="true" />}
        />
      }
    >
      {!gmailConnected && (
        // 예전 문구는 사용자에게 scripts/google_auth_setup.py 실행을 안내했다 — 관리자 작업이라 결과만 알린다.
        <p className={`text-xs ${cautionTextClass()}`}>
          알림 메일 발송이 멈춰 있어요. 알림은 앱 알림함에서 계속 볼 수 있고, 메일은 관리자가 다시 연결하면 재개돼요.
        </p>
      )}
      <div className="space-y-2">
        <p className="text-xs text-gray-500 dark:text-gray-400">
          켜 둔 알림은 이메일과 앱 알림함으로 와요(배우자 저축 소식은 알림함만).
        </p>
        {/* 토글 17개를 늘 펼쳐 두면 설정에서 가장 큰 덩어리라, 묶음으로 접고 제목 줄에 켜진 수를 보인다. */}
        {NOTIF_PREF_GROUPS.map(({ label: groupLabel, keys }) => (
          <CollapsibleGroup
            key={groupLabel}
            header={<span className="text-sm font-medium text-gray-700 dark:text-gray-300">{groupLabel}</span>}
            amount={
              <span className="text-xs font-normal text-gray-500 dark:text-gray-400">
                {keys.filter((key) => shownPrefs[key]).length}/{keys.length}개 켜짐
              </span>
            }
            defaultOpen={false}
          >
            <ul className="space-y-1">
              {NOTIF_PREF_FIELDS.filter((field) => keys.includes(field.key)).map(({ key, label, hint }) => (
                <li key={key}>
                  <ToggleRow
                    label={label}
                    hint={hint}
                    checked={shownPrefs[key]}
                    disabled={savingPrefs !== undefined}
                    onChange={(next) => notificationPrefsMutation.mutate({ ...prefs, [key]: next })}
                  />
                </li>
              ))}
            </ul>
          </CollapsibleGroup>
        ))}
      </div>

      <div className="border-t border-gray-100 dark:border-gray-800 pt-3 space-y-2">
        <p className="text-xs text-gray-500 dark:text-gray-400">
          받는 사람 — 기본값은 가입한 이메일이며, 직접 추가·삭제할 수 있어요. 변경 즉시 반영돼요.
        </p>
        <ul className="space-y-2">
          {notifyEmails.map((email) => (
            <li
              key={email}
              className="flex items-center justify-between gap-2 text-sm px-3 py-2 rounded-lg bg-gray-50 dark:bg-gray-800"
            >
              <span className="truncate text-gray-700 dark:text-gray-300">{email}</span>
              <Button
                variant="ghost"
                size="sm"
                aria-label={`${email} 알림 이메일 삭제`}
                className={dangerActionClass("hover")}
                disabled={notifyEmails.length <= 1 || email === pendingRemovedEmail}
                loading={email === pendingRemovedEmail}
                onClick={() =>
                  notifyEmailsMutation.mutate(
                    notifyEmails.filter((e) => e !== email),
                    { onSuccess: () => toast("알림 이메일을 삭제했습니다.", "success") },
                  )
                }
              >
                삭제
              </Button>
            </li>
          ))}
        </ul>
        <div className="flex gap-2 items-end">
          <div className="flex-1">
            <FormInput
              label="추가할 이메일"
              type="email"
              value={newNotifyEmail}
              onChange={(e) => setNewNotifyEmail(e.target.value)}
              placeholder="email@example.com"
            />
          </div>
          <Button
            size="sm"
            icon={<UserPlus size={14} />}
            disabled={!newNotifyEmail || notifyEmails.length >= MAX_NOTIFY_RECIPIENTS || isAddingEmail}
            loading={isAddingEmail}
            onClick={() =>
              notifyEmailsMutation.mutate([...notifyEmails, newNotifyEmail.trim().toLowerCase()], {
                onSuccess: () => toast("알림 이메일을 추가했습니다.", "success"),
              })
            }
          >
            추가
          </Button>
        </div>
      </div>

      {/* 테스트 발송은 연결 확인용이라 평소엔 접어 둔다. */}
      <div className="border-t border-gray-100 dark:border-gray-800 pt-1">
        <CollapsibleGroup
          header={<span className="text-xs font-medium text-gray-500 dark:text-gray-400">요약 메일 테스트 발송</span>}
          defaultOpen={false}
        >
        <div className="flex gap-2">
        <Button
          variant="secondary"
          size="sm"
          icon={<Mail size={14} />}
          loading={weeklyEmailMutation.isPending}
          onClick={() => weeklyEmailMutation.mutate()}
        >
          주간 요약 테스트
        </Button>
        <Button
          variant="secondary"
          size="sm"
          icon={<Mail size={14} />}
          loading={monthlyEmailMutation.isPending}
          onClick={() => monthlyEmailMutation.mutate()}
        >
          월간 요약 테스트
        </Button>
        </div>
        </CollapsibleGroup>
      </div>
    </SettingsSectionCard>
  );
}
