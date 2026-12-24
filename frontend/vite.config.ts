import path from "path";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// 테스트를 앱 사용자와 같은 시간대(KST)로 고정한다 — 개발 PC와 CI(UTC)에서 날짜 경계 결과가 달라지지 않게.
// 워커는 이 프로세스의 환경을 물려받는다(Node는 TZ를 첫 Date 사용 때 읽는다).
process.env.TZ = "Asia/Seoul";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(import.meta.dirname, "./src"),
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks: (id: string) => {
          if (id.includes("node_modules")) {
            if (/[\\/](react|react-dom|react-router-dom)[\\/]/.test(id)) return "react-vendor";
            if (
              /[\\/]@tanstack[\\/](react-query|react-query-persist-client|query-sync-storage-persister)[\\/]/.test(
                id,
              )
            )
              return "query-vendor";
            if (id.includes("@supabase/supabase-js")) return "supabase-vendor";
            if (id.includes("lucide-react")) return "icons-vendor";
            if (/[\\/]axios(-retry)?[\\/]/.test(id)) return "http-vendor";
            // recharts는 일부러 여기서 하나의 청크로 묶지 않는다 — 전부 "chart-vendor" 하나로
            // 묶었더니(2026-09) Rolldown이 그 청크에서 대시보드 청크로 쓰이지 않는 cross-chunk
            // import를 하나 만들어내서, recharts를 전혀 쓰지 않는 대시보드(로그인 후 기본
            // 랜딩 라우트)가 매번 121KB gzip 청크를 불필요하게 받아오는 회귀가 있었다. 대신
            // 자동 분할에 맡기면 NetWorthTrendChart/AssetCompositionDonut/YearlyReportSection이
            // 실제로 공유하는 조각만 별도 청크로 나뉘고, 대시보드는 recharts를 전혀 받지 않는다
            // (scripts/check-bundle-size.mjs의 checkDashboardHasNoRecharts가 이 회귀를 가드).
          }
          return undefined;
        },
      },
    },
  },
  server: {
    port: Number(process.env.VITE_DEV_PORT) || 5273,
    proxy: {
      "/api": {
        target: `http://127.0.0.1:${process.env.VITE_BACKEND_PORT || 8899}`,
        changeOrigin: true,
      },
      // 부부 사진(couple_photo_service가 상대경로 /media/couple-photo로 준다) — 정적 프론트 render.yaml rewrite와 같은 경로.
      // 빠지면 개발 서버의 SPA 폴백이 index.html을 돌려줘 사진이 깨진다.
      "/media": {
        target: `http://127.0.0.1:${process.env.VITE_BACKEND_PORT || 8899}`,
        changeOrigin: true,
      },
      // 쓰기 전 서버 깨움 확인(api/client.ts waitForServer) — 정적 프론트 render.yaml rewrite와 같은 경로
      "/healthz": {
        target: `http://127.0.0.1:${process.env.VITE_BACKEND_PORT || 8899}`,
        changeOrigin: true,
      },
    },
  },
  test: {
    environment: "jsdom",
    // 파일마다 워커를 띄우고 jsdom을 새로 만들면 실행 시간의 60%가 환경 생성이었다(33초). vmThreads는 워커를 재사용하고
    // 파일마다 VM 컨텍스트로 격리한다(7초, 2026-12-24). `isolate: false`는 vi.mock이 파일 사이로 새므로 쓰지 않는다.
    pool: "vmThreads",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    // lazy 청크를 기다리는 테스트(src/test/timeouts.ts LAZY_CHUNK_WAIT 10초)가 기본 5초에 먼저 잘리지 않게
    testTimeout: 20_000,
    env: {
      VITE_SUPABASE_URL: "https://placeholder.supabase.co",
      VITE_SUPABASE_ANON_KEY: "placeholder-anon-key-for-tests",
    },
    exclude: ["**/node_modules/**"],
    // `npm run test:coverage` — 게이트 없이 리포트만(CI가 아티팩트로 올린다). 생성 타입·테스트 헬퍼는 뺀다.
    coverage: {
      provider: "v8",
      reporter: ["text-summary", "html"],
      include: ["src/**/*.{ts,tsx}"],
      exclude: ["src/test/**", "src/**/__tests__/**", "src/types/**", "src/main.tsx", "src/vite-env.d.ts"],
    },
  },
});
