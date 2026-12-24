import { useMutation, useQueryClient } from "@tanstack/react-query";
import { setHomeCards } from "@/api/settings";
import { SettingsSectionCard, ToggleRow } from "@/components/settings/shared";
import { HOME_CARD_FIELDS } from "@/constants/homeCards";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { invalidateKeys } from "@/utils/queryClient";
import type { HomeCardId } from "@/types";

/** 내 홈에서 볼 카드 — 사람마다 따로 저장된다(배우자 홈은 그대로). 순서는 바꾸지 않는다. */
export default function HomeCardsSection({ hidden }: { hidden: HomeCardId[] }) {
  const queryClient = useQueryClient();
  const mutation = useMutation({
    mutationFn: setHomeCards,
    onSuccess: (saved) => {
      queryClient.setQueryData(QUERY_KEYS.settings, saved);
      invalidateKeys(queryClient, [QUERY_KEYS.settings, QUERY_KEYS.dashboardBootstrap]);
    },
  });
  // 저장 중엔 보낸 값을 먼저 보여 주고 토글을 잠근다 — 두 요청이 겹치면 늦게 끝난 쪽이 앞 변경을 덮는다.
  const shown = mutation.isPending && mutation.variables ? mutation.variables : hidden;

  const toggle = (id: HomeCardId, visible: boolean) =>
    mutation.mutate(visible ? shown.filter((card) => card !== id) : [...shown, id]);

  return (
    <SettingsSectionCard title="내 홈 화면">
      <p className="text-xs text-gray-500 dark:text-gray-400">
        끈 카드는 내 홈에서만 숨겨져요. 대표 목표와 이번 달 흐름은 늘 보여요.
      </p>
      <ul className="space-y-1">
        {HOME_CARD_FIELDS.map(({ id, label, hint }) => (
          <li key={id}>
            <ToggleRow
              label={label}
              hint={hint}
              checked={!shown.includes(id)}
              disabled={mutation.isPending}
              onChange={(visible) => toggle(id, visible)}
            />
          </li>
        ))}
      </ul>
    </SettingsSectionCard>
  );
}
