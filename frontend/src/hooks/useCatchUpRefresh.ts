import { useEffect, useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { TRANSACTION_RELATED_KEYS } from "@/constants/queryKeys";
import { invalidateKeys } from "@/utils/queryClient";

/** 서버가 밀린 예약 작업(반복거래 기록 등)을 끝낼 만큼 기다리는 시간. */
export const CATCH_UP_REFRESH_DELAY_MS = 8000;

/** bootstrap `catch_up_scheduled` — 서버가 응답을 보낸 뒤 밀린 반복거래 등을 기록하므로, 잠시 뒤 거래 관련 캐시(남은 돈·월
 * 흐름 포함)를 한 번 다시 받는다. 화면을 연 동안 한 번만 한다 — 작업이 아직 안 끝나 다시 받은 응답도 true일 수 있다. */
export function useCatchUpRefresh(scheduled: boolean | undefined) {
  const queryClient = useQueryClient();
  const refreshed = useRef(false);
  useEffect(() => {
    if (!scheduled || refreshed.current) return;
    const timer = setTimeout(() => {
      refreshed.current = true;
      invalidateKeys(queryClient, TRANSACTION_RELATED_KEYS);
    }, CATCH_UP_REFRESH_DELAY_MS);
    return () => clearTimeout(timer);
  }, [scheduled, queryClient]);
}
