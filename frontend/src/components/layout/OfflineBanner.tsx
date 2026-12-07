import { WifiOff } from "lucide-react";
import { cautionCalloutClass, cautionCalloutTextClass } from "@/utils/colors";

/** 네트워크가 끊겼을 때 헤더 아래 안내 — 영속 캐시로 그린 화면은 그대로 보이지만 저장·새로고침은 안 된다. */
export default function OfflineBanner() {
  return (
    <div
      role="status"
      className={`flex items-center justify-center gap-2 px-3 py-1.5 text-xs ${cautionCalloutClass()} ${cautionCalloutTextClass()}`}
    >
      <WifiOff size={14} aria-hidden="true" />
      인터넷에 연결되어 있지 않아요. 보이는 내용은 마지막으로 받은 것이고, 연결되면 다시 저장할 수 있어요.
    </div>
  );
}
