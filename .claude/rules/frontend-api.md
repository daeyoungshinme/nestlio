---
paths:
  - "frontend/src/api/client.ts"
  - "frontend/src/utils/serverWaking.ts"
  - "frontend/src/components/layout/ServerWakingBanner.tsx"
  - "frontend/vite.config.ts"
---

# API 클라이언트 — 잠든 백엔드 깨우기

- 헤더 아래 `ServerWakingBanner`로 안내한다.
- 판정은 `utils/serverWaking.ts`가 `api/client.ts` 인터셉터에서: 마지막 응답 뒤 14분이 지났거나 첫 요청이 3초를 넘기면, 또는 응답 없음(오프라인 제외)·게이트웨이 502/503/504 — 본문에 JSON `detail`이 있는 502/503은 앱이 낸 오류(growlio·인증 서버 장애)라 제외(`isGatewayFailure`).
- 그런 GET은 axios-retry가 시도마다 타임아웃을 새로 주고(`shouldResetTimeout`) 3회 다시 보낸다.
- 쓰기(POST/PUT/PATCH/DELETE)는 잠들었을 법하면(`mightBeAsleep`) 먼저 `/healthz`가 응답할 때까지(2초 간격, 최대 90초 — 3초를 넘기면 배너) 기다렸다 보낸다 — 잠든 서버에 보낸 쓰기가 타임아웃돼도 깨어난 뒤 처리돼 재저장 시 중복되기 때문.
- `/healthz`는 Vite 프록시·`render.yaml` rewrite가 백엔드로 넘긴다
