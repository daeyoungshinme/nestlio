import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, UserMinus, UserPlus } from "lucide-react";
import Button from "@/components/common/Button";
import ConfirmModal from "@/components/common/ConfirmModal";
import FormInput from "@/components/common/FormInput";
import QueryBoundary from "@/components/common/QueryBoundary";
import SkeletonCard from "@/components/common/SkeletonCard";
import { SettingsSectionCard } from "@/components/settings/shared";
import { cancelInvite, createInvite, fetchInvites } from "@/api/invites";
import { removeUser } from "@/api/users";
import { useSpouse, useUsers } from "@/hooks/useReferenceData";
import { QUERY_KEYS, USER_RELATED_KEYS } from "@/constants/queryKeys";
import { invalidateKeys } from "@/utils/queryClient";
import { dangerActionClass, inviteStatusLabel, inviteStatusTextClass } from "@/utils/colors";
import type { InviteStatus } from "@/utils/colors";
import { toast } from "@/utils/toast";
import type { InviteOut } from "@/types";

/** `now`는 화면을 연 시각(ms) — 렌더마다 `new Date()`를 부르면 같은 목록이 렌더마다 달라질 수 있다. */
function inviteStatus(invite: InviteOut, now: number): InviteStatus {
  if (invite.accepted_at) return "accepted";
  if (Date.parse(invite.expires_at) < now) return "expired";
  return "pending";
}

export default function HouseholdSection() {
  const queryClient = useQueryClient();
  const usersQuery = useUsers();
  const invitesQuery = useQuery({ queryKey: QUERY_KEYS.invites, queryFn: fetchInvites });
  const spouse = useSpouse();
  const [openedAt] = useState(() => Date.now());

  const [inviteEmail, setInviteEmail] = useState("");
  const [removeSpouseOpen, setRemoveSpouseOpen] = useState(false);
  const [removeSpouseConfirmText, setRemoveSpouseConfirmText] = useState("");

  const createInviteMutation = useMutation({
    mutationFn: createInvite,
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: QUERY_KEYS.invites });
      setInviteEmail("");
      if (res.email_sent) {
        toast("배우자에게 초대 메일을 보냈습니다.", "success");
      } else {
        toast("초대를 생성했지만 메일 발송에 실패했습니다. 아래 목록에서 링크를 복사해 직접 전달해주세요.", "info");
      }
    },
  });

  const cancelInviteMutation = useMutation({
    mutationFn: cancelInvite,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: QUERY_KEYS.invites });
      toast("초대를 취소했습니다.", "success");
    },
  });

  const removeSpouseMutation = useMutation({
    mutationFn: () => removeUser(spouse!.id),
    onSuccess: () => {
      invalidateKeys(queryClient, USER_RELATED_KEYS);
      setRemoveSpouseOpen(false);
      setRemoveSpouseConfirmText("");
      toast("배우자를 제거했습니다.", "success");
    },
  });

  const copyAcceptUrl = async (url: string) => {
    try {
      await navigator.clipboard.writeText(url);
      toast("초대 링크를 복사했습니다.", "success");
    } catch {
      toast("링크 복사에 실패했습니다.", "error");
    }
  };

  return (
    <SettingsSectionCard title="가구·초대">
      <div className="space-y-3">
        {/* 사용자 목록을 받기 전·실패 시 "정원 미달"로 보고 두 명 가구에 초대 폼을 띄우면 안 된다. */}
        <QueryBoundary
          query={usersQuery}
          compact
          errorMessage="가구 구성원을 불러오지 못했습니다."
          loadingFallback={<SkeletonCard rows={1} bare />}
        >
          {(users) =>
            users.length >= 2 ? (
              <div className="flex items-center justify-between gap-2">
                <p className="text-xs text-gray-500 dark:text-gray-400">이미 배우자가 등록되어 있어요.</p>
                {spouse && (
                  <Button
                    variant="danger"
                    size="sm"
                    icon={<UserMinus size={14} />}
                    onClick={() => setRemoveSpouseOpen(true)}
                  >
                    배우자 제거
                  </Button>
                )}
              </div>
            ) : (
              <>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  이메일로 초대를 보내면, 배우자가 링크를 눌러 직접 계정을 만들 수 있어요.
                </p>
                {/* form이라야 Enter로 보내고, 브라우저가 이메일 형식을 먼저 확인한다(서버도 422로 막는다). */}
                <form
                  className="flex gap-2 items-end"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (inviteEmail.trim()) createInviteMutation.mutate(inviteEmail.trim());
                  }}
                >
                  <div className="flex-1">
                    <FormInput
                      label="배우자 이메일"
                      type="email"
                      required
                      maxLength={255}
                      value={inviteEmail}
                      onChange={(e) => setInviteEmail(e.target.value)}
                      placeholder="spouse@example.com"
                    />
                  </div>
                  <Button
                    type="submit"
                    size="sm"
                    icon={<UserPlus size={14} />}
                    disabled={!inviteEmail.trim()}
                    loading={createInviteMutation.isPending}
                  >
                    초대
                  </Button>
                </form>
              </>
            )
          }
        </QueryBoundary>

        {!!invitesQuery.data?.length && (
          <ul className="space-y-2">
            {invitesQuery.data.map((invite) => {
              const status = inviteStatus(invite, openedAt);
              return (
                <li
                  key={invite.id}
                  className="flex items-center justify-between gap-2 text-sm px-3 py-2 rounded-lg bg-gray-50 dark:bg-gray-800"
                >
                  <div className="min-w-0">
                    <p className="text-gray-700 dark:text-gray-300 truncate">{invite.email}</p>
                    <p className={`text-xs ${inviteStatusTextClass(status)}`}>{inviteStatusLabel(status)}</p>
                  </div>
                  {status === "pending" && (
                    <div className="flex items-center gap-1 shrink-0">
                      {/* 아이콘만 있던 복사/취소에 글자를 붙인다 — X만으로는 "취소"인지 "닫기"인지 모호했다. */}
                      <Button
                        variant="ghost"
                        size="sm"
                        icon={<Copy size={14} />}
                        onClick={() => void copyAcceptUrl(invite.accept_url)}
                      >
                        링크 복사
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        className={dangerActionClass("hover")}
                        disabled={cancelInviteMutation.isPending && cancelInviteMutation.variables === invite.id}
                        loading={cancelInviteMutation.isPending && cancelInviteMutation.variables === invite.id}
                        onClick={() => cancelInviteMutation.mutate(invite.id)}
                      >
                        초대 취소
                      </Button>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {removeSpouseOpen && spouse && (
        <ConfirmModal
          message={`"${spouse.display_name}"님을 가구에서 제외할까요? 거래내역 등 기존 기록은 그대로 남지만, 이후 다른 계정으로 그 자리를 채울 수 있어요.`}
          confirmLabel="제거"
          confirmDisabled={removeSpouseConfirmText !== spouse.display_name}
          loading={removeSpouseMutation.isPending}
          onConfirm={() => removeSpouseMutation.mutate()}
          onCancel={() => {
            setRemoveSpouseOpen(false);
            setRemoveSpouseConfirmText("");
          }}
        >
          <div className="mt-3">
            <FormInput
              // 이름 뒤에 바로 조사를 붙이면 받침 여부에 따라 "을/를"이 틀린다 — "이름(…)"으로 받는다
              label={`확인을 위해 배우자 이름(${spouse.display_name})을 입력하세요`}
              value={removeSpouseConfirmText}
              onChange={(e) => setRemoveSpouseConfirmText(e.target.value)}
              autoComplete="off"
            />
          </div>
        </ConfirmModal>
      )}
    </SettingsSectionCard>
  );
}
