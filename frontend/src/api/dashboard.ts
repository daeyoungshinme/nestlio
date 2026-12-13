import { apiGet } from "@/api/client";
import type { AllowanceStatusOut, CardDeductionOut, DashboardOut, HousingDeductionOut, MonthlyRetrospectiveOut, MonthOutlookOut, PensionCreditOut } from "@/types";

export const fetchDashboard = (yearMonth: string) =>
  apiGet<DashboardOut>("/dashboard", { params: { year_month: yearMonth } });

export const fetchAllowanceStatus = (yearMonth: string) =>
  apiGet<AllowanceStatusOut[]>("/dashboard/allowance-status", { params: { year_month: yearMonth } });

export const fetchPensionCredit = (year: number) =>
  apiGet<PensionCreditOut>("/dashboard/pension-credit", { params: { year } });

/** 청약저축·전세대출 소득공제 점검 */
export const fetchHousingDeduction = (year: number) =>
  apiGet<HousingDeductionOut>("/dashboard/housing-deduction", { params: { year } });

export const fetchCardDeduction = (year: number) =>
  apiGet<CardDeductionOut>("/dashboard/card-deduction", { params: { year } });

export const fetchMonthOutlook = () => apiGet<MonthOutlookOut>("/dashboard/month-outlook");

export const fetchMonthlyRetrospective = () =>
  apiGet<MonthlyRetrospectiveOut>("/dashboard/monthly-retrospective");
