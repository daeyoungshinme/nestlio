import { apiGet, apiPost, apiPut } from "@/api/client";
import type {
  AccountCreateIn,
  GrowlioImportIn,
  AccountOut,
  AccountStructureOut,
  AccountUpdateIn,
  AccountWithBalanceOut,
  BalanceCheckIn,
  BalanceCheckOut,
  GrowlioAccountOut,
  GrowlioSyncAllOut,
} from "@/types";

export const fetchAccounts = () => apiGet<AccountWithBalanceOut[]>("/accounts");

export const fetchBalanceChecks = () => apiGet<BalanceCheckOut[]>("/accounts/balance-check");

export const reconcileBalances = (payload: BalanceCheckIn) =>
  apiPost<BalanceCheckOut[]>("/accounts/balance-check", payload);

export const createAccount = (payload: AccountCreateIn) => apiPost<AccountOut>("/accounts", payload);

export const updateAccount = (id: number, payload: AccountUpdateIn) =>
  apiPut<AccountOut>(`/accounts/${id}`, payload);

export const deactivateAccount = (id: number) => apiPost(`/accounts/${id}/deactivate`);

export const syncAccount = (id: number) => apiPost<AccountOut>(`/accounts/${id}/sync`);

export const syncAllAccounts = () => apiPost<GrowlioSyncAllOut>("/accounts/sync-all");

export const fetchGrowlioAccounts = () => apiGet<GrowlioAccountOut[]>("/accounts/growlio-accounts");

export const importGrowlioAccounts = (payload: GrowlioImportIn) =>
  apiPost<AccountOut[]>("/accounts/growlio-import", payload);

export const fetchAccountStructure = (yearMonth: string) =>
  apiGet<AccountStructureOut>("/account-structure", { params: { year_month: yearMonth } });
