import { useId, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Button from "@/components/common/Button";
import FormInput from "@/components/common/FormInput";
import SegmentedControl from "@/components/common/SegmentedControl";
import { SettingsSectionCard } from "@/components/settings/shared";
import { updateMe, updateUser } from "@/api/users";
import { useMe, useSpouse } from "@/hooks/useReferenceData";
import { USER_RELATED_KEYS } from "@/constants/queryKeys";
import { invalidateKeys } from "@/utils/queryClient";
import { useThemeStore, type ThemeMode } from "@/stores/themeStore";
import { toast } from "@/utils/toast";

const THEME_OPTIONS: { value: ThemeMode; label: string }[] = [
  { value: "system", label: "시스템 설정" },
  { value: "light", label: "밝게" },
  { value: "dark", label: "어둡게" },
];

export default function AccountSection() {
  const queryClient = useQueryClient();
  const themeMode = useThemeStore((s) => s.mode);
  const setThemeMode = useThemeStore((s) => s.setMode);
  const themeLabelId = useId();
  const meQuery = useMe();
  const spouse = useSpouse();

  const [displayNameEdit, setDisplayNameEdit] = useState<string | null>(null);
  const [spouseDisplayNameEdit, setSpouseDisplayNameEdit] = useState<string | null>(null);

  // 표시 이름은 거래·일정·알림·대시보드·회고 응답에도 박혀 있다(USER_RELATED_KEYS).
  const invalidateUserRelated = () =>
    invalidateKeys(queryClient, USER_RELATED_KEYS);

  const updateDisplayNameMutation = useMutation({
    mutationFn: updateMe,
    onSuccess: () => {
      invalidateUserRelated();
      setDisplayNameEdit(null);
      toast("표시 이름을 저장했습니다.", "success");
    },
  });

  const updateSpouseDisplayNameMutation = useMutation({
    mutationFn: (display_name: string) => updateUser(spouse!.id, display_name),
    onSuccess: () => {
      invalidateUserRelated();
      setSpouseDisplayNameEdit(null);
      toast("배우자 표시 이름을 저장했습니다.", "success");
    },
  });

  return (
    <SettingsSectionCard title="계정">
      <div className="flex gap-2 items-end">
        <div className="flex-1">
          <FormInput
            label="내 표시 이름"
            value={displayNameEdit ?? meQuery.data?.display_name ?? ""}
            onChange={(e) => setDisplayNameEdit(e.target.value)}
            hint="목표·홈에서 두 분을 구분하는 이름이에요(예: 남편, 아내)."
            maxLength={100}
          />
        </div>
        <Button
          size="sm"
          disabled={
            displayNameEdit === null ||
            displayNameEdit.trim() === "" ||
            displayNameEdit === meQuery.data?.display_name
          }
          loading={updateDisplayNameMutation.isPending}
          onClick={() => displayNameEdit && updateDisplayNameMutation.mutate(displayNameEdit.trim())}
        >
          저장
        </Button>
      </div>
      {spouse && (
        <div className="flex gap-2 items-end">
          <div className="flex-1">
            <FormInput
              label="배우자 표시 이름"
              value={spouseDisplayNameEdit ?? spouse.display_name}
              onChange={(e) => setSpouseDisplayNameEdit(e.target.value)}
              hint="배우자에게도 그대로 보여요."
              maxLength={100}
            />
          </div>
          <Button
            size="sm"
            disabled={
              spouseDisplayNameEdit === null ||
              spouseDisplayNameEdit.trim() === "" ||
              spouseDisplayNameEdit === spouse.display_name
            }
            loading={updateSpouseDisplayNameMutation.isPending}
            onClick={() =>
              spouseDisplayNameEdit && updateSpouseDisplayNameMutation.mutate(spouseDisplayNameEdit.trim())
            }
          >
            저장
          </Button>
        </div>
      )}
      {/* 현재 모드를 보여주는 세그먼트 — "시스템 설정"이면 기기의 다크모드 전환을 바로 따른다. */}
      <div className="border-t border-gray-100 dark:border-gray-800 pt-3 space-y-2">
        <p id={themeLabelId} className="text-sm font-medium text-gray-700 dark:text-gray-300">
          화면 모드
        </p>
        <SegmentedControl
          size="sm"
          ariaLabelledBy={themeLabelId}
          options={THEME_OPTIONS}
          value={themeMode}
          onChange={setThemeMode}
        />
      </div>
    </SettingsSectionCard>
  );
}
