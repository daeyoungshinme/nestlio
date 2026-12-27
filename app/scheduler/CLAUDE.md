# app/scheduler 컨벤션

잡은 in-process 스케줄러가 아니라 외부 트리거가 `POST /internal/jobs/tick`(`app/routers/internal_jobs.py`)을 호출해 실행한다. 주 트리거는 **Supabase pg_cron**, 예비는 GitHub Actions 예약 워크플로다. **트리거 시각은 믿지 않는다** — GitHub cron은 실측 7~19시간씩 밀리거나 건너뛴다(2026-11 기준 15분 cron이 하루 1~3회). 어느 작업이 밀렸는지는 앱이 정한다. Render 무료 티어가 15분 미사용 시 슬립해 APScheduler를 유지할 수 없기 때문이다. **사용자 Supabase JWT가 없으므로 growlio 호출은 잡에서 할 수 없다**(대안은 [growlio.md](../../.claude/rules/growlio.md)의 기회주의적 갱신).

## 구조

- `jobs.py`: 잡 본문 (실제 로직은 `app/services`에 위임) — 트리거 방식이 바뀌어도 이 파일은 그대로 재사용된다. 시각은 `app/utils/dates.py`의 `now_kst()`/`today_kst()`로 읽어 서비스에 명시 주입한다(`datetime.now()`/`date.today()` 직접 호출 금지).
- `due.py`: 잡별 예정 시각 `SCHEDULE`(KST, 순서 = 실행 순서)과 판정 `due_jobs` — 가장 최근에 지난 예정 시각 이후 성공이 없으면 밀린 것. DB를 모르는 순수 함수. 가장 최근 회차만 따라잡는다 — 트리거가 한 주기 넘게 멈췄으면 그 사이 회차(예: 지난주 주간 요약)는 건너뛴다.
- `runner.py`: `JOB_REGISTRY`(`job_name → callable`), 잠금·실행 기록(`run`), 밀린 작업 전부 `run_due`(잠금을 잡은 뒤 밀렸는지 다시 확인), 홈 bootstrap 뒤 따라잡기 `catch_up_best_effort`(운영에서만 — 로컬은 운영 DB를 공유한다; 1시간 안에 실패한 잡과 일정 리마인더는 뺀다). 돌릴 잡이 있을 때만(`catch_up_pending`) 등록하고 bootstrap `catch_up_scheduled`로 알려 화면이 잠시 뒤 다시 받게 한다.
- `app/routers/internal_jobs.py`: `X-Internal-Job-Secret` 헤더 검증(`settings.internal_job_secret`), `POST /internal/jobs/tick`(밀린 작업 모두, 하나가 실패해도 나머지를 돌리고 500)과 `POST /internal/jobs/{job_name}`(하나를 바로 실행).
- `.github/workflows/scheduled-jobs.yml`: GitHub Actions `schedule:` cron (UTC 기준, KST = UTC+9로 환산)이 6시간마다 `curl`로 tick을 부른다(예비, growlio 깨우기 겸용). 요일·날짜 조건은 두지 않는다(`due.py`가 정본). 수동 실행은 잡 이름을 고를 수 있다.
- `scripts/sql/setup_pg_cron.sql`: 주 트리거 설치(사람이 Supabase SQL Editor에서 실행, 마이그레이션 아님 — 해제는 `remove_pg_cron.sql`). pg_cron `nestlio-tick`이 10분마다 `household.tick_due(now)`만 확인하고, 정해진 시각(KST 07·08·13·20시 10분과 20분)이거나 전후 10분 안에 리마인더가 있을 때만 tick을 부른다(주소·시크릿은 Vault). **무조건 자주 부르게 바꾸지 않는다** — Render 무료는 워크스페이스당(growlio 포함) 월 750시간이고 넘으면 모두 멈춘다. `check_migration_drift.py`가 이 함수를 실제 스키마에서 검증한다. `events` 칸이나 `due.SCHEDULE` 시각을 바꾸면 이 함수도 고치고 **Supabase에서 다시 실행**한다. 한계: 이미 있던 일정을 고쳐 리마인더 시각이 지나 버린 경우는 다음 tick에 나간다.

## 등록된 잡

스케줄은 `due.SCHEDULE`의 예정 시각이고, 그 뒤 첫 tick에 돈다. 늦게 돌아도 결과가 같아야 한다.

| id (JOB_REGISTRY 키) | 스케줄 (KST) | 호출 |
|---|---|---|
| `daily-due-date-check` | 매일 07:00 | `transaction_trash_service.purge_deleted`(30일 지난 지운 거래 스냅샷 정리) + `tag_service.purge_unused`(거래·반복거래 어디에도 안 붙은 태그, 만든 지 하루 안 된 것 제외 — 둘 다 실패해도 아래는 돌고 잡은 실패) + `recurring_service.generate_due_transactions` |
| `weekly-summary-email` | 매주 월 08:00 | `notification_service.send_weekly_summary(db, today=today_kst())` — 방금 끝난 지난주를 요약한다(dedup 키는 발송한 주의 월요일) |
| `monthly-summary-email` | 매월 1일 08:00 | `notification_service.send_monthly_summary(db, today=today_kst())` + 1월이면 `send_year_review`(지난해 연말 부부 결산, 해마다 1회) |
| `daily-threshold-safety-net` | 매일 20:00 | `notification_service.check_all_categories_threshold` + `goal_service.sync_challenge_statuses` + `check_all_goal_milestones` + `notification_reminder_service.check_savings_pace_reminder`(월말 3일 전 저축 계획 미달 알림, 월 1회) + `check_settlement_reminder`(매달 3일부터 지난달 부부 정산이 남았으면 알림함·메일, 지난달 키로 월 1회 — 1일 월간 요약 메일에도 정산 한 줄이 들어간다) + `check_recurring_reminders`(반복 내역마다 정한 며칠 전부터 적힐 날 전날까지 회차마다 1회, 알림함만) + `check_gift_event_upcoming`(마감하는 날의 다음 날 경조사 일정을 일정마다 1회, 알림함만) + `check_insurance_renewals`(갱신일 30일 전부터, 계약·갱신일마다 1회) + `check_savings_maturity`(예적금 만기 30일 전과 만기일, 상품·단계마다 1회) + `check_loan_maturity`(한꺼번에 갚을 대출의 만기 3개월 전과 1개월 전, 대출·단계마다 1회) + `check_low_balance`(일주일 안에 모자라게 될 통장, 알린 날이 지날 때까지 통장마다 1회) + `check_deduction_deadline`(12월 1일부터·26일부터 각 1회, 올해 연금·청약 공제 한도가 남았을 때) + `check_loan_paid_off`(잔액이 0이 된 대출에 켜진 상환 반복거래가 남았을 때 1회) + `notification_inbox_service.log_missed_partner_daily_spending`(각자 기록한 손 입력 지출의 하루 요약을 알림함에, (날짜, 사람)당 1회, 최근 3일 중 빠진 날을 채움). 예산 확인의 달·하루 요약·경조사 전날 알림은 "가장 최근에 지난 20:00"의 날짜 기준이다(새벽에 밀려 돌면 어제분) (실시간 체크 누락 대비 백스톱, 저장 이벤트 없이 연동 잔액만 자연 증가한 챌린지 상태 전환 포함) |
| `monthly-net-worth-snapshot` | 매월 1일 08:05 | `net_worth_service.record_snapshot` (순자산 추이 차트용 월별 스냅샷 기록) |
| `event-reminder-check` | tick마다 | `event_reminder_service.send_due_reminders` (일정 시작 전 리마인더 — 인앱 + 연결 시 메일) |
| `weekly-backup` | 매주 월 03:00(pg_cron은 3시에 깨우지 않으므로 실제로는 보통 07:10 tick, 예비 GitHub 03:17이 제때 오면 그때) | `backup_service.upload_weekly_backup` (가구 데이터 전체 → Supabase Storage `backups/YYYY-MM-DD.json.gz`, 최근 8개 유지, Storage 미설정이면 `BackupNotConfiguredError`로 실패 기록, 오래된 백업 정리 실패는 경고만) |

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
2. **멱등하게** 만든다 — curl이 `--retry 2 --retry-all-errors --max-time 170`이라 느리거나 부분 실패(500)한 잡은 첫 실행이 아직 도는 중에 다시 호출될 수 있다. 기존 잡은 `notification_log_service.already_sent`/스냅샷 upsert/`next_due_date` 전진으로 중복을 막는다. 다만 이 dedup들은 "확인 → 실행 → 기록" 사이에 창이 있어 두 실행이 겹치면 둘 다 통과하므로, `runner.run`이 잡 이름별 Postgres advisory lock(`app/scheduler/job_lock.py`)으로 같은 잡의 동시 실행을 막는다 — 겹친 호출은 잡을 돌리지 않고 `200 {"status": "skipped"}`. (NotificationLog 유니크 인덱스는 `goal_cheer` 같은 사건 알림·NULL `related_id` 때문에 쓰지 않는다.)
3. `runner.py`의 `JOB_REGISTRY`에 `"job-name": job_function`, `due.py`의 `SCHEDULE`에 예정 시각을 추가하고(`tests/test_scheduler_due.py`가 대조), 설정 화면 이름 `frontend/src/components/settings/JobStatusList.tsx`의 `JOB_LABELS`에도 같은 키(`tests/test_dev_tooling.py`가 대조)
4. `.github/workflows/scheduled-jobs.yml`의 수동 실행 선택지(`options`)에 이름을 추가한다(`tests/test_dev_tooling.py`가 대조). cron은 건드리지 않는다.

## 운영 주의

- 워크플로가 쓰는 Actions 시크릿: `APP_URL`(**백엔드** 서비스 `nestlio`의 URL — 정적 프론트 `nestlio-web`은 `/internal`을 넘기지 않아 SPA 폴백이 200을 돌려주므로 잡이 조용히 안 돈다), `INTERNAL_JOB_SECRET`(Render 환경변수와 같은 값), 선택 `GROWLIO_APP_URL`(growlio 슬립 해제용 warm-up, 없으면 건너뜀). 앞의 둘 중 하나라도 비면 첫 스텝이 `::error::Missing repository secrets`로 실패한다.
- curl은 `--fail-with-body`라 500 응답 본문(`job '<name>' failed: <예외 클래스명>`, 여럿이면 `; `로 이음)이 Actions 로그에 남는다 — 스택트레이스는 Render 로그에서 본다. **429는 실패로 치지 않는다** — Render 앞단 Cloudflare가 GitHub 러너 IP에 봇 챌린지를 걸 때 오는 응답이라(2026-12-23) `::warning::`만 남긴다. 그래서 예비 트리거가 계속 429여도 Actions는 초록이다 — 트리거가 정말 멈췄는지는 홈 `jobs_stale` 배너와 아래 pg_cron 확인으로 본다.
- pg_cron이 설치돼 도는지 확인(읽기만, Supabase SQL Editor): `select jobname, schedule, active from cron.job;`에 `nestlio-tick`이 `active = true`로 있고, `select status, start_time from cron.job_run_details order by start_time desc limit 5;`가 최근 10분 간격 `succeeded`면 정상. `cron` 스키마가 없거나 행이 없으면 `scripts/sql/setup_pg_cron.sql`을 실행한다(1단계가 백엔드 주소·`INTERNAL_JOB_SECRET`을 Vault에 넣으니 값을 채워서).
- GitHub은 **60일간 저장소 활동이 없으면 예약(schedule) 워크플로를 자동 비활성화**한다 — 모든 잡이 조용히 멈춘다. 오래 커밋이 없었다면 Actions 탭에서 "nestlio scheduled jobs"가 활성 상태인지 확인한다.
- 실행 기록: `runner.run`이 잡 앞뒤로 `job_run_service.record_start`/`record_success`/`record_failure`(자체 세션, 절대 raise 안 함 — skipped는 기록 안 함)를 남긴다(`household.job_runs`, 잡 이름당 한 행). 설정 › 데이터 지키기가 `GET /settings/jobs`로 잡별 마지막 성공·실패를 보이고, `event-reminder-check`(`WATCHED_JOB`)의 마지막 성공이 24시간을 넘으면 bootstrap `jobs_stale` → 홈 "자동 작업이 멈췄어요" 배너(트리거 자체가 멈춤). 트리거는 도는데 잡이 연달아 실패하면(`job_runs.consecutive_failures` ≥ `FAILING_AFTER`(2), 성공하면 0) bootstrap `failing_jobs` → 홈 "자동 작업이 계속 실패해요" 배너(멈춤 배너가 떠 있으면 숨김). 실패하면 `error_event_service.record("job:<이름>", ...)`로 최근 오류 목록에도 남기고, 그날 처음 본 실패면 알림함 `app_error` + 메일(같은 잡·같은 예외는 하루 한 번)을 보낸다 — pg_cron 경로의 500은 아무도 받아보지 않으므로.
