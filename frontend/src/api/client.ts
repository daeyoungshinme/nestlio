import axios from "axios";
import axiosRetry from "axios-retry";
import type { InternalAxiosRequestConfig } from "axios";
import { supabase } from "@/lib/supabase";
import { toast } from "@/utils/toast";
import { APP_EVENTS } from "@/constants/events";
import { ROUTES } from "@/constants/routes";
import { isGatewayStatus, onRequestEnd, onRequestStart } from "@/utils/serverWaking";

interface RetryableConfig extends InternalAxiosRequestConfig {
  _retry?: boolean;
  /** 깨우는 중 배너 타이머(utils/serverWaking) — 시도마다 새로 건다. */
  _wakeTimer?: ReturnType<typeof setTimeout>;
}

type QueueEntry = { resolve: (token: string) => void; reject: (err: unknown) => void };

// app/services/user_service.py의 REMOVED_USER_DETAIL과 정확히 일치해야 한다 - 배우자에게서
// 제거된 계정의 요청은 (다른 이유의 403과 구분하기 위해) 이 문자열을 가진 403으로만 온다.
// 두 값이 어긋나면 제거된 계정이 자동 로그아웃되지 않고 화면에서 계속 에러만 반복된다.
const REMOVED_USER_DETAIL = "가구에서 제외된 계정입니다. 다시 로그인해 주세요.";

let isRefreshing = false;
let failedQueue: QueueEntry[] = [];
// 세션 토큰 캐시 — 매 요청마다 getSession() 호출을 피하기 위해 모듈 레벨에서 관리
let cachedToken: string | null = null;

void supabase.auth.getSession().then(({ data: { session } }) => {
  cachedToken = session?.access_token ?? null;
});
supabase.auth.onAuthStateChange((_event, session) => {
  cachedToken = session?.access_token ?? null;
});

function processQueue(error: unknown, token: string | null = null) {
  failedQueue.forEach((p) => (error ? p.reject(error) : p.resolve(token!)));
  failedQueue = [];
}

export const api = axios.create({
  // dev: Vite 프록시(/api -> 127.0.0.1:8899), prod: 정적 프론트(render.yaml nestlio-web)가 /api를 백엔드로 rewrite —
  // 같은 오리진이라 CORS가 필요 없다(백엔드 URL로 직접 접속해도 FastAPI가 SPA를 같은 오리진에서 서빙)
  baseURL: "/api/v1",
  headers: { "Content-Type": "application/json" },
  timeout: 15_000,
});

api.interceptors.request.use((config: RetryableConfig) => {
  if (config._wakeTimer !== undefined) clearTimeout(config._wakeTimer);
  config._wakeTimer = onRequestStart();
  return config;
});

// 깨우는 중 판정 — 응답 인터셉터는 등록 순으로 돌므로 axios-retry보다 먼저 등록해 시도마다 깨우는 중 판정을 갱신한다
// (재시도 사이에도 배너가 유지·해제되게).
api.interceptors.response.use(
  (res) => {
    onRequestEnd((res.config as RetryableConfig)._wakeTimer, res.status);
    return res;
  },
  (error) => {
    onRequestEnd((error.config as RetryableConfig | undefined)?._wakeTimer, error.response?.status);
    return Promise.reject(error);
  },
);

// 응답 자체를 못 받은(네트워크 끊김/타임아웃) GET류 요청과, 정적 프론트의 rewrite 게이트웨이가 잠든 백엔드를
// 못 기다려 준 502/503/504만 재시도한다 — 앱이 직접 낸 4xx/5xx는 재시도해도 무의미하거나(인증 만료 등) 위험하므로
// 대상에서 제외하고, POST/PUT/DELETE는 "요청이 서버에 도달했지만 응답만 유실"된 경우 재시도가 중복 실행을
// 유발할 수 있어 idempotent 메서드로만 제한한다. 콜드스타트(30~60초)를 넘길 수 있게 3회·간격을 넉넉히.
axiosRetry(api, {
  retries: 3,
  retryDelay: (retryCount, error) => Math.max(axiosRetry.exponentialDelay(retryCount, error), 2_000),
  retryCondition: (error) =>
    ["get", "head", "options"].includes(error.config?.method ?? "") &&
    (error.response
      ? isGatewayStatus(error.response.status)
      : error.code === "ECONNABORTED" || axiosRetry.isNetworkError(error)),
});

api.interceptors.request.use(async (config) => {
  // 로그인 직후 첫 요청 시점엔 onAuthStateChange 콜백이 아직 cachedToken을 채우기 전일 수 있다 -
  // 그 경우 getSession()으로 즉시 폴백한다 (supabase-js가 세션을 메모리에 캐시해두므로 네트워크 요청 없이 반환됨).
  const token = cachedToken ?? (await supabase.auth.getSession()).data.session?.access_token ?? null;
  if (token) {
    config.headers["Authorization"] = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (res) => {
    if (res.headers["x-growlio-sync-warning"]) {
      toast("가계부에는 저장했지만 growlio 반영에는 실패했어요. growlio에서 나중에 다시 확인해 주세요.", "info");
    }
    return res;
  },
  async (error) => {
    const config = error.config as RetryableConfig | undefined;
    const status = error.response?.status as number | undefined;

    if (status === 401 && config && !config._retry) {
      if (isRefreshing) {
        return new Promise<string>((resolve, reject) => {
          failedQueue.push({ resolve, reject });
        }).then((token) => {
          config.headers["Authorization"] = `Bearer ${token}`;
          return api.request(config);
        });
      }

      config._retry = true;
      isRefreshing = true;

      try {
        const {
          data: { session },
        } = await supabase.auth.refreshSession();
        if (session?.access_token) {
          cachedToken = session.access_token;
          config.headers["Authorization"] = `Bearer ${session.access_token}`;
          processQueue(null, session.access_token);
          return api.request(config);
        }
        processQueue(error);
      } catch (refreshError) {
        processQueue(refreshError);
      } finally {
        isRefreshing = false;
      }

      if (window.location.pathname !== ROUTES.login) {
        toast("세션이 만료되었습니다. 다시 로그인해 주세요.", "error");
        window.dispatchEvent(new CustomEvent(APP_EVENTS.sessionExpired));
      }
    } else if (status === 403 && error.response?.data?.detail === REMOVED_USER_DETAIL) {
      // refreshSession()이 성공해버리는 401 경로와 달리, 제거된 계정은 항상 이 403을 받으므로
      // 재시도 없이 바로 같은 로그아웃 처리를 탄다.
      if (window.location.pathname !== ROUTES.login) {
        toast("배우자에 의해 가구에서 제외되었습니다. 다시 로그인해 주세요.", "error");
        window.dispatchEvent(new CustomEvent(APP_EVENTS.sessionExpired));
      }
    }
    // 5xx는 여기서 전역 토스트하지 않는다 — 쿼리는 QueryBoundary가 화면 안에서, 뮤테이션은 각자의
    // onError(없으면 utils/queryClient.ts의 createMutationCache 폴백)가 한 번씩 알린다. 여기서도 띄우면 저장 실패마다
    // 토스트가 2개, 재시도(retry: 1)·주기 refetch(알림 60초 폴링)마다 반복 토스트가 뜬다.

    return Promise.reject(error);
  },
);

type ApiConfig = Parameters<typeof api.get>[1];

export const apiGet = <T>(url: string, config?: ApiConfig) => api.get<T>(url, config).then((r) => r.data);

export const apiPost = <T>(url: string, data?: unknown, config?: ApiConfig) =>
  api.post<T>(url, data, config).then((r) => r.data);

export const apiPut = <T>(url: string, data?: unknown, config?: ApiConfig) =>
  api.put<T>(url, data, config).then((r) => r.data);

export const apiPatch = <T>(url: string, data?: unknown, config?: ApiConfig) =>
  api.patch<T>(url, data, config).then((r) => r.data);

export const apiDelete = <T = unknown>(url: string, config?: ApiConfig) =>
  api.delete<T>(url, config).then((r) => r.data);
