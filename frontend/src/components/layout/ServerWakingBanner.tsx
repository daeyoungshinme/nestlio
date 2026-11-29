import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { APP_EVENTS } from "@/constants/events";
import { cautionCalloutClass, cautionCalloutTextClass } from "@/utils/colors";
import { isServerWaking } from "@/utils/serverWaking";
import type { ServerWakingDetail } from "@/utils/serverWaking";

/** 잠든 백엔드를 깨우는 동안 화면 맨 위에 뜨는 안내(utils/serverWaking). 영속 캐시로 그린 화면은 그대로 둔다. */
export default function ServerWakingBanner() {
  const [waking, setWaking] = useState(isServerWaking);
  useEffect(() => {
    const onChange = (e: Event) => setWaking((e as CustomEvent<ServerWakingDetail>).detail.waking);
    window.addEventListener(APP_EVENTS.serverWaking, onChange);
    return () => window.removeEventListener(APP_EVENTS.serverWaking, onChange);
  }, []);
  if (!waking) return null;
  return (
    <div
      role="status"
      className={`flex items-center justify-center gap-2 px-3 py-1.5 text-xs ${cautionCalloutClass()} ${cautionCalloutTextClass()}`}
    >
      <Loader2 size={14} className="animate-spin" aria-hidden="true" />
      서버를 깨우는 중이에요(최대 1분). 잠시만 기다려 주세요.
    </div>
  );
}
