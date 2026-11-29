import { api, apiDelete, apiGet, apiPost, apiPut } from "@/api/client";
import { withJsonErrorBody } from "@/api/transactions";
import type {
  AllowanceOut,
  AllowancesIn,
  CoachingThresholdsIn,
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

export const setNotifyEmails = (emails: string[]) =>
  apiPut<SettingsOut>("/settings/notify-emails", { emails } satisfies NotifyEmailsIn);

export const setCoachingThresholds = (payload: CoachingThresholdsIn) =>
  apiPut<SettingsOut>("/settings/coaching-thresholds", payload);

export const setInsuranceTargets = (payload: InsuranceTargetsIn) =>
  apiPut<SettingsOut>("/settings/insurance-targets", payload);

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
    .get<Blob>("/settings/export", { responseType: "blob" })
    .then((r) => r.data)
    .catch(async (err: unknown) => {
      throw await withJsonErrorBody(err);
    });

export const fetchJobStatus = () => apiGet<JobStatusOut[]>("/settings/jobs");
