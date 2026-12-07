---
paths:
  - "render.yaml"
  - ".github/**"
  - "app/spa.py"
  - "app/main.py"
  - "app/middleware.py"
  - "app/config.py"
  - "app/routers/health.py"
  - "app/routers/media.py"
  - "dev.sh"
  - "dev.bat"
  - ".env.example"
  - ".python-version"
  - ".nvmrc"
  - "tests/test_dev_tooling.py"
  - "tests/test_spa.py"
  - "tests/test_middleware.py"
---

# 배포·CI

## 배포

- **배포**: `render.yaml`에 서비스 둘 — 백엔드 무료 웹서비스 `nestlio`(FastAPI, `/api`·`/media`·`/internal`·`/healthz`)와 정적 프론트 `nestlio-web`(`frontend/dist`, 잠들지 않음).
  - 정적 사이트가 `/api/*`·`/media/*`를 백엔드로 rewrite해 같은 오리진으로 쓰고(CORS 불필요), 보안 헤더는 `app/middleware.SECURITY_HEADERS`와 같은 값을 static `headers`에 적는다(`tests/test_dev_tooling.py`가 대조).
  - 백엔드도 여전히 `frontend/dist`를 서빙한다(전환기 롤백용 — 백엔드 URL로 접속해도 동작).
  - 백엔드가 잠든 동안 프론트는 "서버를 깨우는 중" 배너(`utils/serverWaking.ts`)를 띄운다.
  - 주소 설정: `APP_BASE_URL`(메일·초대 링크)과 Supabase Auth redirect 허용 목록은 **정적 프론트** 주소, 예약 워크플로 `APP_URL`과 `render.yaml` rewrite destination은 **백엔드** 주소.
  - 백엔드의 SPA 서빙은 정적 프론트가 운영에서 2주 무장애면(2026-12-13 이후) 지운다 — 함께 걷어낼 것: `app/spa.py`와 `app/main.py`의 마운트·`tests/test_spa.py`, 백엔드 buildCommand의 npm 빌드와 롤백 주석(`render.yaml`), 백엔드 `VITE_*`(`tests/test_dev_tooling.py`의 키 대조도), `app/middleware.py`의 `/assets/` immutable 캐시와 `tests/test_middleware.py`의 그 테스트, `dev.sh run`/`dev.bat run`(백엔드 단일 프로세스 스냅샷 — 없애거나 `vite preview` + 백엔드로 바꾼다; 루트 CLAUDE.md 커맨드 표·`README.md`도), `app/config.py`·`.env.example`의 "8899 = 배포 스냅샷" CORS 주석, 이 문단과 루트 CLAUDE.md "배포"·"앱 조립"의 SPA 서빙 언급. 주석·문서도: `frontend/src/api/client.ts`의 "FastAPI가 SPA를 같은 오리진에서 서빙" 주석, `render.yaml`의 healthCheck 주석("SPA index.html")과 백엔드 `NODE_VERSION`(npm 빌드에만 필요 — 지우면 두 서비스 모두에 `NODE_VERSION`을 요구하는 `tests/test_dev_tooling.py::test_render_runtime_versions_match_ci_version_files`도 `nestlio-web`만 보게 고친다), `tests/test_dev_tooling.py`·`tests/test_middleware.py` docstring의 SPA·`frontend/dist` 언급, `tests/CLAUDE.md`의 "정적 자산 캐시", 이 문서 frontmatter `paths:`의 `app/spa.py`·`tests/test_spa.py`.
  - 두 서비스 모두 `autoDeployTrigger: checksPass` — main의 CI가 통과한 커밋만 배포한다(`tests/test_dev_tooling.py`). CI가 빨간 채로 머지하면 배포가 멈춰 있으니 고쳐서 다시 머지한다.
  - 마이그레이션(`alembic upgrade head`)은 아직 백엔드 startCommand에 있다 — 깨어날 때마다 돌고, 실패하면 새 인스턴스가 뜨지 않는다. buildCommand로 옮기려면 Render 무료 빌드 단계에서 `DATABASE_URL` 접속이 되는지 먼저 빌드 로그로 확인한다.
  - 운영(`APP_ENV=production`·`RENDER`)에선 `/docs`·`/redoc`·`/openapi.json`을 닫는다(`app.main.docs_options`). 타입 생성은 `app.openapi()`를 직접 덤프해 영향 없다.
  - 헬스 체크는 DB 왕복까지 하는 `GET /healthz`(`app/routers/health.py`, OpenAPI 밖).
  - 디스크가 휘발성이라 부부 사진은 Supabase Storage, Google OAuth 토큰은 Postgres(`household.google_oauth_tokens`)에 저장한다

## 백업 되살리기

주간 백업(`backups/YYYY-MM-DD.json.gz`, Storage 비공개 버킷)이나 설정 화면에서 내려받은 JSON을 **빈 DB**에 넣는다. 운영 DB를 덮어쓰는 도구가 아니다.

1. 새 Postgres(새 Supabase 프로젝트 등)에 `household` 스키마를 만들고, 백업 JSON의 `alembic_revision`까지 올린다: `DATABASE_URL=<대상> alembic upgrade <리비전>`. 형식 1 백업(2026-12 이전)은 리비전이 없으니 그 날짜의 main head로 맞춘다.
2. `python scripts/restore_backup.py --database-url <대상> backups/2026-12-07.json.gz --from-storage`(로컬 파일이면 `--from-storage` 없이 경로). 대상이 앱 설정의 `DATABASE_URL`과 같거나, 테이블이 하나라도 차 있거나, 리비전이 다르면 거부한다. 한 트랜잭션이라 실패하면 아무것도 남지 않는다.
3. 그 DB로 앱을 띄우면 `alembic upgrade head`가 나머지 리비전을 적용한다. 백업에 없는 것은 다시 한다: Google 연결(`scripts/google_auth_setup.py`), 대기 중이던 초대(토큰이 새 값이라 옛 링크 무효), growlio 전송 큐(실패분은 저축·투자 입출금을 다시 저장해야 반영).
4. 업로드 직후 `upload_weekly_backup`이 파일을 다시 받아 내용이 같은지 확인한다(다르면 잡 실패 → 알림). 되살리기 자체는 CI `migration-drift`가 임베디드 Postgres에서 매번 리허설한다.

## CI (`.github/workflows/ci.yml`)

백엔드: `ruff check` · `pip check` · `pip-audit` · `pytest`. `migration-drift`: `scripts/check_migration_drift.py`(임베디드 Postgres)로 모델 == 마이그레이션 head, pg_cron 조건 함수 `household.tick_due`, 백업 → 빈 DB 되살리기 리허설. `api-types-drift`: 스키마 ↔ `api.generated.ts`. 프론트: `npm audit --omit=dev --audit-level=high`(게이트), raw `emerald-`/`indigo-`/`red-`/`rose-` 색상 grep 가드, `npm run lint`/`test`/`build`/`check:bundle-size`.

- PR은 `changes` job(dorny/paths-filter)이 바뀐 경로의 job만 돌린다(main push·CI 설정 변경은 전부).
- `migration-drift`는 모델·마이그레이션·`scripts/sql`·백업 서비스 경로만, `api-types-drift`는 OpenAPI에 들어가는 경로(`app/schemas`·`routers`·`main.py`·`dependencies.py`·`config.py`·`constants`·`utils`)와 생성 도구 쪽(`requirements.txt`·`constraints.txt`·`frontend/src/types`·`frontend/scripts`·`frontend/package*.json`)만 본다.
- 공통 setup은 `.github/actions/setup-python-deps`·`setup-frontend-deps` composite action.
- 파이썬 설치는 어디서나 `-c constraints.txt`(전이 의존성 고정 — `setup-python-deps`가 항상 붙이고, `render.yaml`·`dev.sh`/`dev.bat`도). dependabot은 `requirements*.txt`만 올리므로 `constraints.txt`엔 requirements.txt에 적힌 패키지(와 `pydantic-core`처럼 그 패키지가 정확히 정하는 것)를 넣지 않는다. 분기마다, 그리고 dependabot PR 설치가 constraints와 충돌하거나 `pip-audit`이 전이 의존성을 잡으면 `python scripts/update_constraints.py`(uv 필요)로 재생성해 같은 PR에 커밋한다. 직접 import하는 패키지는 constraints가 아니라 requirements.txt에 핀한다.
- `render.yaml`의 `PYTHON_VERSION`/`NODE_VERSION`은 `.python-version`/`.nvmrc`와 같아야 하고, 예약 워크플로의 수동 실행 선택지는 `JOB_REGISTRY`와, `.env.example` 키는 `Settings` 필드(문자열 설정은 전부 문서화)와 맞아야 한다(`tests/test_dev_tooling.py`).
