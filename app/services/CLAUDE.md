# app/services 컨벤션

비즈니스 로직 계층. 루트 [CLAUDE.md](../../CLAUDE.md)의 `routers → services → models` 규칙에 따라 새 기능은 여기서부터 작성한다.

## 함수 시그니처

- 클래스 없이 모듈 레벨 함수. 첫 인자는 항상 `db: Session`.

## 시간 결정론

- 시간이 필요한 함수는 `today=`/`now=` 파라미터로 주입받는다(예: `recurring_service.generate_due_transactions(db, today=...)`). 테스트는 여기에 고정 날짜를 넘긴다 — 이 패턴의 핵심 목적이다.
- `today = today or today_kst()` 같은 폴백은 "인자 생략 시 오늘"의 얇은 방어로만 허용한다. 경계·경과월 계산 등 실제 판단은 주입값으로 한다.
- 시각은 `app/utils/dates.py`의 `now_kst()`/`today_kst()`로만 읽는다. 스케줄러 잡이 합법적 주입 지점이다.

## "리소스 없음" 처리

- 주 리소스(path param id)를 못 찾으면 `None` 반환 → 라우터가 404로 변환하는 게 기본.
- 요청 바디로 참조된 보조 리소스가 없거나 상태 충돌(이미 연결됨 등)처럼 라우터가 404/409를 구분해야 하면 전용 예외 클래스를 raise한다(`notification_service`/`invite_service`가 주 리소스에도 예외를 쓰는 건 기존 관례로 유지).
- 전용 예외는 `app/errors.py`의 베이스(`InvalidInputError` 400 / `ForbiddenError` 403 / `NotFoundError` 404 / `ConflictError` 409 / `PayloadTooLargeError` 413 / `UnprocessableError` 422 / `UpstreamError` 502 / 그 하위 `ServiceUnavailableError` 503)를 상속한다. `app/exception_handlers.py`가 전역에서 `{"detail": str(exc)}`로 바꾸므로 **라우터는 catch해서 HTTPException으로 다시 던지지 않는다**. 맨 `ValueError`를 도메인 오류로 쓰지 않는다(라우터마다 400/409로 제각각 매핑되던 원인). 상태코드는 `tests/test_exception_handlers.py`가 고정한다.
- 한 함수에 두 방식이 섞여 있다고 자동으로 버그는 아니다 — 라우터까지 대조해 각 분기가 실제로 다른 상태를 구분하는지 본다.

## 라우터에 두지 않는 것

라우터는 입력 파싱·인증·서비스 호출·응답 헤더만 한다. 아래는 서비스에 있다 — 새 엔드포인트도 같은 자리에 둔다.
- 여러 서비스 조합으로 만드는 화면 응답: `dashboard_service`(`build`·`bootstrap`·`build_retrospective`·`yearly_report`), 설정 응답 `settings_service.build_settings_out`, 계획 화면 `cashflow_plan_service.plan_view`·`annual_plan_service.plan_view`(가구 임계값으로 예산 상태 계산), 저축·투자 계획 `savings_product_plan_service.plan_view`·`annual_plan_view`, 일정 목록 `event_service.list_view`(일정 + 예정 반복거래)
- 저장 직후 best-effort 부수효과(실패해도 응답은 성공): `notification_service.alert_budget_after_transaction_save`·`celebrate_goal_milestone_best_effort`, `notification_inbox_service.log_partner_saving_best_effort` — 실패 시 롤백까지 하므로 라우터는 try/except 없이 부른다
- 기본 조회 기간(`transaction_service.period_or_this_month`·`list_with_totals`), 업로드 디코딩(`transaction_import_service.decode_upload`), 할부 개월 수(`cashflow_plan_service.split_item_for_rest_of_year`), 사용자 자동 미러링·정원(`user_service.ensure_mirrored_user`)

## Google 연동 가드

- Google 연동은 Gmail 알림 메일 발송뿐이다(구글 캘린더 동기화·시트 가져오기는 토큰 유지비 대비 쓰임이 적어 2026-10 제거). `gmail_service`를 부르기 전에 `google_auth.is_connected()`를 확인한다. 미연결이면 `GoogleNotConnectedError`.
- 알림 메일은 `gmail_service.send_email`을 직접 부르지 않고 `notification_service.send_email_best_effort`를 거친다 — 가드 + `GoogleAuthError`/`GmailSendError`를 경고 로그로 흡수해 메일 실패가 인앱 알림이나 예약 잡을 막지 않게 한다. 결과는 `"sent"`/`"skipped"`(미연결·토큰 만료 — 재시도 무의미)/`"failed"`(일시 오류)로 돌려주고, 대부분의 호출부는 무시하고 `notification_log_service.log_sent`를 남긴다. 수신자를 좁힐 땐 `to=`(배우자 일정 알림이 행위자 제외). 요청 처리 중에 보내는 알림(일정·할일 배우자 알림, 예산 경보)은 `queue_email_best_effort(..., background_tasks=)`로 수신자만 정하고 Gmail 호출은 응답 뒤 `BackgroundTasks`(자체 세션)로 미룬다 — 인앱 기록·dedup은 요청 안에서 남긴다. `background_tasks`가 없으면(예약 잡) 바로 보낸다. 제목·본문 문자열은 `email_templates`에서 만든다(텍스트 본문은 인앱 `detail`로도 쓰인다). 사용자가 직접 누른 테스트 메일은 반대로 `gmail_service.send_email`을 직접 불러 예외를 라우터까지 올린다. 초대장도 `send_email`을 직접 부르지만 실패는 흡수해 `Invite.email_sent=False`로 남긴다(초대는 만들어지고 화면이 수락 링크를 복사하라고 안내한다 — `invite_service._send_invite_email`). 테스트 메일은 정규 발송 기록(`log_sent`)을 남기지 않는다(남기면 그 주기 예약 발송이 dedup에 막힌다). 메일 본문 HTML에 넣는 사용자 입력은 `email_templates._esc`로 이스케이프한다.
- 순환 의존·부팅 비용을 피하려고 함수 내부 지연 import를 쓰는 곳이 있다.

## 알림 dedup

- 같은 알림의 중복 발송은 `NotificationLog`(`notif_type` + 기간 키) 기록으로 막는다. 헬퍼(`already_sent`/`log_sent`, 목표 마일스톤용 `highest_crossed_milestone`/`milestone_already_logged`/`log_milestone`)는 다른 서비스를 import하지 않는 말단 모듈 `notification_log_service.py`에 있다(`notification_service`를 import하면 순환이 되는 모듈도 쓸 수 있게). 새 알림 종류도 이 패턴을 따른다.
- 배우자 지출 하루 요약(`partner_daily_spending`)은 dedup 키가 `YYYY-MM-DD:<사용자 id 앞 8자>`(`partner_daily_spending_key`)이고 `log_sent(read_by=기록한 사람, now=)`로 본인에게는 읽음으로 남긴다 — 기준은 그날 기록한(`created_at`) 손 입력 지출(반복거래 자동 생성·저축 제외). 메일은 보내지 않는다.
- dedup이 없는 "사건" 알림(`goal_cheer`, `partner_saving`, `todo`, `event_change`)은 `notification_log_service.log_event`로 남긴다 — `year_month`에 초 단위 ISO 시각(String(20)), 행동한 본인은 `NotificationRead`로 바로 읽음, 실패하면 롤백 후 raise(호출자가 best-effort로 흡수). `partner_saving`은 사용자가 직접 입력한 저축 거래(`POST /transactions`)에서만 남긴다 — 반복거래 자동 생성·CSV 가져오기는 알림함을 덮으므로 제외.

## 모듈 분할 지도

큰 서비스는 책임별로 나뉘어 있다. 의존 방향을 거꾸로 만들면 순환 import가 생긴다.

| 묶음 | 모듈과 책임 | 주의 |
|---|---|---|
| 거래 | `transaction_service`(CRUD, 유형·카테고리 구분 일치 `validate_category_kind`(반복거래도 공유), 저축상품 연결 검증, 결제카드 → 계좌·결제수단 `_apply_card`, growlio push) · `card_service`(결제카드 CRUD, 지난 거래에 결제계좌 채우기 `apply_to_unlinked`) · `transaction_report_service`(한 기간 집계·`period_snapshot`, 공용 쿼리 조각) · `transaction_trend_service`(여러 달 시계열·평균, 범위 1회 조회 후 달별 버킷팅) · `transaction_import_service`(CSV import·export — 칸 해석은 `transaction_import_parsing`, 카테고리 추론은 `transaction_import_inference`로 나뉨) | 아래 "누가 기록했나 vs 누가 썼나" 참고 |
| 일정 | `event_service`(CRUD, 반복 전개 `occurrences_in_range`, 완료는 단건 `Event.completed_at`·반복 `EventOccurrenceCompletion` 회차별) · `event_reminder_service`(리마인더, 배우자 알림) | `event_service`는 알림을 모른다 — 생성·수정·삭제 뒤 배우자 알림(알림함 `event_change` + 메일, `event_reminder` 토글을 함께 씀)은 라우터가 `notify_other_spouse_best_effort`로 부른다 |
| 할일 | `todo_service`(CRUD, 완료 토글, 반복 다음 회차 생성) · `todo_notification_service`(알림함·메일) | `todo_service`는 알림을 모른다 — 일정과 같이 라우터가 부른다. 반복은 회차마다 행이 하나(`previous_todo_id`로 연결)이고, 완료 전환은 조건부 UPDATE라 동시 체크에도 다음 회차가 하나만 생긴다. "각자 완료"(`each_completes`, 공동 할일만)는 사람별 체크 `TodoCompletion`을 쌓고 활성 사용자 전원이 체크하면 완료(할일 행을 `FOR UPDATE`로 잠가 마지막 체크 경합 방지). `set_completed`는 `CompleteOutcome`(`partial`이면 라우터가 `notify_own_part_done`)을 돌려준다. `priority`(urgent/high/normal/low, 기본 normal)는 저장·다음 회차 복사만 하고 정렬은 프론트(`sortOpenTodos`)가 한다 |
| 저축상품 | `savings_product_service`(CRUD, `list_products`, `get_emergency_fund_balance`, 잔액 증감은 DB 원자 UPDATE `adjust_balance`, growlio 계좌 하나는 활성 상품 하나에만 연결 `growlio_client.GrowlioAccountAlreadyLinkedError` 409) · `savings_product_plan_service`(연간계획·실적, `PLAN_PRODUCT_TYPES`) · `savings_product_growlio_service`(growlio 동기화) | 상품 목록은 항상 `list_products(db)` 재사용 |
| 목표 | `goal_service`(CRUD, 챌린지 상태 동기화, 자금원 연동, growlio 조회) · `goal_progress_service`(진행률·ETA·`to_out`, 커밋 없음. 목표 여러 개는 `list_out`/`current_amounts`로 — 목표마다 `to_out`/`compute_current_amount`를 돌리면 N+1) · `combined_goal_service`(통합 목표 구성·목표금액 재계산, 모델만 import하는 말단) · `growlio_goal_snapshot_service`(growlio 목표 저장값) | `goal_service` → `goal_progress_service` 단방향. `combined_goal_service`는 서비스를 import하지 않는다(목표·스냅샷 서비스 양쪽이 부른다) |
| 알림 | `notification_service`(발송·판정) · `notification_inbox_service`(목록·읽음·반응·목표 응원) · `notification_log_service`(dedup·사건 기록) · `notification_settings_service`(알림 종류별 켜짐·수신자) | 앞 둘은 서로 import하지 않음 |
| 용돈 | `allowance_service`(사람별 월 용돈액 — `user_settings` 키 `allowance:<user id>`, 실적 = 그 사람이 쓴(owner) 변동·비정기 지출, 공통·고정비·저축 제외, 상태는 가구 예산 임계값) | 용돈 알림은 `notification_service.check_allowance_alert`(거래 저장 후, 인앱만, `threshold_alert` 토글 공유, 키 `YYYY-MM:w|c:<id 8자>`) |
| 기타 리소스 | `category_service`(카테고리 CRUD·비활성화) · `loan_service`(대출 CRUD·비활성화) · `couple_photo_service`(부부 사진 — Supabase Storage, 유무는 `user_settings.couple_photo_version`) | `loan_service` 테스트는 `test_financial_plan_services.py`(tests/CLAUDE.md) |
| 데이터 안전 | `backup_service`(가구 전체 JSON 내보내기 `export_household` — `household` 메타데이터 순회라 새 테이블도 자동 포함, 토큰·전송 큐(`EXCLUDED_TABLES`)·초대 토큰 칸 제외; 주간 백업 `upload_weekly_backup` → Storage `backups/`, 최근 8개) · `storage_client`(Supabase Storage REST 조각 — 사진·백업 공용, 예외 변환은 호출자) | 새 시크릿 테이블·칸을 만들면 `EXCLUDED_TABLES`/`EXCLUDED_COLUMNS`에 넣는다 |
| 코칭 | `coaching_engine`(규칙 기반 `Insight`, `compute_insights`) · `savings_coaching_service`(여유자금 배분, 비상금, 저축 페이스·연속 달성) · `spending_review_service`(절감 점검: 규칙별 월 절감 추정 `SavingOpportunity`, 중복 합산 방지 `merge_opportunities`) | `coaching_engine` → `savings_coaching_service` 단방향. `spending_review_service` → `coaching_engine`(벤치마크 임계값) 단방향. `insurance_review_service`(보험 계약 점검, 해지 권고 안 함) → `insurance_service`·`insurance_target_service`(적정 가입금액 기준)·`spending_review_service`. 보험료 카테고리는 소비 점검의 벤치마크·추세·소액 반복·만성 초과 규칙에서 모두 빠지므로 `dashboard_service.build_savings_review`가 두 총액을 그냥 더한다 |

- `transaction_import_service`(흐름) + `transaction_import_parsing`(`parsing` — 칸 해석·이름 매칭, 순수 함수) + `transaction_import_inference`(`inference` — 메모 이력·가맹점 키워드 카테고리 추론): 진입점은 `import_rows(db, rows, user_id)`이고 `import_csv`는 CSV 문자열을 `rows`로 나눠 위임하는 얇은 래퍼다 — 매칭/skip 로직은 `import_rows` 쪽만 고친다. `import_rows`는 조회를 한 번에 모은 `_ImportContext`(카테고리 사전, 메모 이력 `inference.MemoIndex`, 계좌·카드 이름 `parsing.NameIndex`, 사용자)를 만든 뒤 1) 행 해석 + 파일 안 병합(`_parse_rows` → `_ParsedRows`, 병합 후보는 (날짜, 구분, 카테고리) 키로 찾음) 2) 기존 거래 조회(`_existing_by_day`, 날짜 집합 1회) 3) 묶음마다 기존 거래 채우기·건너뛰기(`_match_existing`/`_backfill`) 또는 생성(`_create_group`, SAVEPOINT) 순으로 돌고 마지막에 한 번 commit한다. 행마다 학습 메모·이름 목록을 훑지 않는다 — 메모 부분 일치는 학습 메모 전체가 아니라 메모의 부분 문자열을 긴 것부터 사전에서 찾는다(`inference.MemoIndex.partial_matches`). CSV 헤더·라벨을 바꿀 때는 `CSV_HEADER`/`CSV_TYPE_LABELS`/`CSV_TYPE_BY_LABEL`과 헤더 없는 파일용 `parsing.POSITIONAL_COLUMNS`·헤더 별칭 `parsing.COLUMN_ALIASES`를 함께 갱신한다. 헤더 행이 있으면 칸을 이름으로 찾는다(순서 무관). 계좌·카드 칸은 활성 계좌·카드 이름으로 매칭(`parsing.NameIndex.match`, 못 찾으면 비워 넣고 `unmatched_accounts`/`unmatched_cards`). 카드는 카드 칸 → 계좌로 못 찾은 계좌 칸(카드가 계좌 종류이던 시절의 내보내기) → 결제수단 칸("신용카드" 같은 일반 표기 제외) 순으로 찾고(`parsing.resolve_card`), 찾으면 결제수단은 카드 종류, 계좌는 계좌 칸에 적힌 계좌(없으면 카드의 결제계좌)다 — 화면 입력은 카드 우선이지만 CSV는 기존 기록의 이관이라 적힌 계좌가 실제 나간 계좌다(결제계좌를 바꾼 뒤 재가져오기해도 지난 거래가 옮겨지지 않게). 결제수단은 한국어 라벨·별칭(`parsing.parse_payment_method`, 모르는 값은 `other` — 값·라벨·카드 종류 매핑의 정본은 `app/constants/payment_methods.py`), 소유자는 가구 사용자 표시 이름·이메일(`parsing.match_owner`, "공통"=None, 못 찾으면 `unmatched_owners`). 금액은 저장 범위(`AMOUNT_LIMIT`) 안의 0 이상, 소수 둘째 자리까지만 받고 나머지는 사유와 함께 건너뛴다(`parsing.parse_amount` — NaN·Infinity·음수 포함, 취소·환불은 직접 정리). 한 파일은 `MAX_IMPORT_ROWS`행까지. 카테고리 칸은 그 행 구분의 활성 카테고리 이름으로 찾고, 비었거나 찾지 못하면 `inference.infer_category`가 메모로 과거 거래에서 추론하고(정규화 메모 정확 일치 → 포함된 가장 긴 학습 메모(같은 길이면 이력 건수 많은 쪽), 같은 구분·활성 카테고리만, 최다 건수 → 최근순), 없으면 `inference.keyword_category`(가맹점 키워드 사전 `app/constants/merchant_keywords.py`, 지출만, 기본 카테고리 이름 기준이라 그 이름이 없는 가구는 무시), 그래도 없으면 업로드 시 고른 `fallback_category_id`(같은 구분일 때만) — 출처는 `auto_categorized[].source`. 명시된 카테고리는 덮어쓰지 않고, 같은 파일 앞 행도 학습하며, 추론한 행은 `auto_categorized`로 알린다. 이어서 같은 날·구분·카테고리에 메모가 비슷한(`parsing.similar_memo` — 정규화 후 같거나 2자 이상 포함, 빈 메모 제외) 행은 금액을 합쳐 한 건으로 만들고(`merged`), 그 결과가 이미 저장된 거래(같은 날·구분·금액, 비슷한 메모)와 겹치면 새로 만들지 않고 그 거래의 **비어 있는** 카드·계좌·결제수단·소유자만 채운다(`_backfill`, `updated` — 기존 값·카테고리는 절대 덮어쓰지 않음). 채울 게 없으면 `DUPLICATE_REASON`으로 건너뛴다 — 재업로드가 멱등이고, 칸을 채운 CSV를 다시 올리면 기존 거래가 채워진다. 그래서 **카드·계좌·결제수단·소유자는 병합 기준에 넣지 않는다**(넣으면 처음 합쳐 들어간 줄에 다른 계좌를 채워 다시 올릴 때 묶음이 갈라져 중복 생성) — 묶음 안 값이 다르면 처음 나온 비어 있지 않은 값. 묶음으로 못 찾았지만 줄마다 서로 다른 기존 거래가 있으면 줄 단위로 처리한다. 날짜·금액은 은행·카드 앱 형식도 받는다(`parsing.parse_date`: `2026.10.26`·`2026/10/26`·`20261026`·뒤에 시각, `parsing.parse_amount`: `12,000원`).
- **결제카드(`Card`)**: 거래에 카드가 있으면 `account_id`·`payment_method`는 저장 시 카드의 결제계좌·종류로 **복사**한다(조회 때 카드에서 꺼내지 않음 — 잔액·순자산·목표 집계는 `account_id`만 본다). 신용카드도 결제일이 아니라 사용일에 결제계좌에서 빠진다. 수정 때 카드가 그대로면 저장된 계좌를 유지한다(결제계좌를 바꿔도 지난 거래는 실제로 나간 계좌에 남고, 비활성 카드의 거래도 고칠 수 있게). 새로 지정하는 카드만 활성이어야 한다(`CardNotFoundError` 400). 계좌·저축상품도 같다 — 새로 지정할 때만 활성 검사(`_validate_references(new_account=, new_product=)`, 비활성 항목은 잔액·순자산에서 빠진다). 반복거래의 상품이 그 사이 비활성이 되면 상품 없이 만든다. 목표 자금원도 같다 — 새로 연결할 때만 활성 검사(`goal_service._apply_funding_sources`)하고, 비활성 자금원은 연동 행을 남긴 채 목표 금액·계획액에서 빠진다(`goal_progress_service.active_funding_sources`). 계좌 종류 `card`는 2026-10 `cards` 테이블로 옮겨 없어졌다(마이그레이션 `b7e3c9a1d4f6`).
- **저축 분류는 카테고리 기준**: 저축상품이 연결됐거나 **저축 카테고리**(`Category.is_savings`)인 거래는 지출이 아니라 저축이다(`transaction_report_service.is_savings_transaction` — `period_expense_filters`는 이걸 빼고, 부부별 `savings_investment`는 이걸 더한다). 상품 없이 저축 카테고리로 들어온 거래(CSV 가져오기·예전 반복거래)도 같다 — 가계부 화면(`category.is_savings`)과 같은 기준. 상품별 납입 실적(`savings_product_plan_service._actuals_between`)만 상품 연결 거래를 센다. 반복거래도 저축상품을 연결할 수 있고(`RecurringExpense.savings_product_id`, `validate_savings_link` 공유) 자동 생성 거래에 그대로 넘겨 잔액·growlio 반영이 오른다.
- **지운 거래 되돌리기**: 단건·일괄 삭제(`_stage_delete`)는 삭제와 같은 커밋으로 `DeletedTransaction`(id = 거래 id, 컬럼 값 JSON 스냅샷)을 남긴다. `restore_deleted`는 같은 id로 다시 만들고 저축상품 잔액·growlio 입금 큐를 생성과 같은 커밋으로 다시 반영한다 — 없어졌거나 비활성인 계좌·저축상품·카드는 비우고 경고(`warnings`), 카테고리가 없거나 구분이 어긋나면 `TransactionNotRestorableError` 409. 보관은 `DELETED_RETENTION_DAYS`(30일), 정리는 `daily-due-date-check`의 `purge_deleted`.
- **누가 기록했나 vs 누가 썼나**: `Transaction.user_id`는 입력한 사람, `Transaction.owner_user_id`는 실제 소비 주체(공통 지출은 `NULL`)다. 배우자가 대신 입력하는 경우가 있어 "부부별 지출" 표시는 `*_by_owner` 계열 집계를 쓴다. 새 집계 함수는 어느 축이 필요한지 먼저 정한다.

## coaching_engine / savings_coaching_service

- DB 쓰기 없음. 대부분 순수 계산 함수(집계값 → `Insight`)라 파라미터화 테스트로 경계값을 촘촘히 검증한다(`tests/test_coaching_engine.py`). 새 룰도 같은 방식으로.
- 예외: `compute_insights`, `emergency_fund_context`, `compute_surplus_allocation`, `savings_pace_history`는 `db`를 받아 직접 조회까지 하는 DB-aware 래퍼다 — 순수 함수로 착각하지 않는다.
- 부부가 바꿀 수 있는 설정값(코칭 임계값 `coaching_settings_service`, 보험 적정 기준 `insurance_target_service`)은 `user_setting_service.get_overrides`/`set_overrides`(키 prefix + `settings` 기본값 폴백, 손상 값도 폴백)로 읽고 쓴다 — 새 설정 묶음도 같은 헬퍼로. `user_settings`는 가구 공유라 key당 한 행(`uq_user_settings_key`)이고 `user_id`는 마지막으로 저장한 사람이다. 심각도 정렬은 `app/constants/severity.severity_rank`, 문구의 금액 표기는 `app/utils/money.format_won`.
- 그룹 기반 규칙(벤치마크 인사이트·절감 점검 벤치마크·정기결제 후보 제외)은 `Category.benchmark_group`에 기댄다. 흔한 이름 → 그룹 표는 `app/constants/benchmark_groups.DEFAULT_CATEGORY_BENCHMARKS`(시드와 백필 마이그레이션 `d3a7e1c5b9f2`가 공유)이고, 그룹을 안 붙인 가구를 위해 보험·주거는 이름으로도 본다(`spending_review_service.is_insurance_category`/`is_housing_category`). 카테고리 단위 인사이트는 `Insight.category_id`를, 모든 인사이트는 `year_month`를 실어 화면이 그 카테고리·그 달로 링크한다.
- 임계값은 하드코딩하지 않고 `settings`에서. 예산 경고/위험 %는 가구가 바꿀 수 있으므로 예산 상태를 계산하는 곳(계획 화면, 예산 알림 메일)은 `coaching_settings_service.budget_thresholds(db)`를 꺼내 `budget_vs_actual` 등에 넘긴다 — 생략하면 env 기본값이 쓰여 화면과 알림 판정이 어긋난다.
- **"얼마 저축할지"의 원본은 저축·투자 상품의 월 계획**(`savings_product_plan_service.planned_by_product_for_month` — 그 해 `SavingsProductAnnualPlan`이 있으면 그 기간(start~end) 밖 달은 0, 기간 안은 그리드 값(빈 달은 `monthly_saving_amount`), 그 해 계획이 없으면 `monthly_saving_amount`. 규칙은 `_planned_amount` 한 곳). 목표 페이스(`goal_pace`)는 진행 중인 달이면 월 계획 × 경과일/말일(`month_elapsed_ratio`) 대비로 보고, 아직 납입이 0원이면 내지 않는다. 연속 달성(`savings_streak_months(last_in_progress=)`)은 진행 중인 달을 이미 달성했을 때만 센다. `savings_pace_basis`가 (실적, 목표)를 고른다: 그 달 상품 계획이 있으면 계획 대비 실제 납입액(저축상품 연결 거래), 없는 가구만 목표들의 `monthly_saving_amount` 합 대비 수입−지출로 폴백. 목표의 월 계획액도 같은 원본(`goal_progress_service.planned_monthly_for_goal`)이고, 목표 저장은 연동 상품의 계획액을 건드리지 않는다.
- **"남은 돈 중 실제 저축"**(`savings_execution` 인사이트, `investable_surplus`)의 실적은 그 달 납입액(`savings_product_plan_service.deposits_total_for_month`)이다. 순자산 스냅샷 차이는 쓰지 않는다 — 스냅샷은 매월 1일에 찍혀 한 달 밀리고 평가액 변동도 섞인다. 인사이트는 끝난 달에만 낸다(달 초에는 납입 전이라 "0원뿐" 경고가 된다).

## 계획 원본은 연간계획 하나 (annual_plan_service ↔ cashflow_plan_service)

현금흐름 계획(수입/고정/변동/비정기)의 원본은 `AnnualPlanItem` + `AnnualPlanItemMonthlyTarget` 하나뿐이다(구 월간 테이블 `CashflowPlanItem`은 삭제됨). 저축·투자는 이 모델이 아니라 `SavingsProduct` + `SavingsProductAnnualPlan`이 원본이다.

- `cashflow_plan_service`는 연간계획을 **한 달 단면으로 읽고 쓰는** 얇은 서비스다. `list_items(db, ym)`은 그 달 target이 있는 항목을 `MonthPlanItem`(id = `AnnualPlanItem.id`)으로 준다. `upsert_item`은 항목 정보는 모든 달 공통으로, 금액은 **그 달 target만** 바꾼다(`annual_plan_service.set_month_target`, 기간 밖이면 start/end_month 확장). `delete_month`는 그 달 target만 지우고 마지막 달이면 항목째 삭제.
- 할부(`split_item_into_months`)는 남은 달에 target을 나눈 항목 **하나**다. 회차는 등록 시 고정한 `installment_start_month` 기준(`installment_no_for(ym)`) — `start_month`는 달 삭제/추가로 움직이므로 회차 기준이 아니다. 해를 넘기면 `InvalidInputError`(화면 경로 `split_item_for_rest_of_year`는 그 해 남은 달만 넘기므로 직접 호출에 대한 방어).
- 반복거래 연동(`recurring_expense_id`) 항목은 금액·카테고리가 반복거래 값으로 read-through된다(`AnnualPlanItem.amount_for`/`effective_category*`). **SQL 집계는 이 파이썬 프로퍼티를 거치지 않으므로** `plan_targets.EFFECTIVE_TARGET_AMOUNT`/`EFFECTIVE_CATEGORY_ID`와 `plan_targets.join_recurring(query)`를 반드시 함께 쓴다(`budget_service.get_budgets_for_month`, `annual_plan_service._section_monthly_targets`/`category_budgets_for_year`).
- 항목 저장(이번 달·연간·할부)은 `annual_plan_service.validate_item_references`로 소유자(`user_service.validate_owner` — 없는 사용자 400, 제거된 배우자는 새로 지정할 때만 400)·카테고리(없음·섹션과 수입/지출 구분 불일치·저축 카테고리 400 — 저축은 저축·투자 상품 계획이 원본이고 지출 실적에서 빠지므로 예산 행(`budget_service.build_category_rows`)에도 없다)를 먼저 본다. 계좌·저축상품·대출의 `owner_user_id`도 같은 `validate_owner`.
- 반복거래 연동(`link_recurring`)은 매달 한 번(`frequency="monthly"`, 지정일 0~1개)·같은 구분만 — 연동 금액은 1회 금액 read-through라 매주·매년·한 달 여러 번은 금액이 틀린다(`RecurringNotLinkableError` 400). 새해 마법사 `seed_year`의 반복거래 경로가 같은 기준으로 연동 여부를 가른다. 이 경로는 반복거래의 시작일·종료일 밖 달을 채우지 않는다.
- 할부 항목은 복사하지 않는다(`copy_from_previous_month`, `seed_year(previous_year)`) — 정해진 회차가 끝나면 끝이다.
- `copy_from_previous_month` 중복 판정은 `_budget_line_key`(카테고리 항목은 `(section, category_id)`, 자유 텍스트는 `(section, name)`). 1월로 복사할 때는 올해의 같은 항목(`_item_key`)을 찾거나 새로 만든다.

### plan_targets.py 공용 헬퍼

"부모 엔티티 + 월별 target 테이블" 도메인(`AnnualPlanItem`/`SavingsProductAnnualPlan`/`FinancialGoal`)이 공유한다. 도메인별 CRUD 골격은 억지로 통합하지 않고 동일한 조각만 뽑았다. 새 도메인도 먼저 이것들을 재사용할 수 있는지 본다.
- `apply_monthly_targets(parent, monthly_targets, target_cls)`: year_month로 매칭해 갱신/생성, 빠진 월은 delete-orphan. 기존 행을 재사용하므로 `achieved_amount` 같은 다른 컬럼은 보존된다.
- `elapsed_months(year, today)`: 그 해 몇 월까지 실적을 집계할 수 있는지.
- `budget_status(section, pct)`(income일 때만 invert) / `savings_status(pct)`(항상 invert): `utils/plan_status.status_from_pct` 래퍼.

## 목표 달성·보관 (achieved_on / archived_at)

- `achieved_on`: 진행금액이 목표금액에 처음 닿은 날. `goal_service.record_achievement`가 채우고(커밋은 호출자), 진행금액이 내려가도 지우지 않는다. 부르는 곳은 마일스톤 확인(`notification_service._celebrate_goal_milestone` — 저장 직후·20:00 안전망) 하나이고, 알림 켜짐과 무관하게 기록한다.
- `archived_at`: `goal_service.archive_goal`(goal/challenge만 — 순자산·통합은 `GoalNotArchivableError` 409). `release_funding`이면 진행금액을 `manual_current_amount`로 얼리고 자금원 연결을 지운다(상품 하나는 목표 하나에만이라 다음 목표에 쓰려면 풀어야 한다) — 보관+미연동 목표의 진행금액은 이 얼린 값(`current_amount_from_breakdown`). 해제(`unarchive_goal`)는 연결을 되살리지 않는다.
- 보관한 목표는 마일스톤 축하에서 빠지고, 달성·보관한 목표는 저축 페이스 폴백(`savings_coaching_service.goals_monthly_total`)에서 빠진다.

## 순자산 목표 (FinancialGoal.kind="net_worth")

부부 자산증식 목표. 가구당 하나(`goal_service.NetWorthGoalExistsError` → 409). 진행금액은 `net_worth_service.compute_current`의 순자산(`exclude_real_estate`면 부동산 상품 잔액 − 짝 담보대출 = `real_estate_service.real_estate_net`을 뺀다 — growlio 투자자산 기준. 짝은 `growlio_account_id`가 같은 대출뿐이라 손으로 만든 담보대출은 남는다. 부동산 상품을 비활성화하면 짝 대출도 함께 비활성화되고(`savings_product_service.deactivate_product` — 상품 연동을 지우기 전에), 다시 가져오면 같은 대출이 되살아난다. 다른 kind는 항상 False), 월 계획액은 모든 저축·투자 상품의 그 달 계획 합(`goal_progress_service.planned_monthly_for_goal`)이라 자금원 연동·월별 목표·수동 진행금액은 생성/수정 시 버린다. 새 kind 분기는 `goal_progress_service`의 `compute_current_amount`/`to_out`/`planned_monthly_for_goal` 세 곳을 함께 본다.

**자금원 부동산 차단**: 부동산 상품과 그 짝 담보대출(`real_estate_service.mortgage_loan_ids`)은 어떤 목표의 자금원으로도 연동할 수 없다(`goal_service.RealEstateFundingSourceError` 400 — 시세는 "모으는 돈"이 아니다). 기존 연동은 마이그레이션 `f1b3d5a7c9e2`가 지웠다.

## 부부 통합 목표 (FinancialGoal.kind="combined")

장기 목표(`kind="goal"`만)와 부부 각자의 growlio 투자목표(`GrowlioGoalSnapshot`)를 하나로 묶은 목표. 가구당 하나(`goal_service.CombinedGoalExistsError` → 409), 구성은 `CombinedGoalMember`(목표 id 또는 사용자 id 중 하나, 최소 하나 — 없거나 잘못되면 `InvalidCombinedMemberError` 400). 순자산 목표는 구성에 넣지 않는다(가구 전체 자산이라 전부 겹친다).
- **목표금액은 저장값**: 구성 목표 목표금액 + 합산되는 growlio 목표금액의 합을 `required_amount`에 재계산해 둔다(`combined_goal_service.recompute_required`) — 마일스톤 알림·메일이 `goal.required_amount`를 그대로 읽기 때문. 부르는 곳: 목표 생성·수정·삭제(`goal_service`, 모든 목표 수정 뒤), growlio 값 갱신(`refresh_own`). 삭제되는 구성 목표는 `detach_member_goal`로 먼저 뺀다(DB CASCADE만 믿으면 세션의 구성 컬렉션이 커밋 전까지 낡음).
- **현재금액·월 계획은 읽을 때 계산**(`goal_progress_service._combined_parts`): 구성 목표 현재금액 합 + growlio 투자자산(부동산 제외) 합 − **겹침**. 겹침 = 구성 목표 자금원 중 `growlio_account_id`가 있는 부동산 아닌 저축·투자 상품·계좌로, 소유자의 growlio 값이 합산되는 것(그 잔액은 growlio 투자자산에 이미 있다). 월 계획 = 구성 목표 월 계획 + growlio 월 적립액 − 겹친 상품 월 계획. 응답 `combined_members`·`overlap_amount`.
- growlio 값이 저장 전이거나 growlio에 목표가 없으면(`is_configured` false) 그 구성은 합계에서 빠지고 금액 None. 구버전 growlio(투자자산 없음)는 목표금액만 들어간다. 제거된 배우자는 `active_snapshots`에서 빠진다.

## growlio 연동 (growlio_client.py)

- 예외(`GrowlioNotConfiguredError`/`GrowlioRequestError`/`GrowlioSyncError`)는 `growlio_client.py`에만 정의한다. `app/errors.py` 베이스를 상속해 전역 핸들러가 501/502/409로 매핑하므로 라우터에서 catch하지 않는다.
- 가져오기·동기화 로직은 공용 헬퍼를 재사용한다: `already_linked_growlio_ids(db, model)`(중복 가져오기 방지 — 루프 안에서도 방금 만든 id를 더해 요청 안 중복을 거른다), `commit_growlio_links(db)`(연결을 만든·바꾼 커밋 — 계좌·저축상품·대출의 활성 연결 유니크 인덱스 `uq_*_active_growlio_account_id` 위반을 409로; 동시 가져오기는 사전 검사를 둘 다 통과한다), `to_decimal_krw(raw)`, `find_by_growlio_id(items, id)`. 도메인마다 다른 가져오기 루프 본문은 통합하지 않는다.
- best-effort 보조값(대시보드 미연동 자산 위젯, 목표 상세의 연동 계좌 실적·직접 입금)은 `GrowlioRequestError`와 함께 `growlio_client.MALFORMED_RESPONSE_ERRORS`(키 누락·None·숫자 아님)도 흡수하고, 파싱·계산까지 try 안에서 끝낸다. 응답 모델이 요구하는 칸은 서비스에서 골라 형 변환해 넘긴다 — 원본 dict를 그대로 넘기면 형태가 다를 때 응답 직렬화에서 500이 난다.
- 받아 쓰는 값: 계좌 평가액·원금(`fetch_account_balances` — 투자 상품은 `invested_amount_krw`를 `principal_amount`로, 원금 없는 응답이면 기존 유지), 부동산 시세·대출(`fetch_real_estate_items`), 투자목표 설정(`fetch_investment_goal`, 목표 폼 프리필), 수익률 KPI(`fetch_performance`)·목표 달성 가능성(`fetch_goal_feasibility`) — 뒤 둘은 `goal_service.fetch_growlio_insight`가 묶는다. 목표에 growlio 계좌가 연동돼 있으면 `fetch_account_performance`(그 계좌들만의 XIRR → `eta_with_actual_return_year_month`)와 `fetch_net_deposits`(증권사에서 growlio로 직접 들어온 월 순입금, nestlio push 분 제외, 최근 6개월)도 더한다 — 둘 다 best-effort라 구버전 growlio(404)면 그 필드만 비운다. 복리 ETA(`goal_progress_service.compute_eta_with_return`)는 growlio 없이 nestlio가 계산한다.
- **전체 동기화(`sync_all_*`)**: `account_service.sync_all_accounts`/`savings_product_growlio_service.sync_all_from_growlio`/`real_estate_service.sync_all_from_growlio` 공통 규칙 — growlio 목록은 **1회만** 조회해 매칭하고, 매칭 실패(배우자 소유 등)는 전체를 중단하지 않고 `{id, name, reason}`을 `failed`에 담는다. 반환은 `tuple[int, list[dict]]`. 새 리소스 타입도 이 시그니처를 따른다.
- **입출금 반영 아웃박스(`growlio_push_service`, `GrowlioPushQueue`)**: 저축·투자 거래 저장/수정/삭제의 growlio 반영은 큐 행을 **거래와 같은 커밋으로** 세션에 올리고(`stage` — 따로 커밋하면 그 사이 실패 시 반영이 영영 빠진다) 커밋 뒤 바로 보내 본다(`send_staged`). 실패·토큰 없음이면 남겨 두고, `GET /dashboard/bootstrap`·`GET /net-worth` 응답 후 `flush_pending`이 호출자·공동 소유 행을 재전송한다(잔액 새로고침보다 **먼저** 등록 — BackgroundTasks는 등록 순. 두 작업 등록은 `net_worth_service.schedule_background_refresh` 한 곳에서만 한다). growlio에 `external_ref="nestlio:q{id}"`로 보내 growlio가 중복 기록을 막으므로 재전송이 안전하다. 행은 거래·상품과 FK로 묶지 않는다(삭제돼도 반영할 동작은 남아야 함). 실패는 `_classify`로 가른다 — OFFLINE(접속 실패·401·408·429·미설정: 세지 않고 재전송을 멈춤), 5xx(`server_errors` +1, 그 행만 건너뜀, `MAX_SERVER_ERRORS`에서 포기), 그 밖의 4xx(`attempts` +1, `MAX_ATTEMPTS`에서 포기). 행 하나가 큐 전체를 막지 않게 OFFLINE만 멈춘다. growlio 계좌는 한 사람 것이라 **공동 상품 행의 첫 403/404는 그 사용자만의 거부**(`denied_user_id`, 그 사용자의 재전송에서 빠짐)로 보고, 다른 사용자도 거부해야 `attempts`를 올린다. 배우자 소유 상품 행은 호출자 토큰으로 보내지 않는다(`send_staged(caller_id=)`). 행은 `FOR UPDATE SKIP LOCKED`로 하나씩 잡아 보낸다(`_claim`) — external_ref를 모르는 구버전 growlio에 같은 행을 동시에 두 번 보내지 않게. push 응답 본문은 쓰지 않으므로 2xx 빈 본문도 성공(`_request(body_required=False)`). 출금 행(`stage(..., "WITHDRAWAL", transaction_id=)`)은 그 거래의 마지막 큐 행이 입금이면 **그 입금을 보낸 계좌**로 간다(그 사이 재연결·연동 해제와 무관) — 큐 기록이 없는 입금(아웃박스 이전 직접 전송분)만 지금 연동된 계좌 기준. 포기한 행은 `last_error`와 함께 `list_failed`에 뜨고 `retry`가 결과를 본 뒤에만 카운터를 바꾼다.
- **기회주의적 갱신(`net_worth_service.refresh_stale_growlio_links`)**: 스케줄러엔 사용자 JWT가 없어 예약 동기화가 불가능하므로, `auto_sync_enabled`이고 `STALE_GROWLIO_LINK_AFTER`(12h)보다 오래된 SavingsProduct/Loan 연동(호출자·공동 소유만)이 있으면 `GET /net-worth`·`GET /dashboard/bootstrap` 응답 후 `BackgroundTasks`로 `sync_all_from_growlio(auto_sync_only=True, owner_user_id=호출자)`를 돌린다. 자체 `SessionLocal()`을 열고 절대 raise하지 않는다. **은행 계좌(`sync_all_accounts`)는 돌리지 않는다** — `initial_balance`를 역산 재기준하므로 수동 동기화 전용이다(`models/account.py` 주석).
- **growlio 목표 스냅샷(`growlio_goal_snapshot_service`, `GrowlioGoalSnapshot`)**: 부부 통합 목표가 합산할 각자의 growlio 투자목표(목표금액·부동산 제외 투자자산·월 적립액·입금/배당/수익률)의 마지막 값, 사용자당 한 행. 배우자 JWT가 없어 각자 화면을 열 때 본인 값만 저장한다 — `schedule_background_refresh`의 세 번째 작업 `refresh_if_stale`(통합 목표가 있고 12h 넘었을 때만, 자체 세션, raise 안 함)과 수동 `POST /financial-goals/growlio-snapshot/refresh`(`refresh_own`, 실패는 501/502로 올리고 기존 값 유지). growlio float는 저장 범위로 자르고 NaN은 None. 조회는 `combined_goal_service.active_snapshots`(제거된 사용자 제외). `net_worth_service`가 이 모듈을 부르므로 반대 방향 import 금지(stale 기준 상수도 따로 둔다).
