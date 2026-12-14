import { apiGet } from "@/api/client";
import type { AllowanceStatusOut, CardDeductionOut, DashboardOut, HousingDeductionOut, MedicalCreditOut, MonthlyRetrospectiveOut, MonthOutlookOut, PensionCreditOut, UpcomingExpensesOut } from "@/types";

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

/** 다음 달부터 석 달 안에 올 큰 비정기 지출. */
export const fetchUpcomingExpenses = () => apiGet<UpcomingExpensesOut>("/dashboard/upcoming-expenses");

export const fetchMonthlyRetrospective = () =>
  apiGet<MonthlyRetrospectiveOut>("/dashboard/monthly-retrospective");
