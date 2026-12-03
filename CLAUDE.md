# nestlio

> **사용자와의 대화는 전부 한국어** — 답변·결과 요약뿐 아니라 질문(AskUserQuestion의 질문·선택지 라벨·설명 포함), 계획 문서, 커밋 메시지·PR 본문까지. 코드 식별자·파일 경로·커맨드는 원문 그대로.
> **보내기 전 확인**: AskUserQuestion을 호출하기 직전 question·header·label·description을 한 번 훑어 영어 문장이 없는지 본다 — 계획 모드나 도구 스키마 예시가 영어여도 예외 없음(두 번 지적받음).

부부 전용 가계부 웹앱. UI 문구는 한국어. FastAPI JSON API(`/api/v1`) + React/TypeScript SPA(`frontend/`). growlio(자산관리 앱, `d:\project\growlio`)와 디자인 시스템·인증·Supabase 프로젝트·Postgres를 공유한다.

하위 문서 — 해당 디렉토리를 건드릴 때 먼저 읽는다:
- [app/services/CLAUDE.md](app/services/CLAUDE.md) — 서비스 계층 컨벤션, 모듈 분할, growlio 연동, 계획 데이터 모델
- [app/scheduler/CLAUDE.md](app/scheduler/CLAUDE.md) — 예약 작업(GitHub Actions 트리거)
- [tests/CLAUDE.md](tests/CLAUDE.md) — 픽스처, 시간 결정론, mocking 범위
- [frontend/CLAUDE.md](frontend/CLAUDE.md) — 프론트 구조, 라우트, 절대 규칙

## 기술 스택

- **백엔드**: FastAPI, 서버사이드 렌더링 없음. SQLAlchemy 2.0(`Mapped`/`mapped_column`, 동기 세션), Alembic(`migrations/`), pydantic-settings(`app/config.py`)
- **프론트엔드**: React + TypeScript + Vite + Tailwind. 반응형 웹만 지원(Capacitor·서비스워커 없음)
- **인증**: 프론트가 `@supabase/supabase-js`로 직접 로그인해 JWT를 받고, 백엔드는 `app/dependencies.py`에서 JWKS(`PyJWKClient`)로 서명만 검증한다. 백엔드엔 로그인 엔드포인트·세션 쿠키가 없다(`Authorization: Bearer`만)
- **예약 작업**: in-process 스케줄러가 아니라 Supabase pg_cron(`scripts/sql/setup_pg_cron.sql` — 필요할 때만 앱을 깨움)이, 예비로 GitHub Actions(`.github/workflows/scheduled-jobs.yml`)가 `POST /internal/jobs/tick`을 호출하고, 어떤 작업이 밀렸는지는 앱이 예정 시각과 마지막 성공으로 정한다(`app/scheduler/due.py` — GitHub cron은 몇 시간씩 밀린다). Render 무료 티어는 15분 미사용 시 슬립한다
- **외부 연동**: Gmail(알림 메일 발송만 — 구글 캘린더·시트 연동은 2026-10 제거), growlio 자산 API(`app/services/growlio_client.py` — 사용자 JWT를 그대로 전달, 별도 API 키 없음). growlio 연동은 **읽기전용이 아니다** — 저축/투자 거래 입력 시 growlio 계좌에 입출금을 쓰는 `push_transaction`이 있다(실패분은 `growlio_push_service` 아웃박스가 재전송)
- **배포**: `render.yaml`에 서비스 둘 — 백엔드 무료 웹서비스 `nestlio`(FastAPI, `/api`·`/media`·`/internal`·`/healthz`)와 정적 프론트 `nestlio-web`(`frontend/dist`, 잠들지 않음). 정적 사이트가 `/api/*`·`/media/*`를 백엔드로 rewrite해 같은 오리진으로 쓰고(CORS 불필요), 보안 헤더는 `app/middleware.SECURITY_HEADERS`와 같은 값을 static `headers`에 적는다(`tests/test_dev_tooling.py`가 대조). 백엔드도 여전히 `frontend/dist`를 서빙한다(전환기 롤백용 — 백엔드 URL로 접속해도 동작). 백엔드가 잠든 동안 프론트는 "서버를 깨우는 중" 배너(`utils/serverWaking.ts`)를 띄운다. 주소 설정: `APP_BASE_URL`(메일·초대 링크)과 Supabase Auth redirect 허용 목록은 **정적 프론트** 주소, 예약 워크플로 `APP_URL`과 `render.yaml` rewrite destination은 **백엔드** 주소. 백엔드의 SPA 서빙은 정적 프론트가 운영에서 2주 무장애면(2026-12-13 이후) 지운다 — 함께 걷어낼 것: `app/spa.py`와 `app/main.py`의 마운트·`tests/test_spa.py`, 백엔드 buildCommand의 npm 빌드와 롤백 주석(`render.yaml`), 백엔드 `VITE_*`(`tests/test_dev_tooling.py`의 키 대조도), `app/middleware.py`의 `/assets/` immutable 캐시와 `tests/test_middleware.py`의 그 테스트, `dev.sh run`/`dev.bat run`(백엔드 단일 프로세스 스냅샷 — 없애거나 `vite preview` + 백엔드로 바꾼다; 아래 커맨드 표·`README.md`도), `app/config.py`·`.env.example`의 "8899 = 배포 스냅샷" CORS 주석, 이 문단과 아래 "앱 조립"의 SPA 서빙 언급. 헬스 체크는 DB 왕복까지 하는 `GET /healthz`(`app/routers/health.py`, OpenAPI 밖). 디스크가 휘발성이라 부부 사진은 Supabase Storage, Google OAuth 토큰은 Postgres(`household.google_oauth_tokens`)에 저장한다

## 아키텍처 규칙

- 계층: `app/routers` → `app/services` → `app/models`. 라우터는 서비스 함수만 호출하고 모델을 직접 쿼리/수정하지 않는다. 앱 조립은 `app/main.py`(라우터 목록 `API_ROUTERS` — 순서 = OpenAPI 순서), 미들웨어 `app/middleware.py`, SPA 서빙 `app/spa.py`, 부부 사진 `/media/couple-photo`는 `app/routers/media.py`.
- 라우터: `Depends(get_current_user)`로 인증, `response_model=`로 응답 스키마 명시, DB 세션은 `Depends(get_db)`. 없는 리소스 404, 잘못된 상태 전이 409. 서비스의 도메인 예외(`app/errors.py` 상속)는 전역 핸들러(`app/exception_handlers.py`)가 상태코드로 바꾸므로 라우터에서 try/except로 다시 매핑하지 않는다.
- 설정: `app/config.py`의 모듈 전역 `settings` 하나를 import해서 쓴다. 코칭엔진 임계값(저축률·고정비 비율·예산 경고/위험 %·벤치마크 등)과 보험 적정 가입금액 기준도 여기가 기본값이고, 부부가 설정 화면에서 바꾼 값이 우선한다(`user_setting_service.get_overrides`).
- models: `app.database.Base` 상속, 모든 테이블은 `household` 스키마. 자주 조인되는 관계는 `lazy="joined"`.
- 날짜: 월/연 경계는 `app/utils/dates.py` 헬퍼(`month_bounds`, `year_bounds`, `shift_month`, `advance_due_date` 등)로만 계산한다. 현재 시각은 `now_kst()`/`today_kst()` — `datetime.now()`/`date.today()` 직접 호출 금지(앱은 naive datetime을 KST 벽시계로 취급하는데 컨테이너는 UTC). 모델 타임스탬프 컬럼도 `default=now_kst`(갱신 컬럼은 `onupdate=now_kst`)를 둔다 — `server_default=func.now()`만 있으면 Postgres 세션 TZ(UTC)로 찍힌다(`tests/test_dates.py`가 가드).
- 금액: 항상 `Decimal`(float 금지). 나눗셈으로 만든 금액(평균 등)은 `app/utils/money.py`의 `whole_won()`으로 원 단위 반올림한다 — 소수가 남으면 `Numeric(12,2)` 저장값과 제안값이 영원히 달라진다.

### schemas (`app/schemas/`)

- 출력 모델은 `ConfigDict(from_attributes=True)`.
- 입력(`*In`) 필드 타입은 저장 컬럼에 맞춘다: `KrwAmount`=`Numeric(12,2)`, `KrwBalance`=`Numeric(14,2)`(둘 다 음수 불가), `SignedKrwBalance`=마이너스가 정상인 계좌 잔액, `Pct`=`Numeric(5,2)`, `String(N)` 컬럼은 `bounded_str(N)`, int(id·FK·정렬·연도)는 `DbInt`(Postgres `INTEGER` 범위, 더 좁은 범위가 있으면 `Field(ge=, le=)`). 이유: Postgres는 범위 초과 시 500(DataError)을 내지만 테스트용 SQLite는 무시하므로 스키마에서 422로 막아야 한다. `KrwAmount` 등은 빈 문자열(비운 `<input type="number">`)을 0으로 받는다. 누락은 `tests/test_schemas_krw_amount.py::test_every_input_decimal_and_str_field_is_bounded`가 잡는다(int 포함). 라우터의 경로·쿼리 int(`{tx_id}`, `?category_id=`)도 같은 이유로 `DbIntPath`/`OptionalDbIntQuery`(연도 경로는 `PlanYearPath`, 그 밖엔 `Query(ge=, le=)`) — `tests/test_route_int_params.py`가 잡는다.
- 자유텍스트 컬럼을 출력에서 `Literal`로 좁힐 때는 `app/schemas/transaction.py`의 `PaymentMethodOut` 패턴(미지 값 → `"other"` 폴백 `BeforeValidator`)을 출력 타입에만 쓴다. 입력은 순수 `Literal`로 엄격하게. 안 그러면 기존 레거시 행 때문에 응답 직렬화가 500으로 터진다.
- 스키마를 바꾸면 `cd frontend && npm run generate:api-types`로 `frontend/src/types/api.generated.ts`를 갱신해 함께 커밋한다(CI `api-types-drift`). 상세는 [frontend/CLAUDE.md](frontend/CLAUDE.md).

### 가구(사용자) 모델

- 로컬 `users`는 최대 2명(`user_service.MAX_HOUSEHOLD_USERS`). 공개 가입 폼은 없지만, 유효한 Supabase JWT로 들어온 요청이면 정원이 찰 때까지 `get_current_user`가 로컬 `User` 행을 자동 미러링한다(같은 Supabase 프로젝트의 growlio 계정도 로그인만으로 등록됨). 정원이 차면 403.
- 배우자 초대(`invite_service`)는 표시 이름을 미리 정하는 보조 경로다. `accept_invite`는 body의 `user_id`가 아니라 검증된 JWT의 `sub`/`email`을 초대 이메일과 대조한다.
- 배우자 제거(`user_service.remove_user`)는 소프트 삭제(`removed_at`/`removed_by_id`) — 대부분의 도메인 테이블(+ `users.removed_by_id` 자기참조)이 `users.id`를 FK로 참조해 하드 삭제가 불가능하다(목록은 `grep -n 'ForeignKey("users.id"' app/models/*.py`). 본인은 제거 불가(`CannotRemoveSelfError`). 제거한 배우자를 다시 초대해 수락하면 정원을 확인한 뒤 같은 행을 복구한다(`invite_service.accept_invite`). 제거된 계정의 요청은 401이 아니라 **403 + `user_service.REMOVED_USER_DETAIL`** 로 거부한다(401이면 프론트가 `refreshSession()` 재시도에 성공해 로그아웃되지 않음). `frontend/src/api/client.ts`가 이 문자열을 정확히 매칭하므로 **문구를 바꾸면 프론트도 같이 바꾼다**.

## 변경 체크리스트 (계층을 가로지르는 기능)

새 필드·엔드포인트는 보통 아래를 한 PR에서 함께 바꾼다. 빠뜨린 항목 대부분은 CI가 잡지만 그 전에 챙긴다.

1. `app/models/` 모델 → Alembic 리비전(아래 "마이그레이션")
2. `app/schemas/` 입출력 스키마(입력 필드 타입 규칙은 위 "schemas")
3. `app/services/` 로직 + 도메인 예외(`app/errors.py` 베이스 상속) — [app/services/CLAUDE.md](app/services/CLAUDE.md)
4. `app/routers/` 엔드포인트, 새 라우터면 `app/main.py`의 `API_ROUTERS`에 등록
5. 테스트: 서비스 `tests/test_<module>.py` + HTTP `tests/api/test_<router>_api.py` — [tests/CLAUDE.md](tests/CLAUDE.md)
6. `api.generated.ts` 재생성 → 손 타입 `frontend/src/types/index.ts` 수정 → `frontend/src/api/<리소스>.ts` → 화면. 영속 캐시 대상 응답 형태를 바꿨으면 `buster`도 — [frontend/CLAUDE.md](frontend/CLAUDE.md)
7. 하위 CLAUDE.md에 적힌 동작(모듈 지도·라우트 표·잡 표 등)을 바꿨으면 그 문서도 같이 고친다

growlio API 응답을 새로 쓰거나 형태를 바꾸면 growlio(`d:\project\growlio`) PR이 따로 필요하다. 배포 순서가 어긋나도 깨지지 않게 nestlio 쪽은 구버전 growlio(404·필드 없음)를 best-effort로 견디게 만든다(기존 `fetch_*` 패턴).

## 커맨드

| 목적 | 커맨드 |
|---|---|
| 의존성 | `pip install -r requirements.txt -r requirements-dev.txt` (테스트 전용 의존성은 dev 파일에만) |
| 개발 서버 | `dev.sh` / `dev.bat` (인자 없이) — uvicorn `--reload`(8899) + Vite(5273), `http://localhost:5273` 접속. HMR. 한쪽이 종료되면 나머지도 정리하고 끝난다(dev.bat은 `scripts/dev_supervisor.ps1`가 한 창에서 감시) |
| 배포 스냅샷 | `dev.sh run` — `frontend/dist` 빌드 후 uvicorn 단일 프로세스(8899) |
| 프론트만 | `cd frontend && npm run dev` (`/api`·`/media`·`/healthz` → 8899 프록시) |
| 테스트 | `pytest` (일부만: `pytest tests/test_goal_service.py -k linked`) |
| 린트 | `ruff check .` (pyflakes·import 정렬·bugbear·pyupgrade(UP)·comprehensions(C4)·시계 직접 호출 금지(DTZ003/005/011)만, 포매터 전면 재정렬 안 함) |
| 마이그레이션 드리프트 | `python scripts/check_migration_drift.py` (임베디드 Postgres, 운영 DB 안 건드림 — CI `migration-drift`와 같음) |
| API 타입 | `cd frontend && PYTHON="<절대경로>/.venv/Scripts/python.exe" npm run generate:api-types` |
| pre-commit | `pre-commit install` (ruff `--fix`, oxlint, 위생 훅) |

- `dev.sh`도 Windows(Git Bash) 전용이다. 8899/5273이 사용 중이면(대개 이미 떠 있는 사용자의 개발 서버) **기존 프로세스를 죽이지 않고** 다음 빈 포트로 넘어간다 — 실제 포트는 스크립트 출력으로 확인한다.
- 마이그레이션/시드는 `dev.sh migrate`로만 돈다. 로컬 `DATABASE_URL`은 대개 **운영과 공유하는 Supabase Postgres**라, 기본 실행은 `alembic upgrade head`/`scripts/seed_data.py`를 건너뛴다(머지 안 된 마이그레이션이 운영에 적용되는 사고 방지). 운영 DB는 배포(`render.yaml`)가 head로 맞춘다.
- pytest 설정(`pyproject.toml`)은 `--strict-markers --durations=10`, `filterwarnings=["error", ...]`(deprecation 경고 = 에러). 테스트는 로컬 `.env`를 읽지 않는다(`tests/conftest.py`가 `NESTLIO_ENV_FILE=""` — 기본값 기준 경계값 테스트가 PC마다 갈리지 않게).

## CI (`.github/workflows/ci.yml`)

백엔드: `ruff check` · `pip check` · `pip-audit` · `pytest`. `migration-drift`: `scripts/check_migration_drift.py`(임베디드 Postgres)로 모델 == 마이그레이션 head, pg_cron 조건 함수 `household.tick_due`. `api-types-drift`: 스키마 ↔ `api.generated.ts`. 프론트: `npm audit --omit=dev --audit-level=high`(게이트), raw `emerald-`/`indigo-`/`red-`/`rose-` 색상 grep 가드, `npm run lint`/`test`/`build`/`check:bundle-size`.

PR은 `changes` job(dorny/paths-filter)이 바뀐 경로의 job만 돌린다(main push·CI 설정 변경은 전부). `migration-drift`는 모델·마이그레이션·`scripts/sql` 경로만, `api-types-drift`는 OpenAPI에 들어가는 경로(`app/schemas`·`routers`·`main.py`·`dependencies.py`·`config.py`·`constants`·`utils`)와 생성 도구 쪽(`requirements.txt`·`frontend/src/types`·`frontend/scripts`·`frontend/package*.json`)만 본다. 공통 setup은 `.github/actions/setup-python-deps`·`setup-frontend-deps` composite action. `render.yaml`의 `PYTHON_VERSION`/`NODE_VERSION`은 `.python-version`/`.nvmrc`와 같아야 하고, 예약 워크플로의 수동 실행 선택지는 `JOB_REGISTRY`와, `.env.example` 키는 `Settings` 필드(문자열 설정은 전부 문서화)와 맞아야 한다(`tests/test_dev_tooling.py`).

## 마이그레이션

- 모델을 바꾸면 Alembic 리비전을 만든다. 배포가 `alembic upgrade head`라 체인이 깨지면 배포 전체가 실패한다 — `tests/test_migrations.py`가 head 1개·base 1개·`down_revision` 연결을, CI `migration-drift`가 리비전 누락을 가드한다.
- 리비전은 손으로 쓰거나 `alembic revision --autogenerate -m "..."`로 만든다. autogenerate는 읽기만 하지만 **로컬 `DATABASE_URL`(=운영 DB)과 비교**하므로, 운영이 main head가 아니면(다른 브랜치 리비전 미배포 등) 엉뚱한 diff가 나온다 — 결과를 검토하고 `scripts/check_migration_drift.py`로 확인한다. 로컬에서 `alembic upgrade`/`downgrade`는 돌리지 않는다(위 `dev.sh migrate` 참고).
- 데이터를 지우거나 옮기는 마이그레이션은 PR 본문에 운영에서 영향받는 행 수를 확인했는지 적는다(SELECT로 먼저 세어 본다).
- 체인은 2026-09-01에 단일 베이스라인 `bdba3c3b3277_squashed_baseline`으로 스쿼시됐다(이전 리비전은 git 히스토리에만 있음).

## 환경 변수

전체 목록은 `.env.example`. 알아둘 것만:
- `DATABASE_URL` — 로컬도 Supabase Postgres가 필요하다. `config.py`의 SQLite 기본값은 `household` 스키마 때문에 동작하지 않는다(테스트는 `tests/conftest.py`가 `schema_translate_map={"household": None}`으로 우회).
- `TZ=Asia/Seoul` — 날짜 경계의 이중 방어(코드는 `now_kst()`로 1차 방어).
- `APP_ENV=production`(또는 Render의 `RENDER`)이면 필수 시크릿 누락 시 부팅 실패(`config.validate_startup`).
- `GROWLIO_API_BASE_URL` — 비면 growlio 연동 전체가 꺼진다.
- `SUPABASE_SERVICE_ROLE_KEY` + `SUPABASE_STORAGE_BUCKET` — 둘 중 하나라도 비면 부부 사진 "없음"으로 동작(`couple_photo_service`, `/media/couple-photo` 프록시). 사진 유무·URL은 스토리지에 묻지 않고 `user_settings`의 `couple_photo_version`(앱의 업로드·삭제가 갱신, `""`=없음)으로 판단한다 — Supabase 대시보드에서 오브젝트를 직접 지우면 어긋나니 키도 같이 지운다(행이 없으면 다음 조회가 HEAD로 한 번 다시 확인). 같은 버킷의 `backups/`에 주간 전체 백업(`weekly-backup` 잡, 최근 8개)이 쌓이므로 **버킷은 비공개**여야 한다(사진도 `/media` 프록시로만 내보낸다).
- `INTERNAL_JOB_SECRET` — `/internal/jobs/*`의 `X-Internal-Job-Secret` 헤더 값.
- `GOOGLE_OAUTH_CLIENT_ID`/`_SECRET` — 최초 연결은 로컬에서 `scripts/google_auth_setup.py` 1회 실행(토큰 만료·revoke 시에도 재실행).
- 코칭 임계값(`SAVINGS_RATE_*`, `BUDGET_*_PCT` 등)은 기본값을 환경별로 바꿀 때만 `.env`에 넣는다(`render.yaml`엔 두지 않는다).
