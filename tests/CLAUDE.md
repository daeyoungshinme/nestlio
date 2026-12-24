# tests 컨벤션

## pytest 설정

- `pyproject.toml` `[tool.pytest.ini_options]`: `--strict-markers`(오타 마커 = 에러), `--durations=10`(느린 테스트 10개 출력), `filterwarnings = ["error", ...]`(deprecation 경고도 에러, 서드파티 알려진 경고만 화이트리스트). 커버리지는 리포트만 — `pytest --cov --cov-report=term --cov-report=html`(설정 `[tool.coverage.*]`, HTML은 `htmlcov/`, CI가 `backend-coverage` 아티팩트로 올린다). 게이트·`pytest-randomly`는 없다. 병렬은 `pytest-xdist`(`-n auto`, addopts에 넣지 않음 — 파일 하나만 돌릴 때 워커 기동이 더 느리다). 테스트끼리 상태를 나누지 않으므로(테스트마다 새 DB 엔진) 실행 순서·워커에 기대는 테스트를 만들지 않는다.
- `conftest.py`가 `sys.path`를 조작해 `app`을 임포트한다.
- `conftest.py`는 app을 import하기 전에 `NESTLIO_ENV_FILE=""`로 로컬 `.env`를 끈다 — 설정값은 `app/config.py` 기본값(셸 환경변수는 그대로 적용). 기대값은 기본값 기준으로 쓰고, 다른 값이 필요하면 `monkeypatch.setattr(settings, ...)`.

## DB 픽스처

- `db_session`: 테스트마다 새 in-memory SQLite 엔진(롤백 방식이 아니라 별도 엔진). `schema_translate_map={"household": None}`으로 스키마를 떼고, `poolclass=StaticPool`을 쓴다 — TestClient는 sync 라우터를 워커 스레드에서 돌리는데 기본 풀은 스레드마다 별도 연결(= 빈 DB)을 준다.
- `seeded_db`: spouse1 유저 1명 + 카테고리 4개(food/variable, rent/fixed, events/irregular, 수입 salary/fixed)를 시드하고 `{db, user, food, rent, events, salary}`를 반환. **대부분의 테스트가 이걸 쓴다.**
- 거래·챌린지는 `tests/factories.py`(`make_transaction`, `make_challenge`)로, 배우자 등 추가 사용자는 `make_user`로 만든다(파일마다 `partial(make_user, email=..., display_name=...)`로 이름만 붙인다) — 서비스 함수를 거치므로 검증·부수효과가 실제와 같다. `transaction_service.create_transaction`·`goal_service.create_goal`은 `db` 뒤 인자가 keyword-only라 직접 부를 때도 키워드로 넘긴다.
- `db_session`은 `PRAGMA foreign_keys=ON`으로 FK를 강제한다 — 없는 id를 넣으면 운영 Postgres처럼 IntegrityError가 난다. 소유자 등으로 쓸 사용자는 실제 행을 만든다.
- SQLite에선 `UUID` 타입명이 NUMERIC 친화도라 `123e4567…` 같은 hex를 실수로 바꿔 저장한다 — `conftest.py`가 SQLite DDL에서 `postgresql.UUID`를 `CHAR(32)`로 만든다(드물게 `UUID(inf)`로 셋업이 실패하던 플래키).
- SQLite는 `VARCHAR(n)` 길이를 강제하지 않으므로 `conftest.py`의 `before_insert`/`before_update` 리스너가 `String(n)` 초과를 `AssertionError`로 잡는다.
- SQLite는 `FOR UPDATE`를 무시하므로 `conftest.py`의 `before_execute` 리스너(`_guard_for_update_outer_join`)가 실행되는 모든 잠금 문장을 Postgres 방언으로 컴파일해 OUTER JOIN이 섞이면 실패시킨다 — `lazy="joined"` 관계가 있는 모델은 엔티티째가 아니라 `select(Model.id)...with_for_update()`로 잠근다(운영에서만 "FOR UPDATE cannot be applied to the nullable side of an outer join" 500).
- **자체 `SessionLocal()`을 여는 코드**(스케줄러 잡, `google_auth`, `refresh_stale_growlio_links` 같은 백그라운드 작업)는 `conftest.py`의 autouse 픽스처가 테스트 DB로 돌린다. 그런 모듈을 새로 만들면 그 픽스처에 추가한다 — 빠지면 로컬 `.env`의 **운영 DB에 붙는다**(TestClient는 `BackgroundTasks`까지 실행한다). 함수 안에서 `from app.database import SessionLocal`로 늦게 import하는 곳은 `app.database.SessionLocal` 패치로 잡힌다.

## 라우터/HTTP 테스트 (`tests/api/`)

- 홈 요청의 DB 쿼리 수 상한은 `tests/test_query_budget.py`(응답 `Server-Timing`으로 센다) — 홈 응답 조립을 바꿔 쿼리가 늘면 실패한다. 줄였으면 상한을 낮추고, 늘려야 하면 이유와 함께 올린다.
- `test_<router>_api.py`: 라우터 파일 1:1(예외: `categories`·`users`는 `test_categories_and_users_api.py` 하나, 거래 입력 상한·일괄 삭제 원자성은 `test_transactions_input_limits_api.py`). `client` 픽스처는 `app.dependency_overrides`로 `get_db` → `seeded_db` 세션, `get_current_user` → `seeded_db` 유저로 바꿔 "이미 인증된 요청"을 가정한다. 스키마 직렬화·상태 코드·404/409를 여기서 검증한다.
- JWKS 인증 체인 자체(헤더 파싱 → 토큰 검증 → 유저 조회/미러링, 401/403 경로)는 `tests/test_dependencies.py`에서만 본다 — `app.dependencies.verify_supabase_token`을 monkeypatch한다. 보안 헤더·GZip/CORS 미들웨어는 `tests/test_middleware.py`(작은 앱에 `register_middleware`를 등록해 본다).
- `tests/api/test_internal_jobs_api.py`는 `JOB_REGISTRY`를 스텁으로 바꿔 인증/라우팅만, 실제 잡 본문은 `test_scheduler_jobs.py`가 본다.

## 시간 결정론

- 테스트에서 `datetime.now()`/`date.today()`를 쓰지 않는다. `today=`가 선택 인자인 서비스(`coaching_engine.compute_insights`, 목표 마일스톤, `send_email_best_effort` 등)도 생략하지 않고 넘긴다 — 생략하면 내부 폴백이 실제 시계를 읽어 진행 중인 달에만 결과가 바뀐다. 서비스의 `today=`/`now=` 파라미터에 고정 날짜를 넘긴다([app/services/CLAUDE.md](../app/services/CLAUDE.md)). freezegun 등은 쓰지 않는다.
- 날짜 인자가 없는 엔드포인트(라우터가 `today_kst()`를 읽음 — 대시보드·보고서·목표 상세 등)는 `frozen_today` 픽스처(`conftest.py`, 2026-07-15 정오로 고정)를 받고 기대값도 그 날짜로 만든다. 테스트에서 `today_kst()`/`now_kst()`를 직접 부르면 월말·자정에 결과가 바뀐다. 예외는 시계 함수 자체를 검증하는 `test_dates.py`, 모델 `default=now_kst`가 KST로 찍히는지 보는 테스트(컬럼 default는 함수 객체를 잡고 있어 픽스처로 고정되지 않는다), google `Credentials.expired`가 실제 UTC 시계와 비교하는 `test_google_auth.py`(지금 기준 ±몇 시간이라 실행 시각과 무관)뿐이다.

## Mocking

- `unittest.mock.patch`만 쓴다(`pytest-mock`, `responses` 등 새 라이브러리를 들이지 않는다). Gmail 연결 여부는 모듈마다 `is_connected`를 patch하지 않고 `conftest.py`의 `gmail_connected`/`gmail_disconnected` 픽스처를 받는다(`is_connected`를 import한 모듈 전부를 함께 바꾼다 — 새 importer는 `_IS_CONNECTED_IMPORTERS`에 추가). 파라미터화로 연결 여부를 바꾸는 테스트만 직접 patch한다. 대상: Gmail 발송(`app.services.notification_service.gmail_service.send_email`), Google OAuth, growlio HTTP, Supabase Storage.

## 파일 조직

- 원칙은 서비스 모듈 1:1(`test_<module>.py`). 새 서비스 모듈을 만들면 전용 테스트 파일도 만든다.
- 예외 — 모듈을 분할하면서 테스트 파일은 나누지 않은 곳:
  - `test_transaction_service.py`: `transaction_service` + `transaction_report_service` + `transaction_trend_service` + `transaction_trash_service`(지운 거래 되돌리기) + `transaction_validation`(입력 규칙 — 구분 불일치는 `test_csv_import_validation.py`, 저축 연결은 `test_savings_classification.py`에도). 기존 테스트는 여기 그대로 두고, 여기서 단언하지 않던 분기는 전용 파일 `test_transaction_report_service.py`·`test_transaction_trash_service.py`·`test_transaction_import_service.py`에 더한다(환불 규칙은 `test_transaction_refund_service.py`)
  - `test_csv_and_accounts.py`: `transaction_import_service`·`transaction_import_parsing`·`transaction_import_inference`(CSV 가져오기·내보내기 — 추론 분기·폼 제안 `suggest_category`는 전용 `test_transaction_import_inference.py` — 계좌 매칭 때문에 계좌도 만든다) + 연간 집계(`transaction_trend_service`). 계좌 CRUD·growlio 동기화는 전용 `test_account_service.py`
  - `test_event_service.py`: `event_service` + `event_reminder_service`
  - `test_savings_product_service.py`: `savings_product_*` 세 모듈
  - `test_coaching_engine.py`: `coaching_engine` + `savings_coaching_service`
  - `test_todo_service.py`: `todo_service` + `todo_notification_service`
  - CSV 가져오기 입력 상한(행 수·업로드 크기 `PayloadTooLargeError`·저장 범위 `DataError`)은 `test_csv_and_accounts.py`와 별도로 `test_csv_import_validation.py`
  - 저축 분류(카테고리 기준 집계·반복거래 저축상품)는 `test_savings_classification.py`, growlio 연결 정합성(중복 연결·출금 계좌·비활성 참조)은 `test_growlio_link_integrity.py` — 여러 서비스에 걸친 규칙이라 규칙별 파일
  - `test_financial_plan_services.py`: `loan_service`(대출 CRUD·비활성화·소유자) + 목표·저축상품의 기본 CRUD 스모크 테스트(자세한 건 각 전용 파일)
- 라우터 쪽 예외: `/healthz`(`app/routers/health.py`)는 `tests/api/test_health_api.py`. `media`(`/media/couple-photo`)는 `tests/api/test_settings_api.py`가 부부 사진 설정과 함께 본다.
- 전용 파일이 없는 모듈을 "간접 커버"에 맡길 때 주의 — "간접 커버"는 경로가 실행된다는 뜻이지 분기가 단언된다는 뜻이 아니다 — 분기가 있는 함수는 간접 커버에만 맡기지 않고 직접 테스트를 붙인다(2026-10-07 `annual_plan_service.set_month_target`, `email_templates.build_*_summary_html`, `exception_handlers.register_exception_handlers`(`tests/test_exception_handlers.py`), `savings_coaching_service.savings_pace_history`에 추가).
