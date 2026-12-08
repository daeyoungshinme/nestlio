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

## 모듈 분할 지도

큰 서비스는 책임별로 나뉘어 있다. 의존 방향을 거꾸로 만들면 순환 import가 생긴다.

| 묶음 | 모듈과 책임 | 주의 |
|---|---|---|
| 거래 | `transaction_service`(CRUD, 결제카드 → 계좌·결제수단 `apply_card`, growlio push) · `transaction_validation`(입력 규칙 말단 모듈 — 유형·카테고리 구분 일치 `validate_category_kind`, 저축상품 연결 `validate_savings_link`/`savings_link_allowed`, 지출 묶음 연결 `validate_project_item`/`project_item_allowed`; 거래·반복거래·휴지통·CSV 가져오기·일괄 묶기 공유, 거래 행 잠금 `lock_transactions`) · `transaction_refund_service`(환불 기록·한도 — [transactions.md](../../.claude/rules/transactions.md)) · `card_service`(결제카드 CRUD, 지난 거래에 결제계좌 채우기 `update_card(apply_to_unlinked=)`) · `transaction_trash_service`(지운 거래 스냅샷·목록·복원·정리 — transactions.md) · `transaction_report_service`(한 기간 집계·`period_snapshot`, 공용 쿼리 조각 — 가계부 목록·합계 필터 `list_filter_conditions`: 목록과 그 아래 합계가 같은 집합을 보게 새 필터는 여기에만 더한다) · `transaction_trend_service`(여러 달 시계열·평균, 범위 1회 조회 후 달별 버킷팅) · `transaction_import_service`(CSV import·export — 칸 해석은 `transaction_import_parsing`, 카테고리 추론은 `transaction_import_inference`로 나뉨) | 아래 "누가 기록했나 vs 누가 썼나" 참고 |
| 지출 묶음 | `expense_project_service`(결혼 준비처럼 여러 달에 걸친 지출 묶음 `ExpenseProject` + 항목 `ExpenseProjectItem` — CRUD·보관, 항목별·사람별(owner) 합계 — 건수는 환불 제외, 환불만 묶인 항목도 `has_transactions`(삭제 가드와 같은 기준), 일괄 묶기 `assign_transactions` — 원 거래의 환불도 따라간다) | 카테고리·월 집계와 무관한 축이다(묶어도 월 합계는 그대로). 거래는 항목만 가리키고(`expense_project_item_id`) 총예산은 항목 예산 합. 연결은 저축 아닌 지출만, 보관한 묶음엔 새로 연결 불가(`transaction_validation.validate_project_item` — 생성·수정·일괄·되돌리기 공유). 거래가 있는 항목·묶음 삭제는 409. 거래 PUT에서 이 칸을 생략하면 기존 연결 유지(라우터가 `model_fields_set`으로 판단) |
| 태그 | `tag_service`(거래 태그 — 이름 정리 `normalize_name`(앞뒤 공백·앞의 `#` 제거, 쉼표는 공백으로 — 화면·CSV가 쉼표로 태그를 나눈다, 같은 태그 판정은 대소문자 무시 `name_key`), 저장할 때 만들기 `resolve_tags`(따로 만드는 API 없음, 동시 생성은 savepoint로 다시 읽음), 목록·사용 건수(거래 — 환불 제외, 반복거래 — 끈 것 포함)·기간 태그별 합 `summary`(지출 순액 — 환불 차감·저축 제외, 저축·수입·건수; 한 거래에 태그가 여럿이면 각 태그에 모두 더한다)·이름 바꾸기(다른 태그와 같은 이름이면 409 — 합치기로)·합치기·삭제(거래는 그대로) — 합치기·삭제는 연결 표 `_LINK_TABLES`(거래·반복거래) 모두에; 어디에도 안 붙은 태그는 `purge_unused`가 다음 날 지운다 — 지운 거래를 되살리면 이름으로 다시 만든다). 가계부 태그 필터는 `list_filter_conditions(tag_id=)`, 검색어는 태그 이름에도 걸린다(`search_condition`, EXISTS) | 모델만 import하는 말단(거래·환불·휴지통이 부른다). 연결 표 `transaction_tags`·`recurring_expense_tags`는 복합 PK라 백업 복원의 시퀀스 재설정 대상이 아니다. 거래 PUT에서 `tags`를 생략하면 기존 태그 유지(`None`이면 그대로, `[]`이면 모두 뗌). 관계는 `selectin`(joined면 행이 곱해지고 잠금 조회에 끼어든다) |
| 일정 | `event_service`(CRUD, 반복 전개 `occurrences_in_range`, 완료는 단건 `Event.completed_at`·반복 `EventOccurrenceCompletion` 회차별) · `event_reminder_service`(리마인더, 배우자 알림) | `event_service`는 알림을 모른다 — 생성·수정·삭제 뒤 배우자 알림(알림함 `event_change` + 메일, `event_reminder` 토글을 함께 씀)은 라우터가 `notify_other_spouse_best_effort`로 부른다 |
| 할일 | `todo_service`(CRUD, 완료 토글, 반복 다음 회차 생성) · `todo_notification_service`(알림함·메일) | `todo_service`는 알림을 모른다 — 일정과 같이 라우터가 부른다. 반복은 회차마다 행이 하나(`previous_todo_id`로 연결)이고, 완료 전환은 조건부 UPDATE라 동시 체크에도 다음 회차가 하나만 생긴다. "각자 완료"(`each_completes`, 공동 할일만)는 사람별 체크 `TodoCompletion`을 쌓고 활성 사용자 전원이 체크하면 완료(할일 행을 `FOR UPDATE`로 잠가 마지막 체크 경합 방지). 배우자를 제거하면 `user_service.remove_user`가 `complete_satisfied_each_todos`로 남은 사람이 이미 체크한 할일을 완료한다. `set_completed`는 `CompleteOutcome`(`partial`이면 라우터가 `notify_own_part_done`)을 돌려준다. `priority`(urgent/high/normal/low, 기본 normal)는 저장·다음 회차 복사만 하고 정렬은 프론트(`sortOpenTodos`)가 한다 |
| 저축상품 | `savings_product_service`(CRUD, `list_products`, `get_emergency_fund_balance`, 잔액 증감은 DB 원자 UPDATE `adjust_balance`, growlio 계좌 하나는 활성 상품 하나에만 연결 `growlio_client.GrowlioAccountAlreadyLinkedError` 409) · `savings_product_plan_service`(연간계획·실적, `PLAN_PRODUCT_TYPES`) · `savings_product_growlio_service`(growlio 동기화) · `growlio_push_service`(저축·투자 입출금의 growlio 반영 아웃박스 — 거래와 같은 커밋으로 `stage`, 커밋 뒤 전송·재전송, 상세 [growlio.md](../../.claude/rules/growlio.md)) | 상품 목록은 항상 `list_products(db)` 재사용 |
| 목표 | `goal_service`(CRUD, 챌린지 상태 동기화, 자금원 연동, growlio 조회) · `goal_progress_service`(진행률·ETA·`to_out`, 커밋 없음. 목표 여러 개는 `list_out`/`current_amounts`로 — 목표마다 `to_out`/`compute_current_amount`를 돌리면 N+1) · `combined_goal_service`(통합 목표 구성·목표금액 재계산, 모델만 import하는 말단) · `growlio_goal_snapshot_service`(growlio 목표 저장값) | `goal_service` → `goal_progress_service` 단방향. `combined_goal_service`는 서비스를 import하지 않는다(목표·스냅샷 서비스 양쪽이 부른다) |
| 알림 | `notification_service`(발송·판정) · `notification_inbox_service`(목록·읽음·반응·목표 응원) · `notification_log_service`(dedup·사건 기록) · `notification_settings_service`(알림 종류별 켜짐·수신자) · `gmail_service`(Gmail API 발송 `send_email`) · `google_auth`(OAuth 토큰 — Postgres 저장·자동 갱신, 연결 여부 `is_connected`, 자체 `SessionLocal`) | 앞 둘은 서로 import하지 않음. 메일은 `notification_service.send_email_best_effort`로만 보낸다(`gmail_service`를 직접 부르지 않는다) |
| 용돈 | `allowance_service`(사람별 월 용돈액 — `user_settings` 키 `allowance:<user id>`, 설정 화면 목록 `list_allowances`, 실적 = 그 사람이 쓴(owner) 변동·비정기 지출(`transaction_report_service.expense_by_owner`), 공통·고정비·저축 제외, 상태는 가구 예산 임계값) | 용돈 알림은 `notification_service.check_allowance_alert`(거래 저장 후, 인앱만, `threshold_alert` 토글 공유, 키 `YYYY-MM:w|c:<id 8자>`) |
| 연말정산 카드 공제 | `card_deduction_service`(순수 계산 `estimate` + 집계 `build` — 사람 축은 쓴 사람이 아니라 **카드 명의자** `Card.owner_user_id`, 카드 없는 거래만 owner; 현금·이체는 예상액에서 제외; 총급여·자녀 수는 `user_settings` 키 `card_deduction_salary:`/`card_deduction_children:<user id>`) | 귀속연도별 세법 표·출처·제외 카테고리 이름은 `app/constants/card_deduction.py`. **표에 없는 해는 "기준 미등록"** — 해마다 법 본문을 확인하고 한 줄 추가한다 |
| 계획 | `annual_plan_service`(연간계획 — 계획 원본, 화면 `plan_view`) · `cashflow_plan_service`(이번 달 계획 화면 — 연간계획의 한 달 단면을 읽고 씀, 할부 `split_item_for_rest_of_year`) · `budget_service`(카테고리 예산 행 — 예산 경고·코칭·알림이 보는 값) · `plan_targets`("부모 + 월별 target" 공용 조각, `join_recurring`) · `dashboard_service`(화면 응답 조립 — 홈·bootstrap·회고·연간 리포트, DB 쓰기 없음) | `cashflow_plan_service` → `annual_plan_service` → `budget_service` → `plan_targets` 단방향. 상세 [planning.md](../../.claude/rules/planning.md) |
| 보험 | `insurance_service`(계약 CRUD) · `insurance_review_service`(계약 점검 — 순수 규칙 + `build_insurance_review`, 해지 권고 안 함: 보장을 보는 규칙은 납입 끝난 계약 포함, 보험료·절감·소계는 납입 중인 계약만) · `insurance_target_service`(정액 보장별 적정 가입금액 기준, 가구 설정이 우선) | `insurance_review_service` → `insurance_service`·`insurance_target_service`·`spending_review_service`. 보험료 카테고리는 소비 점검 규칙에서 모두 빠지므로 `dashboard_service.build_savings_review`가 두 총액을 그냥 더한다 |
| growlio 호출 | `growlio_client`(growlio 자산 조회·입출금 API — 사용자 JWT를 그대로 전달, `GROWLIO_API_BASE_URL`이 비면 꺼짐, 공용 예외) | 서비스를 import하지 않는 말단(계좌·저축상품·부동산·목표·순자산·아웃박스가 부른다). 상세 [growlio.md](../../.claude/rules/growlio.md) |
| 이번 달 남은 돈 | `month_outlook_service`(순수 계산 `compute` + `build` — 계획과 남은 반복거래는 같은 돈일 때가 많아 더하지 않고 **큰 쪽**만 뺀다, 남은 회차는 `recurring_service.pending_occurrences`) | 저축 계획을 채운 금액 = 저축 거래 전체 − 계획 밖 상품(비상금·부동산) 납입 |
| 통장 구성 | `account_structure_service`(순수 계산 `compute` + `build` — 계좌 용도(`Account.role`)로 추천 구성 칸 점검 `slots`, 그 달 계획(고정비·변동·비정기·저축)에서 공동 수입을 뺀 공동 몫을 각자 수입 비율로 나눈 배분표; 수입 근거는 사람별 수입 계획 → 직전 3개월 실제 수입 평균 → 똑같이, 용돈은 계획과 별개로 각자 수입에서 뺀다) | 안내 전용, DB 쓰기 없음(계좌 간 이체 거래는 없다). 반올림 차액은 수입이 큰 쪽이 맡아 합계가 정확히 맞는다 |
| 기타 리소스 | `account_service`(계좌 CRUD — 용도 `role`(`app/constants/account_roles.py`, 월급·용돈 통장은 소유자 필수, PUT에서 생략하면 유지)·잔액 `current_balance`/`balances_for` = 초기 잔액에 그 계좌 거래를 더하고 뺀 값, growlio 가져오기·동기화 — 동기화는 `initial_balance` 재기준이라 수동 전용) · `real_estate_service`(부동산 = 저축상품 `real_estate` 유형 + growlio에서 함께 가져온 짝 담보대출 `mortgage_loan_ids`, 순액 `real_estate_net`, growlio 가져오기·동기화 — [growlio.md](../../.claude/rules/growlio.md)) · `category_service`(카테고리 CRUD·비활성화 — 쓰는 중이거나 저축인 카테고리의 수입↔지출 변경은 `CategoryKindInUseError` 409) · `loan_service`(대출 CRUD·비활성화) · `couple_photo_service`(부부 사진 — Supabase Storage, 유무는 `user_settings.couple_photo_version`) · `recurring_service`(반복거래 CRUD·자동 생성 — 계좌·카드·쓴 사람·결제수단·태그도 생성 거래로 넘긴다(태그는 PUT에서 생략·null이면 유지), 회차 건너뛰기 `skip_next`(화면이 본 회차가 다음 기한일 때만, 아니면 409), 캘린더 회차 `occurrences_in_range`(다음 기한부터 범위 안 모든 회차 — 일정 응답 `recurring_occurrences`), [transactions.md](../../.claude/rules/transactions.md)) · `net_worth_service`(순자산·월 스냅샷, growlio 기회주의적 갱신 등록) | `loan_service` 테스트는 `test_financial_plan_services.py`(tests/CLAUDE.md) |
| 가구·설정 | `user_service`(구성원·정원·자동 미러링·소프트 삭제) · `invite_service`(배우자 초대·수락) · `user_setting_service`(가구 공유 설정 키-값, `get_overrides`/`set_overrides`) · `settings_service`(설정 화면 응답 조립 `build_settings_out`) · `job_run_service`(예약 작업 실행 기록·멈춤 판정 — 자체 세션, raise 안 함, [app/scheduler/CLAUDE.md](../scheduler/CLAUDE.md)) | `user_setting_service`는 다른 설정 서비스가 공유하는 말단 |
| 메일 문구 | `email_templates`(알림 메일 제목·본문 문자열, 사용자 입력 이스케이프 `_esc`) | 발송은 `notification_service.send_email_best_effort` |
| 오류 기록 | `error_event_service`(처리 안 된 500·실패한 예약 작업 — 자체 세션·raise 안 함, `source`+예외 종류 fingerprint 한 행에 횟수, 90일 지난 행은 기록 때 지움, 그날 처음이면 알림함 `app_error`(dedup 키 날짜) + 메일 문구 `ErrorNotice`, 메일은 `send_notice_best_effort`) | 부르는 곳은 전역 예외 핸들러(응답 뒤 BackgroundTask로 메일)와 `runner.run`뿐. 시크릿이 아니라 백업에 포함된다 |
| 데이터 안전 | `backup_service`(가구 전체 JSON 내보내기 `export_household` — `household` 메타데이터 순회라 새 테이블도 자동 포함, 토큰·전송 큐(`EXCLUDED_TABLES`)·초대 토큰 칸 제외; 주간 백업 `upload_weekly_backup` → Storage `backups/`, 다시 받아 내용 확인, 최근 8개; 형식 2부터 `alembic_revision`·`row_counts`) · `backup_restore_service`(빈 DB에 되살리기 `restore_household` — 리비전 일치·대상 비어 있음 확인, 칸 타입대로 값 복원, 자기참조 FK는 나중에 채움, Postgres 시퀀스 재설정; CLI `scripts/restore_backup.py`, 절차 [deploy.md](../../.claude/rules/deploy.md)) · `storage_client`(Supabase Storage REST 조각 — 사진·백업 공용, 예외 변환은 호출자) | 새 시크릿 테이블·칸을 만들면 `EXCLUDED_TABLES`/`EXCLUDED_COLUMNS`에 넣는다(뺀 칸이 NOT NULL이면 `backup_restore_service.EXCLUDED_COLUMN_FILLERS`에 채울 값도) |
| 코칭 | `coaching_engine`(규칙 기반 `Insight`, `compute_insights`) · `savings_coaching_service`(여유자금 배분, 비상금, 저축 페이스·연속 달성) · `spending_review_service`(절감 점검: 규칙별 월 절감 추정 `SavingOpportunity`, 중복 합산 방지 `merge_opportunities`) | `coaching_engine` → `savings_coaching_service`·`account_structure_service` 단방향(통장 구성 인사이트). `spending_review_service` → `coaching_engine`(벤치마크 임계값) 단방향. 보험 점검은 위 "보험" 행 |

- **요청 단위 캐시**(`request_cache`, 말단): 화면 응답 조립 함수(`dashboard_service.build`·`build_retrospective`·`bootstrap`)에 `@request_cache.scoped`를 붙이면 그 안에서 `@request_cache.memoized` 함수(`savings_product_service.list_products`, `account_service.list_accounts`, `user_service.all_users`(→ `list_users`), 저축 계획의 연도 목표·달별 납입, 가구 설정 전체 `user_setting_service._all_shared_settings`)는 같은 인자로 한 번만 조회한다. 범위 밖(저장·예약 잡)은 그대로 매번 읽는다. 범위는 **읽기만 하는** 조립 함수에만 열고, 범위 안에서 저장하는 경로는 `request_cache.clear()`를 부른다(가구 설정 저장은 이미 부름). 홈 쿼리 수 상한은 `tests/test_query_budget.py`.
- **저축 분류는 카테고리 기준**: 저축상품이 연결됐거나 **저축 카테고리**(`Category.is_savings`)인 거래는 지출이 아니라 저축이다(`transaction_report_service.is_savings_transaction` — `period_expense_filters`는 이걸 빼고, 부부별 `savings_investment`는 이걸 더한다). 상품 없이 저축 카테고리로 들어온 거래(CSV 가져오기·예전 반복거래)도 같다 — 가계부 화면(`category.is_savings`)과 같은 기준. 상품별 납입 실적(`savings_product_plan_service._actuals_between`)만 상품 연결 거래를 센다. 반복거래도 저축상품을 연결할 수 있고(`RecurringExpense.savings_product_id`, `validate_savings_link` 공유) 자동 생성 거래에 그대로 넘겨 잔액·growlio 반영이 오른다.
- **누가 기록했나 vs 누가 썼나**: `Transaction.user_id`는 입력한 사람, `Transaction.owner_user_id`는 실제 소비 주체(공통 지출은 `NULL`)다. 배우자가 대신 입력하는 경우가 있어 "부부별 지출" 표시는 `*_by_owner` 계열 집계를 쓴다. 새 집계 함수는 어느 축이 필요한지 먼저 정한다. 반복거래로 만든 거래는 기록자 = 반복거래를 만든 사람(`created_by`), 쓴 사람 = 반복거래의 `owner_user_id`다.

## 주제별 상세 규칙

해당 파일을 열면 `.claude/rules/`의 문서가 자동으로 로드된다(`paths:`). 새 파일을 만들거나 다른 곳에서 그 주제를 건드리면 먼저 직접 읽는다. 동작을 바꾸면 그 문서를 고친다.

| 주제 | 문서 | 놓치면 깨지는 것 |
|---|---|---|
| CSV·결제카드·환불·되돌리기·거래 출처 | [transactions.md](../../.claude/rules/transactions.md) | 환불은 음수 지출 — 건수·평균·최댓값을 세면 음수 행 처리를 정한다 |
| 알림·메일·dedup | [notifications.md](../../.claude/rules/notifications.md) | 메일은 `notification_service.send_email_best_effort`로만, 중복은 `NotificationLog`로 막는다 |
| 코칭·절감 점검·가구 설정값 | [coaching.md](../../.claude/rules/coaching.md) | 예산 임계값은 `coaching_settings_service.budget_thresholds(db)` |
| 계획 | [planning.md](../../.claude/rules/planning.md) | 원본은 연간계획 하나, SQL 집계는 `plan_targets.join_recurring`과 함께 |
| 목표(보관·순자산·통합) | [goals.md](../../.claude/rules/goals.md) | 새 kind 분기는 `goal_progress_service` 세 곳 |
| growlio | [growlio.md](../../.claude/rules/growlio.md) | 입출금 반영은 아웃박스 `stage`를 거래와 같은 커밋으로 |
