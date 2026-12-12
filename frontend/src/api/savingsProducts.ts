import { apiGet, apiPost, apiPut } from "@/api/client";
import type {
  GrowlioAccountOut,
  GrowlioSyncAllOut,
  SavingsProductAnnualPlanDetailOut,
  SavingsProductAnnualPlanListOut,
  SavingsProductAnnualPlanUpsertIn,
  SavingsProductCreateIn,
  GrowlioImportIn,
  SavingsProductGrowlioLinkIn,
  SavingsProductMaturityOut,
  SavingsProductOut,
  SavingsProductPlanListOut,
  SavingsProductUpdateIn,
} from "@/types";

export const fetchSavingsProducts = () => apiGet<SavingsProductOut[]>("/savings-products");

export const fetchSavingsMaturities = () => apiGet<SavingsProductMaturityOut[]>("/savings-products/maturity");

export const fetchSavingsProductsPlan = (yearMonth: string) =>
  apiGet<SavingsProductPlanListOut>("/savings-products/plan", { params: { year_month: yearMonth } });

export const fetchSavingsProductsAnnualPlan = (year: number) =>
  apiGet<SavingsProductAnnualPlanListOut>("/savings-products/annual-plan", { params: { year } });

export const fetchSavingsProductAnnualPlanDetail = (productId: number, year: number) =>
  apiGet<SavingsProductAnnualPlanDetailOut>(`/savings-products/${productId}/annual-plan/${year}`);

export const upsertSavingsProductAnnualPlan = (productId: number, payload: SavingsProductAnnualPlanUpsertIn) =>
  apiPut<SavingsProductAnnualPlanDetailOut>(`/savings-products/${productId}/annual-plan`, payload);

export const createSavingsProduct = (payload: SavingsProductCreateIn) =>
  apiPost<SavingsProductOut>("/savings-products", payload);

export const updateSavingsProduct = (id: number, payload: SavingsProductUpdateIn) =>
  apiPut<SavingsProductOut>(`/savings-products/${id}`, payload);

export const deactivateSavingsProduct = (id: number) => apiPost(`/savings-products/${id}/deactivate`);

export const fetchGrowlioAccounts = () => apiGet<GrowlioAccountOut[]>("/savings-products/growlio-accounts");

export const setGrowlioLink = (id: number, payload: SavingsProductGrowlioLinkIn) =>
  apiPut<SavingsProductOut>(`/savings-products/${id}/growlio-link`, payload);

export const syncSavingsProduct = (id: number) => apiPost<SavingsProductOut>(`/savings-products/${id}/sync`);

export const syncAllSavingsProducts = () => apiPost<GrowlioSyncAllOut>("/savings-products/sync-all");

export const importGrowlioAccounts = (payload: GrowlioImportIn) =>
  apiPost<SavingsProductOut[]>("/savings-products/growlio-import", payload);
