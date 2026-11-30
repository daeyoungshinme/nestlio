import { useCallback, useEffect, useState } from "react";
import type { CSSProperties } from "react";
import type { ToastEvent } from "@/utils/toast";
import { APP_EVENTS } from "@/constants/events";
import { Z_TOASTER } from "@/constants/zIndex";
import { BOTTOM_NAV_HEIGHT_PX, TOUCH_TARGET_MIN_HEIGHT } from "@/constants/uiSizes";
import { errorToastBgClass } from "@/utils/colors";

const COLORS: Record<string, string> = {
  error: errorToastBgClass(),
  success: "bg-primary",
  info: "bg-primary-600",
};

const MAX_TOASTS = 3;

// Tailwind는 소스에 문자 그대로 있는 클래스만 생성하므로 `bottom-[calc(${...}px...)]`처럼
// 보간한 임의값 클래스는 CSS가 만들어지지 않는다. QuickAddFab과 같이 CSS 변수로 넘긴다.
const TOAST_BOTTOM_STYLE = {
  "--toast-bottom-mobile": `calc(${BOTTOM_NAV_HEIGHT_PX}px + 0.75rem + env(safe-area-inset-bottom))`,
} as CSSProperties;

export const TOAST_MS = 3500;
export const ACTION_TOAST_MS = 6000;

/** 토스트 하나 — 마우스를 올리거나 버튼에 포커스가 있는 동안은 닫히지 않는다("되돌리기"·"취소"가 유일한 되돌릴
 * 기회라 키보드·스크린리더 사용자가 닿기 전에 사라지면 안 된다). 벗어나면 처음부터 다시 센다. */
function ToastItem({ toast, onDismiss }: { toast: ToastEvent; onDismiss: (id: ToastEvent["id"]) => void }) {
  const [paused, setPaused] = useState(false);
  useEffect(() => {
    if (paused) return undefined;
    const timer = setTimeout(() => onDismiss(toast.id), toast.action ? ACTION_TOAST_MS : TOAST_MS);
    return () => clearTimeout(timer);
  }, [paused, toast, onDismiss]);

  const t = toast;
  return (
    <div
      role={t.type === "error" ? "alert" : "status"}
      aria-live={t.type === "error" ? "assertive" : "polite"}
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
      className={`${COLORS[t.type]} text-white text-sm px-4 py-2.5 rounded-xl shadow-lg flex items-center gap-3 pointer-events-auto`}
    >
      <span>{t.message}</span>
      {t.action && (
        <button
          type="button"
          onClick={() => {
            t.action?.onClick();
            onDismiss(t.id);
          }}
          className={`${TOUCH_TARGET_MIN_HEIGHT} -my-2 px-2 -mr-2 font-medium underline underline-offset-2 shrink-0`}
        >
          {t.action.label}
        </button>
      )}
    </div>
  );
}

export default function Toaster() {
  const [toasts, setToasts] = useState<ToastEvent[]>([]);
  const dismiss = useCallback((id: ToastEvent["id"]) => setToasts((prev) => prev.filter((t) => t.id !== id)), []);

  useEffect(() => {
    const handler = (e: Event) => {
      const detail = (e as CustomEvent<ToastEvent>).detail;
      setToasts((prev) => [...prev, detail].slice(-MAX_TOASTS));
    };
    window.addEventListener(APP_EVENTS.toast, handler);
    return () => window.removeEventListener(APP_EVENTS.toast, handler);
  }, []);

  if (toasts.length === 0) return null;

  return (
    <div
      style={TOAST_BOTTOM_STYLE}
      // 모바일에선 오른쪽 아래 FAB(right-4 + 56px)를 비켜 그 왼쪽까지만 쓴다 — "취소" 토스트가 6초간 +버튼을 가리지 않게.
      className={`fixed bottom-(--toast-bottom-mobile) left-3 right-21 items-end lg:left-auto lg:bottom-5 lg:right-5 ${Z_TOASTER} flex flex-col gap-2 pointer-events-none`}
    >
      {toasts.map((t) => (
        <ToastItem key={t.id} toast={t} onDismiss={dismiss} />
      ))}
    </div>
  );
}
