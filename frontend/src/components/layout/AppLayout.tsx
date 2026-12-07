import { useEffect, useRef } from "react";
import { Outlet, useLocation, useNavigationType } from "react-router-dom";
import { PAGE_TITLE_ID } from "@/constants/layout";
import Sidebar from "./Sidebar";
import Header from "./Header";
import BottomNav from "./BottomNav";
import OfflineBanner from "./OfflineBanner";
import ServerWakingBanner from "./ServerWakingBanner";
import { useOnlineStatus } from "@/hooks/useOnlineStatus";

export default function AppLayout() {
  const mainRef = useRef<HTMLElement>(null);
  const { pathname } = useLocation();
  const navigationType = useNavigationType();
  const online = useOnlineStatus();
  const firstRender = useRef(true);

  // 스크롤은 창이 아니라 <main>이 해서 브라우저가 화면 이동 때 맨 위로 돌려주지 않는다 — 새 화면을 열면 맨 위에서
  // 시작하고, 스크린리더가 새 화면 제목부터 읽게 포커스를 제목으로 옮긴다. 뒤로가기(POP)는 그대로 둔다.
  // 같은 화면 안의 ?tab=·?date= 변경은 경로가 같아 건드리지 않는다.
  useEffect(() => {
    if (firstRender.current) {
      firstRender.current = false;
      return;
    }
    if (navigationType === "POP") return;
    if (mainRef.current) mainRef.current.scrollTop = 0;
    document.getElementById(PAGE_TITLE_ID)?.focus({ preventScroll: true });
  }, [pathname, navigationType]);

  return (
    <div className="flex h-dvh bg-gray-50 dark:bg-gray-950">
      <Sidebar />
      <div className="flex-1 flex flex-col overflow-hidden">
        <Header />
        {/* 오프라인이면 "서버를 깨우는 중"이 아니라 연결이 끊긴 것 — 오프라인 안내만 띄운다. */}
        {online ? <ServerWakingBanner /> : <OfflineBanner />}
        <main
          ref={mainRef}
          className="flex-1 overflow-auto px-3 py-4 pb-[calc(4.5rem+env(safe-area-inset-bottom))] lg:p-6 lg:pb-6"
        >
          <Outlet />
        </main>
      </div>
      <BottomNav />
    </div>
  );
}
