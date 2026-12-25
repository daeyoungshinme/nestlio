import { api, apiDelete, apiGet, apiPost, apiPut } from "@/api/client";
import { withJsonErrorBody } from "@/api/transactions";
import type {
  AllowanceOut,
  AllowancesIn,
  CardDeductionProfileOut,
  CardDeductionProfilesIn,
  TaxSimplifiedIn,
  TaxSimplifiedOut,
  CoachingThresholdsIn,
  ErrorEventOut,
  HomeCardId,
  HomeCardsIn,
  InsuranceTargetsIn,
  JobStatusOut,
  NotificationPrefsIn,
  NotifyEmailsIn,
  SettingsOut,
  TestEmailResultOut,
} from "@/types";

export const fetchSettings = () => apiGet<SettingsOut>("/settings");

export const fetchAllowances = () => apiGet<AllowanceOut[]>("/settings/allowances");

export const setAllowances = (payload: AllowancesIn) => apiPut<AllowanceOut[]>("/settings/allowances", payload);

export const setCardDeductionProfiles = (payload: CardDeductionProfilesIn) =>
  apiPut<CardDeductionProfileOut[]>("/settings/card-deduction", payload);

export const setTaxSimplified = (payload: TaxSimplifiedIn) =>
  apiPut<TaxSimplifiedOut>("/settings/tax-simplified", payload);

export const setNotifyEmails = (emails: string[]) =>
  apiPut<SettingsOut>("/settings/notify-emails", { emails } satisfies NotifyEmailsIn);

export const setCoachingThresholds = (payload: CoachingThresholdsIn) =>
  apiPut<SettingsOut>("/settings/coaching-thresholds", payload);

export const setInsuranceTargets = (payload: InsuranceTargetsIn) =>
  apiPut<SettingsOut>("/settings/insurance-targets", payload);

export const setHomeCards = (hidden: HomeCardId[]) =>
  apiPut<SettingsOut>("/settings/home-cards", { hidden } satisfies HomeCardsIn);

export const setNotificationPrefs = (payload: NotificationPrefsIn) =>
  apiPut<SettingsOut>("/settings/notification-prefs", payload);

export const uploadCouplePhoto = (file: File) => {
  const form = new FormData();
  form.append("file", file);
  return apiPost<SettingsOut>("/settings/couple-photo", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
};

export const deleteCouplePhoto = () => apiDelete<SettingsOut>("/settings/couple-photo");

export const testWeeklyEmail = () => apiPost<TestEmailResultOut>("/settings/test-weekly-email");

export const testMonthlyEmail = () => apiPost<TestEmailResultOut>("/settings/test-monthly-email");

/** 가구 데이터 전체(JSON) — 토큰·전송 큐는 서버가 뺀다. */
export const fetchHouseholdExport = () =>
  api
    // 가구 전체 덤프라 평소 15초보다 오래 걸릴 수 있고, 무거운 요청이라 게이트웨이 재시도로 거듭 보내지 않는다.
    .get<Blob>("/settings/export", { responseType: "blob", timeout: 60_000, "axios-retry": { retries: 0 } })
    .then((r) => r.data)
    .catch(async (err: unknown) => {
      throw await withJsonErrorBody(err);
    });

export const fetchJobStatus = () => apiGet<JobStatusOut[]>("/settings/jobs");
export const fetchErrorEvents = () => apiGet<ErrorEventOut[]>("/settings/errors");
