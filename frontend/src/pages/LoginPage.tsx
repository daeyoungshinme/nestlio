import { useEffect, useId, useState } from "react";
import type { FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import AuthCard from "@/components/common/AuthCard";
import Button from "@/components/common/Button";
import { ROUTES } from "@/constants/routes";
import { useAuthStore } from "@/stores/authStore";
import { INPUT_SM, FORM_LABEL } from "@/constants/inputStyles";
import { extractErrorMessage } from "@/utils/error";
import { currentYearMonth } from "@/utils/date";
import { fetchDashboard } from "@/api/dashboard";
import { fetchAccounts } from "@/api/accounts";
import { prewarmServer } from "@/api/client";
import { QUERY_KEYS } from "@/constants/queryKeys";
import { errorMessageTextClass } from "@/utils/colors";
import { clearClientCaches } from "@/utils/session";

export default function LoginPage() {
  const fieldId = useId();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const login = useAuthStore((s) => s.login);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  useEffect(() => {
    prewarmServer();
  }, []);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login(email, password);
      // 로그인 화면에 남은 캐시는 지난 세션 것이다 — 앱을 닫아 둔 사이 세션이 끝나면(checkAuth 로그아웃) 정리 없이
      // 여기로 오므로, 다른 계정으로 로그인해도 영속 캐시(최대 24시간)가 첫 화면에 그려진다. 같은 사람이면 다시 받을 뿐이다.
      clearClientCaches(queryClient);
      // 로그인 직후 대시보드 데이터를 백그라운드에서 미리 가져온다.
      const yearMonth = currentYearMonth();
      void queryClient.prefetchQuery({
        queryKey: QUERY_KEYS.dashboard(yearMonth),
        queryFn: () => fetchDashboard(yearMonth),
      });
      void queryClient.prefetchQuery({ queryKey: QUERY_KEYS.accounts, queryFn: fetchAccounts });
      navigate(ROUTES.dashboard);
    } catch (err) {
      if (import.meta.env.DEV) console.error("login failed", err);
      setError(extractErrorMessage(err, "로그인에 실패했습니다"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthCard>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor={`${fieldId}-email`} className={FORM_LABEL}>
              이메일
            </label>
            <input
              id={`${fieldId}-email`}
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              className={`w-full ${INPUT_SM}`}
              placeholder="you@example.com"
            />
          </div>
          <div>
            <label
              htmlFor={`${fieldId}-password`}
              className={FORM_LABEL}
            >
              비밀번호
            </label>
            <input
              id={`${fieldId}-password`}
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              className={`w-full ${INPUT_SM}`}
              placeholder="••••••••"
            />
          </div>
          {error && <p className={`text-sm ${errorMessageTextClass()}`}>{error}</p>}
          <Button type="submit" loading={loading} className="w-full justify-center">
            로그인
          </Button>
        </form>
    </AuthCard>
  );
}
