# nestlio

부부 전용 가계부 웹앱 (UI 문구는 한국어). FastAPI JSON API 백엔드 + React/TypeScript SPA
프론트엔드(`frontend/`)로 분리돼 있고, growlio(자산관리 앱)와 디자인 시스템·인증(Supabase)을
공유한다.

## 빠른 시작

```bash
cp .env.example .env                    # DATABASE_URL 등 채우기 (growlio와 공유하는 Supabase Postgres)
cp frontend/.env.example frontend/.env  # VITE_SUPABASE_* — 빠지면 빌드한 화면이 에러 표시 없이 하얗게 빈다
./dev.sh                                # Windows: dev.bat
```

`dev.sh` 는 백엔드(uvicorn `--reload`)와 프론트(Vite dev 서버)를 함께 띄운다 —
`http://localhost:5273` 접속(포트가 이미 쓰이면 다음 빈 포트 — 스크립트 출력 확인). `dev.sh run` 은 `frontend/dist` 정적 빌드 후 단일 프로세스(8899)로 서빙. 배포는 백엔드 웹서비스 `nestlio` + 정적 프론트 `nestlio-web`(`render.yaml`, `/api`·`/media`는 백엔드로 rewrite).
마이그레이션/시드는 `dev.sh migrate` 로만 돌린다(`DATABASE_URL` 이 운영과 공유 DB라 기본 실행에서는 건너뜀).

## 개발 문서

- **[CLAUDE.md](CLAUDE.md)** — 기술 스택, 아키텍처(계층 규칙), 실행/커맨드, 환경 변수
- [app/services/CLAUDE.md](app/services/CLAUDE.md) — 서비스 계층 컨벤션
- [app/scheduler/CLAUDE.md](app/scheduler/CLAUDE.md) — 예약 작업 (pg_cron 주 트리거, GitHub Actions 예비)
- [tests/CLAUDE.md](tests/CLAUDE.md) — 테스트 컨벤션
- [frontend/CLAUDE.md](frontend/CLAUDE.md) — 프론트엔드 컨벤션
- [.claude/rules/](.claude/rules/) — 주제별 상세 규칙 (거래·계획·목표·growlio·화면·배포 등)

## 테스트 / 린트

```bash
pip install -r requirements.txt -r requirements-dev.txt -c constraints.txt
pre-commit install   # 커밋 시 ruff/oxlint/기본 위생 훅 (.pre-commit-config.yaml)
ruff check . && pytest
cd frontend && npm run lint && npm run test && npm run build
```
