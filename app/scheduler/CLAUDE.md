# app/scheduler 컨벤션

잡은 in-process 스케줄러가 아니라 GitHub Actions 예약 워크플로가 `POST /internal/jobs/{job_name}`(`app/routers/internal_jobs.py`)을 호출해 실행한다. Render 무료 티어가 15분 미사용 시 슬립해 APScheduler를 유지할 수 없기 때문이다. **사용자 Supabase JWT가 없으므로 growlio 호출은 잡에서 할 수 없다**(대안은 [app/services/CLAUDE.md](../services/CLAUDE.md)의 기회주의적 갱신).

## 구조

- `jobs.py`: 잡 본문 (실제 로직은 `app/services`에 위임) — 트리거 방식이 바뀌어도 이 파일은 그대로 재사용된다. 시각은 `app/utils/dates.py`의 `now_kst()`/`today_kst()`로 읽어 서비스에 명시 주입한다(`datetime.now()`/`date.today()` 직접 호출 금지).
- `app/routers/internal_jobs.py`: `job_name → callable` 매핑(`JOB_REGISTRY`), `X-Internal-Job-Secret` 헤더 검증(`settings.internal_job_secret`), `POST /internal/jobs/{job_name}` 엔드포인트.
- `.github/workflows/scheduled-jobs.yml`: GitHub Actions `schedule:` cron (UTC 기준, KST = UTC+9로 환산)이 `curl`로 위 엔드포인트를 호출한다. 요일/말일 조건이 필요한 잡(주간·월간)은 워크플로 스텝 안에서 셸로 분기한다.

## 등록된 잡

| id (JOB_REGISTRY 키) | 스케줄 (KST) | 호출 |
|---|---|---|
| `daily-due-date-check` | 매일 07:00 | `transaction_trash_service.purge_deleted`(30일 지난 지운 거래 스냅샷 정리 — 실패해도 아래는 돌고 잡은 실패) + `recurring_service.generate_due_transactions` |
| `weekly-summary-email` | 매주 월 08:00 | `notification_service.send_weekly_summary(db, today=today_kst())` — 방금 끝난 지난주를 요약한다(dedup 키는 발송한 주의 월요일) |
| `monthly-summary-email` | 매월 1일 08:00 | `notification_service.send_monthly_summary(db, today=today_kst())` |
| `daily-threshold-safety-net` | 매일 20:00 | `notification_service.check_all_categories_threshold` + `goal_service.sync_challenge_statuses` + `check_all_goal_milestones` + `check_savings_pace_reminder`(월말 3일 전 저축 계획 미달 알림, 월 1회) + `notification_inbox_service.log_partner_daily_spending`(오늘 각자 기록한 손 입력 지출 요약을 알림함에, (날짜, 사람)당 1회) (실시간 체크 누락 대비 백스톱, 저장 이벤트 없이 연동 잔액만 자연 증가한 챌린지 상태 전환 포함) |
| `monthly-net-worth-snapshot` | 매월 1일 08:05 | `net_worth_service.record_snapshot` (순자산 추이 차트용 월별 스냅샷 기록) |
| `event-reminder-check` | 15분 간격 | `event_reminder_service.send_due_reminders` (일정 시작 전 리마인더 — 인앱 + 연결 시 메일) |
| `weekly-backup` | 매주 월 03:00 | `backup_service.upload_weekly_backup` (가구 데이터 전체 → Supabase Storage `backups/YYYY-MM-DD.json.gz`, 최근 8개 유지, Storage 미설정이면 `BackupNotConfiguredError`로 실패 기록, 오래된 백업 정리 실패는 경고만). 요일을 cron에 직접 쓴 유일한 잡(`0 18 * * 0` UTC = 월 03:00 KST) — 덮어쓰기라 밀려 실행돼도 안전해서 셸 요일 판정을 두지 않았다 |

## 세션 패턴

- 외부 HTTP 호출로 트리거되므로 요청 스코프 `get_db()`가 없다. 새 잡은 기본적으로 **`@_job("실패 로그 문구")` 데코레이터**를 쓴다 — 자체 `SessionLocal()`을 열어 `db` 하나를 넘기고, 예외는 로그를 남긴 뒤 **다시 던지며**(엔드포인트가 500 → GitHub Actions가 실패로 표시), `finally`에서 세션을 닫는다.
- 여러 단계를 독립적으로 돌리고 실패를 모아 한 번에 보고해야 하는 잡(`daily_threshold_safety_net`)만 직접 세션을 관리한다. 이때 실패한 단계 뒤에는 `db.rollback()`을 해야 다음 단계가 `PendingRollbackError`로 연쇄 실패하지 않는다. 시각은 잡 시작 때 한 번 읽어(`now_kst()`/`today_kst()`) 단계마다 키워드로 주입한다.
- 항목 루프(`recurring_service.generate_due_transactions`, `notification_service.check_all_goal_milestones`/`check_all_categories_threshold`, `event_reminder_service.send_due_reminders`)는 항목마다 잡고 롤백해 나머지를 처리한 뒤, 하나라도 실패했으면 끝에 `app.errors.PartialFailureError`(실패·처리 건수)를 던진다 — 잡이 500으로 끝나 Actions에 빨간불이 뜬다. 성공한 항목은 이미 커밋돼 있고 다음 실행이 실패분을 다시 시도한다(전부 멱등). 새 항목 루프도 이 규칙을 따른다.
- 테스트는 `tests/test_scheduler_jobs.py` — `conftest.py`가 `app.scheduler.jobs.SessionLocal`을 테스트 DB로 돌린다. `JOB_REGISTRY`의 잡마다 본문 테스트가 하나 이상 있다(잡의 `today_kst`/`now_kst`를 monkeypatch해 날짜를 고정하고, 재실행 멱등까지 본다). 새 잡도 같은 모양으로 추가한다.

## Google 연동 가드

- 알림 잡(`weekly_summary_email`/`monthly_summary_email`/`daily_threshold_safety_net`/`event_reminder_check`)은 `jobs.py`에 Gmail 가드가 없다 — 대신 한 단계 아래 서비스가 메일을 `notification_service.send_email_best_effort`로만 보낸다. 미연결이면 건너뛰고, 토큰 만료/revoke(`GoogleAuthError`)나 Gmail API 오류(`GmailSendError`)는 경고 로그만 남긴다 — 어떤 경우에도 인앱 알림(`NotificationLog`)은 남고 잡은 성공한다(예외: 일정 리마인더는 Gmail 일시 오류(`"failed"`)면 기록을 미뤄 다음 틱에 재시도한다). 토큰 만료는 `google_reauth` 인앱 알림(월 1회)으로 부부에게 알려 `scripts/google_auth_setup.py` 재실행을 유도한다.
- 결과적으로 연동 안 된 상태에서도 앱이 정상 동작한다는 목표는 동일하지만, 가드 위치는 잡마다 다르다 — 새 잡을 추가할 때 어느 계층에서 가드할지 확인한다.

## 보안

- `/internal/jobs/*`는 인증된 사용자 대상 API가 아니라 외부 크론이 호출하는 공개 URL이므로, `INTERNAL_JOB_SECRET` 환경변수와 `X-Internal-Job-Secret` 헤더를 `hmac.compare_digest`로 비교해 검증한다. 시크릿이 설정되지 않았으면 전부 401로 거부한다(fail-closed).
- 알 수 없는 `job_name`은 404로 응답한다 — 임의 코드 실행 표면이 되지 않도록 `JOB_REGISTRY`에 등록된 이름만 허용한다.

## 새 잡 추가 체크리스트

1. `jobs.py`에 `@_job(...)` 함수 작성. 메일은 `notification_service.send_email_best_effort`를 거치면 미연결 가드가 그 안에 있다(위 "Google 연동 가드") — Gmail을 직접 부르는 새 경로를 만들 때만 `is_connected()`로 가드한다. 예외는 삼키지 말고 전파한다(실패가 Actions에 보여야 함) — 한 항목 실패가 나머지를 막으면 안 되는 루프만 항목 단위로 잡고 롤백한다.
2. **멱등하게** 만든다 — curl이 `--retry 2 --retry-all-errors --max-time 170`이라 느리거나 부분 실패(500)한 잡은 첫 실행이 아직 도는 중에 다시 호출될 수 있다. 기존 잡은 `notification_log_service.already_sent`/스냅샷 upsert/`next_due_date` 전진으로 중복을 막는다. 다만 이 dedup들은 "확인 → 실행 → 기록" 사이에 창이 있어 두 실행이 겹치면 둘 다 통과하므로, `run_job`(`app/routers/internal_jobs.py`)이 잡 이름별 Postgres advisory lock(`app/scheduler/job_lock.py`)으로 같은 잡의 동시 실행을 막는다 — 겹친 호출은 잡을 돌리지 않고 `200 {"status": "skipped"}`. (NotificationLog 유니크 인덱스는 `goal_cheer` 같은 사건 알림·NULL `related_id` 때문에 쓰지 않는다.)
3. `app/routers/internal_jobs.py`의 `JOB_REGISTRY`에 `"job-name": job_function` 추가하고, 설정 화면 이름 `frontend/src/components/settings/JobStatusList.tsx`의 `JOB_LABELS`에도 같은 키(`tests/test_dev_tooling.py`가 대조)
4. `.github/workflows/scheduled-jobs.yml`에 필요한 cron 트리거(UTC 환산)와 curl 스텝 추가. 요일/날짜 조건은 `TZ=Asia/Seoul date`로 KST 기준 판정한다(cron이 밀려 UTC 자정을 넘겨도 흔들리지 않게). `concurrency.group`이 cron별로 나뉘어 있으니 새 cron도 자동으로 자기 그룹을 갖는다. 3·4가 어긋나면 `tests/test_dev_tooling.py`가 실패한다.

## 운영 주의

- 워크플로가 쓰는 Actions 시크릿: `APP_URL`(**백엔드** 서비스 `nestlio`의 URL — 정적 프론트 `nestlio-web`은 `/internal`을 넘기지 않아 SPA 폴백이 200을 돌려주므로 잡이 조용히 안 돈다), `INTERNAL_JOB_SECRET`(Render 환경변수와 같은 값), 선택 `GROWLIO_APP_URL`(growlio 슬립 해제용 warm-up, 없으면 건너뜀). 앞의 둘 중 하나라도 비면 첫 스텝이 `::error::Missing repository secrets`로 실패한다. 잡 스텝은 `!cancelled()`라 앞 잡이 실패해도 같은 틱의 다음 잡은 돈다(시크릿 확인 실패만 전부 건너뜀) — 실패한 스텝이 있으면 실행은 실패로 남는다. 새 잡 스텝도 같은 `if:` 모양을 따른다.
- curl은 `--fail-with-body`라 500 응답 본문(`job '<name>' failed: <예외 클래스명>`)이 Actions 로그에 남는다 — 스택트레이스는 Render 로그에서 본다.
- GitHub은 **60일간 저장소 활동이 없으면 예약(schedule) 워크플로를 자동 비활성화**한다 — 모든 잡이 조용히 멈춘다. 오래 커밋이 없었다면 Actions 탭에서 "nestlio scheduled jobs"가 활성 상태인지 확인한다.
- 실행 기록: `run_job`이 잡 앞뒤로 `job_run_service.record_start`/`record_success`/`record_failure`(자체 세션, 절대 raise 안 함 — skipped는 기록 안 함)를 남긴다(`household.job_runs`, 잡 이름당 한 행). 설정 › 데이터 지키기가 `GET /settings/jobs`로 잡별 마지막 성공·실패를 보이고, `event-reminder-check`(`WATCHED_JOB`)의 마지막 성공이 24시간을 넘으면 bootstrap `jobs_stale` → 홈 "자동 작업이 멈췄어요" 배너. 새 잡을 추가하면 프론트 `components/settings/JobStatusList.tsx`의 `JOB_LABELS`에도 이름을 넣는다.
