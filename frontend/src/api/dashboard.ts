import { apiGet } from "@/api/client";
import type { AllowanceStatusOut, CardDeductionOut, DashboardOut, HousingDeductionOut, MedicalCreditOut, MonthlyRetrospectiveOut, MonthOutlookOut, MonthPaceOut, PensionCreditOut, UpcomingExpensesOut } from "@/types";

export const fetchDashboard = (yearMonth: string) =>
  apiGet<DashboardOut>("/dashboard", { params: { year_month: yearMonth } });

export const fetchAllowanceStatus = (yearMonth: string) =>
  apiGet<AllowanceStatusOut[]>("/dashboard/allowance-status", { params: { year_month: yearMonth } });

export const fetchPensionCredit = (year: number) =>
  apiGet<PensionCreditOut>("/dashboard/pension-credit", { params: { year } });

/** 청약저축·전세대출 소득공제 점검 */
export const fetchHousingDeduction = (year: number) =>
  apiGet<HousingDeductionOut>("/dashboard/housing-deduction", { params: { year } });

/** 의료비 세액공제 점검 */
export const fetchMedicalCredit = (year: number) =>
  apiGet<MedicalCreditOut>("/dashboard/medical-credit", { params: { year } });

export const fetchCardDeduction = (year: number) =>
  apiGet<CardDeductionOut>("/dashboard/card-deduction", { params: { year } });

export const fetchMonthOutlook = () => apiGet<MonthOutlookOut>("/dashboard/month-outlook");

/** 지난달 같은 날까지와 견준 이번 달 생활비(없으면 null). */
export const fetchMonthPace = () => apiGet<MonthPaceOut | null>("/dashboard/month-pace");

/** 다음 달부터 석 달 안에 올 큰 비정기 지출. */
export const fetchUpcomingExpenses = () => apiGet<UpcomingExpensesOut>("/dashboard/upcoming-expenses");

export const fetchMonthlyRetrospective = () =>
  apiGet<MonthlyRetrospectiveOut>("/dashboard/monthly-retrospective");
