/** JOB_REGISTRY 이름 → 화면 이름(설정 › 자동 작업 기록·최근 오류, 홈 실패 배너). 키 집합은 tests/test_dev_tooling.py가 JOB_REGISTRY와 대조한다. */
export const JOB_LABELS: Record<string, string> = {
  "daily-due-date-check": "반복거래 자동 기록 (매일 7시)",
  "weekly-summary-email": "주간 요약 (월 8시)",
  "monthly-summary-email": "월간 요약 (1일 8시)",
  "daily-threshold-safety-net": "예산·목표 확인 (매일 20시)",
  "monthly-net-worth-snapshot": "순자산 기록 (1일)",
  "event-reminder-check": "일정 리마인더 (수시)",
  "weekly-backup": "자동 백업 (월 3시)",
};
