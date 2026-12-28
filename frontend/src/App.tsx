import { lazy, Suspense, useEffect } from "react";
import type { LazyExoticComponent } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import AppLayout from "./components/layout/AppLayout";
import ErrorBoundary from "./components/ErrorBoundary";
import PageLoader from "./components/common/PageLoader";
import Toaster from "./components/Toaster";
import { useAuthStore } from "./stores/authStore";
import { applyTheme, useThemeStore } from "./stores/themeStore";
import { clearClientCaches } from "./utils/session";
import { APP_EVENTS } from "./constants/events";
import { ROUTES, planAnalysisLink } from "./constants/routes";
import LegacyScheduleRedirect from "./pages/LegacyScheduleRedirect";

const LoginPage = lazy(() => import("./pages/LoginPage"));
const InviteAcceptPage = lazy(() => import("./pages/InviteAcceptPage"));
const AuthCallbackPage = lazy(() => import("./pages/AuthCallbackPage"));
const DashboardPage = lazy(() => import("./pages/DashboardPage"));
const TransactionsPage = lazy(() => import("./pages/TransactionsPage"));
const TransactionImportPage = lazy(() => import("./pages/TransactionImportPage"));
const AccountsPage = lazy(() => import("./pages/AccountsPage"));
const CategoriesPage = lazy(() => import("./pages/CategoriesPage"));
const PlanPage = lazy(() => import("./pages/PlanPage"));
const GoalsPage = lazy(() => import("./pages/GoalsPage"));
const YearReviewPage = lazy(() => import("./pages/YearReviewPage"));
const MonthClosePage = lazy(() => import("./pages/MonthClosePage"));
const GiftLedgerPage = lazy(() => import("./pages/GiftLedgerPage"));
const WishListPage = lazy(() => import("./pages/WishListPage"));
const GoalDetailPage = lazy(() => import("./pages/GoalDetailPage"));
const LegacyFinancialPlanRedirect = lazy(() => import("./pages/LegacyFinancialPlanRedirect"));
const SettingsPage = lazy(() => import("./pages/SettingsPage"));
const SavingsReviewPage = lazy(() => import("./pages/SavingsReviewPage"));
const TodosPage = lazy(() => import("./pages/TodosPage"));
const ExpenseProjectsPage = lazy(() => import("./pages/ExpenseProjectsPage"));
const ExpenseProjectDetailPage = lazy(() => import("./pages/ExpenseProjectDetailPage"));

function PrivateRoute({ children }: { children: React.ReactNode }) {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const isAuthChecking = useAuthStore((s) => s.isAuthChecking);
  if (isAuthChecking) return <PageLoader />;
  return isAuthenticated ? <>{children}</> : <Navigate to={ROUTES.login} replace />;
}

function LazyRoute({ Component }: { Component: LazyExoticComponent<() => React.JSX.Element> }) {
  // 모든 라우트가 같은 자리의 같은 컴포넌트라 React가 경계 인스턴스를 재사용한다 — 경로를 key로 줘서 한 페이지의
  // 오류 화면이 다른 탭으로 옮겨 가도 남아 있지 않게(새로고침해야만 풀리던 문제).
  const { pathname } = useLocation();
  return (
    <ErrorBoundary key={pathname}>
      <Suspense fallback={<PageLoader />}>
        <Component />
      </Suspense>
    </ErrorBoundary>
  );
}

function AppRoutes() {
  return (
    <Routes>
      <Route path={ROUTES.login} element={<LazyRoute Component={LoginPage} />} />
      <Route path={ROUTES.inviteAccept} element={<LazyRoute Component={InviteAcceptPage} />} />
      <Route path={ROUTES.authCallback} element={<LazyRoute Component={AuthCallbackPage} />} />
      <Route
        path={ROUTES.dashboard}
        element={
          <ErrorBoundary>
            <PrivateRoute>
              <AppLayout />
            </PrivateRoute>
          </ErrorBoundary>
        }
      >
        <Route index element={<LazyRoute Component={DashboardPage} />} />
        <Route path={ROUTES.transactions} element={<LazyRoute Component={TransactionsPage} />} />
        <Route path={ROUTES.transactionImport} element={<LazyRoute Component={TransactionImportPage} />} />
        <Route path="transactions/:id/edit" element={<Navigate to={ROUTES.transactions} replace />} />
        <Route path="calendar" element={<Navigate to={ROUTES.transactions} replace />} />
        <Route path="budgets" element={<Navigate to={ROUTES.transactions} replace />} />
        <Route path="recurring" element={<Navigate to={ROUTES.transactions} replace />} />
        <Route path={ROUTES.accounts} element={<LazyRoute Component={AccountsPage} />} />
        <Route path={ROUTES.categories} element={<LazyRoute Component={CategoriesPage} />} />
        {/* 구 경로 호환 리다이렉트(ROUTES에 없는 레거시 경로라 문자열 그대로) — 일정은 가계부 "일정" 보기로, 연간리포트는 계획 › 연간 › 실적 분석으로,
            "계획·목표" 통합 페이지는 /plan·/goals로 나뉘었다. */}
        <Route path="schedule" element={<LegacyScheduleRedirect />} />
        <Route path="reports/yearly" element={<Navigate to={planAnalysisLink()} replace />} />
        <Route path={ROUTES.plan} element={<LazyRoute Component={PlanPage} />} />
        <Route path={ROUTES.goals} element={<LazyRoute Component={GoalsPage} />} />
        <Route path={`${ROUTES.goals}/:id`} element={<LazyRoute Component={GoalDetailPage} />} />
        <Route path="financial-plan" element={<LazyRoute Component={LegacyFinancialPlanRedirect} />} />
        <Route path={ROUTES.settings} element={<LazyRoute Component={SettingsPage} />} />
        <Route path={ROUTES.savingsReview} element={<LazyRoute Component={SavingsReviewPage} />} />
        <Route path={ROUTES.todos} element={<LazyRoute Component={TodosPage} />} />
        <Route path={ROUTES.yearReview} element={<LazyRoute Component={YearReviewPage} />} />
        <Route path={ROUTES.monthClose} element={<LazyRoute Component={MonthClosePage} />} />
        <Route path={ROUTES.gifts} element={<LazyRoute Component={GiftLedgerPage} />} />
        <Route path={ROUTES.wishlist} element={<LazyRoute Component={WishListPage} />} />
        <Route path={ROUTES.expenseProjects} element={<LazyRoute Component={ExpenseProjectsPage} />} />
        <Route path={`${ROUTES.expenseProjects}/:id`} element={<LazyRoute Component={ExpenseProjectDetailPage} />} />
        <Route path="*" element={<Navigate to={ROUTES.dashboard} replace />} />
      </Route>
      <Route path="*" element={<Navigate to={ROUTES.login} replace />} />
    </Routes>
  );
}

export default function App() {
  const isDark = useThemeStore((s) => s.isDark);
  const checkAuth = useAuthStore((s) => s.checkAuth);
  const logout = useAuthStore((s) => s.logout);
  const queryClient = useQueryClient();

  useEffect(() => {
    applyTheme(isDark);
  }, [isDark]);

  useEffect(() => {
    void checkAuth();
  }, [checkAuth]);

  useEffect(() => {
    const handleSessionExpired = () => {
      clearClientCaches(queryClient);
      void logout();
    };
    window.addEventListener(APP_EVENTS.sessionExpired, handleSessionExpired);
    return () => window.removeEventListener(APP_EVENTS.sessionExpired, handleSessionExpired);
  }, [logout, queryClient]);

  return (
    <>
      <Toaster />
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </>
  );
}
