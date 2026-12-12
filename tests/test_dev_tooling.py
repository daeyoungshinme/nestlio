"""개발 도구 핀이 서로 어긋나지 않는지 — dependabot은 requirements*.txt만 올리고 .pre-commit-config.yaml은
건드리지 않아, 둘을 손으로 맞추는 규칙이 조용히 깨진다(pre-commit 훅과 CI의 ruff 규칙 해석이 달라짐).
런타임 버전도 같다: CI는 .python-version/.nvmrc를, Render 배포는 render.yaml env를 읽는다."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_pre_commit_ruff_rev_matches_requirements_dev_pin():
    pinned = re.search(r"^ruff==(\S+)$", (ROOT / "requirements-dev.txt").read_text(encoding="utf-8"), re.M)
    hook = re.search(
        r"repo: https://github\.com/astral-sh/ruff-pre-commit\s+rev: v(\S+)",
        (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"),
    )
    assert pinned and hook
    assert hook.group(1) == pinned.group(1), (
        f".pre-commit-config.yaml ruff rev v{hook.group(1)} != requirements-dev.txt ruff=={pinned.group(1)}"
    )


def _render_services() -> dict[str, str]:
    """render.yaml 서비스 이름 → 그 서비스 블록 본문."""
    text = (ROOT / "render.yaml").read_text(encoding="utf-8")
    blocks = re.split(r"^  - type: ", text, flags=re.M)[1:]
    return {re.search(r"^\s+name: (\S+)", block, re.M).group(1): block for block in blocks}


def _render_env(key: str) -> str:
    match = re.search(
        rf"- key: {key}\s+value: \"?([^\"\s]+)\"?", (ROOT / "render.yaml").read_text(encoding="utf-8")
    )
    assert match, f"render.yaml에 {key}가 없다"
    return match.group(1)


def test_render_runtime_versions_match_ci_version_files():
    python_version = (ROOT / ".python-version").read_text(encoding="utf-8").strip()
    node_version = (ROOT / ".nvmrc").read_text(encoding="utf-8").strip().removeprefix("v")
    assert _render_env("PYTHON_VERSION") == python_version
    assert _render_env("NODE_VERSION") == node_version


def test_render_deploys_only_after_ci_checks_pass():
    """두 서비스 모두 main의 CI가 통과한 커밋만 자동 배포한다 — 한쪽만 빠지면 빨간 커밋의 프론트·백엔드가 어긋난 채 나간다."""
    for name, block in _render_services().items():
        assert re.search(r"^\s+autoDeployTrigger: checksPass$", block, re.M), f"{name}에 autoDeployTrigger: checksPass가 없다"


def test_only_static_site_builds_frontend():
    """화면은 `nestlio-web`만 빌드·서빙한다 — VITE_* 키가 빠지면 그 값만 빈 채로 빌드된다(빈 화면 또는 기능 숨김)."""
    services = _render_services()
    frontend_env = (ROOT / "frontend" / ".env.example").read_text(encoding="utf-8")
    assert set(re.findall(r"- key: (VITE_\w+)", services["nestlio-web"])) == set(
        re.findall(r"^(VITE_[A-Z0-9_]*)=", frontend_env, re.M)
    )
    assert "VITE_" not in services["nestlio"] and "npm" not in services["nestlio"]


def test_backend_does_not_serve_frontend():
    """백엔드 주소로 화면이 열리면 오리진이 둘이 돼 로그인·캐시가 갈린다."""
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    for path in ("/", "/goals", "/assets/index.js"):
        assert client.get(path).status_code == 404


def test_job_status_labels_cover_exactly_the_registered_jobs():
    """설정 › 자동 작업 기록의 화면 이름(JOB_LABELS)이 JOB_REGISTRY와 같아야 한다 — 빠지면 잡 id가 그대로 보인다."""
    from app.scheduler.runner import JOB_REGISTRY

    source = (ROOT / "frontend" / "src" / "constants" / "jobs.ts").read_text(encoding="utf-8")
    block = re.search(r"const JOB_LABELS[^{]*\{(.*?)\};", source, re.S)
    assert block
    assert set(re.findall(r'"([a-z0-9-]+)":', block.group(1))) == set(JOB_REGISTRY)


def test_scheduled_workflow_offers_tick_and_exactly_the_registered_jobs():
    """수동 실행 선택지 = tick + `JOB_REGISTRY` — 잡 이름을 한쪽만 바꾸면 수동 실행이 404가 되는데 CI는 모른다."""
    from app.scheduler.runner import JOB_REGISTRY

    workflow = (ROOT / ".github" / "workflows" / "scheduled-jobs.yml").read_text(encoding="utf-8")
    block = re.search(r"options:\n((?:\s+- \S+\n)+)", workflow)
    assert block
    assert set(re.findall(r"- (\S+)", block.group(1))) == {"tick", *JOB_REGISTRY}


def test_scheduled_workflow_cron_calls_tick():
    """예약 실행은 입력이 없으므로 기본값 tick을 부른다 — 다른 값이면 나머지 잡이 조용히 안 돈다."""
    workflow = (ROOT / ".github" / "workflows" / "scheduled-jobs.yml").read_text(encoding="utf-8")
    assert re.search(r'^\s*- cron: "[^"]+"', workflow, re.M)
    assert "JOB: ${{ inputs.job || 'tick' }}" in workflow
    assert '"$APP_URL/internal/jobs/$JOB"' in workflow


def _env_example_keys() -> set[str]:
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    return set(re.findall(r"^#?\s*([A-Z][A-Z0-9_]*)=", text, re.M))


def test_env_example_keys_are_settings_fields():
    """`.env.example`의 키는 `Settings` 필드여야 한다(TZ는 OS 환경) — 필드 이름을 바꾸고 예시를 안 고치면 그 값이
    조용히 무시된다(`extra="ignore"`)."""
    from app.config import Settings

    fields = {name.upper() for name in Settings.model_fields}
    assert _env_example_keys() - fields - {"TZ"} == set()


def test_string_settings_are_documented_in_env_example():
    """연동·시크릿처럼 문자열인 설정은 전부 `.env.example`에 있어야 한다. 숫자 임계값(코칭·보험 기준 등)은 기본값을
    바꿀 때만 넣으므로 빠져도 된다(루트 CLAUDE.md "환경 변수")."""
    from app.config import _PLACEHOLDERS, _REQUIRED_IN_PROD, Settings

    string_fields = {name for name, field in Settings.model_fields.items() if field.annotation is str}
    expected = {name.upper() for name in string_fields | set(_PLACEHOLDERS) | set(_REQUIRED_IN_PROD)}
    assert expected - _env_example_keys() == set()


def test_removed_user_detail_matches_frontend_client():
    """제거된 배우자의 403 응답 문구를 프론트(`api/client.ts`)가 정확히 매칭해 자동 로그아웃한다 — 한쪽만 바꾸면
    제거된 계정이 로그아웃되지 않고 화면마다 오류만 본다(루트 CLAUDE.md "가구(사용자) 모델")."""
    from app.services.user_service import REMOVED_USER_DETAIL

    client_ts = (ROOT / "frontend" / "src" / "api" / "client.ts").read_text(encoding="utf-8")
    match = re.search(r'const REMOVED_USER_DETAIL = "([^"]+)";', client_ts)
    assert match, "frontend/src/api/client.ts에 REMOVED_USER_DETAIL 상수가 없다"
    assert match.group(1) == REMOVED_USER_DETAIL


def test_bulk_delete_max_matches_frontend_chunk_size():
    """화면은 CSV 가져오기 되돌리기를 이 크기로 나눠 보낸다 — 프론트 값이 더 크면 되돌리기가 422로 실패한다."""
    from app.schemas.transaction import BULK_DELETE_MAX

    api_ts = (ROOT / "frontend" / "src" / "api" / "transactions.ts").read_text(encoding="utf-8")
    match = re.search(r"const BULK_DELETE_MAX = (\d+);", api_ts)
    assert match, "frontend/src/api/transactions.ts에 BULK_DELETE_MAX 상수가 없다"
    assert int(match.group(1)) == BULK_DELETE_MAX


def test_render_env_keys_are_known():
    """render.yaml의 백엔드 키는 `Settings` 필드, `VITE_` 키는 `frontend/.env.example`에 있어야 한다 — 오타 난 키는
    `extra="ignore"`로 조용히 무시돼 배포에서 기본값(연동 꺼짐 등)으로 돈다."""
    from app.config import Settings

    keys = set(re.findall(r"- key: ([A-Z][A-Z0-9_]*)", (ROOT / "render.yaml").read_text(encoding="utf-8")))
    vite_keys = {k for k in keys if k.startswith("VITE_")}
    platform_keys = {"TZ", "PYTHON_VERSION", "NODE_VERSION"}
    fields = {name.upper() for name in Settings.model_fields}
    assert keys - vite_keys - platform_keys - fields == set()

    frontend_example = (ROOT / "frontend" / ".env.example").read_text(encoding="utf-8")
    assert vite_keys - set(re.findall(r"^(VITE_[A-Z0-9_]*)=", frontend_example, re.M)) == set()


def _static_site_block() -> str:
    text = (ROOT / "render.yaml").read_text(encoding="utf-8")
    assert "name: nestlio-web" in text, "render.yaml에 정적 프론트(nestlio-web)가 없다"
    return text.split("name: nestlio-web", 1)[1]


def test_static_site_headers_match_backend_middleware():
    """정적 프론트가 백엔드와 같은 보안 헤더를 내보낸다 — 한쪽만 바꾸면 CSP가 어긋난다. 자산은 재검증(no-cache)만:
    Render 헤더는 상태를 못 가려, 장기 캐시를 달면 없는 청크에 돌려준 index.html 폴백까지 1년 캐시된다."""
    from app.middleware import SECURITY_HEADERS

    block = _static_site_block()
    headers = {
        (path, name): value.strip('"')
        for path, name, value in re.findall(r"- path: (\S+)\s+name: (\S+)\s+value: (.+)", block)
    }
    assert {name: value for (path, name), value in headers.items() if path == "/*"} == SECURITY_HEADERS
    assert headers[("/assets/*", "Cache-Control")] == "no-cache"


def test_static_site_proxies_api_and_media_before_spa_fallback():
    block = _static_site_block()
    routes = re.findall(r"- type: (\w+)\s+source: (\S+)\s+destination: (\S+)", block)
    assert [(kind, source) for kind, source, _ in routes] == [
        ("rewrite", "/api/*"),
        ("rewrite", "/media/*"),
        ("rewrite", "/healthz"),
        ("rewrite", "/*"),
    ]
    api_host = routes[0][2].removesuffix("/api/*")
    assert api_host.startswith("https://") and routes[1][2] == f"{api_host}/media/*"
    assert routes[2][2] == f"{api_host}/healthz"
    assert routes[3][2] == "/index.html"


def _req_name(line: str) -> str:
    return re.split(r"[\s\[=<>!~;]", line.strip(), maxsplit=1)[0].lower().replace("_", "-")


def _requirement_lines(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [line for line in lines if line.strip() and not line.lstrip().startswith("#")]


def test_constraints_pin_only_transitive_dependencies():
    """constraints.txt에 requirements.txt 패키지가 있으면 dependabot이 그 핀을 올리는 PR마다 설치가 충돌한다."""
    from scripts.update_constraints import LOCKSTEP, direct_names

    pins = _requirement_lines(ROOT / "constraints.txt")
    assert pins
    for line in pins:
        assert re.match(r"^[A-Za-z0-9._-]+==\S+( ; .+)?$", line), f"constraints.txt 핀 형식이 아니다: {line}"
    names = {_req_name(line) for line in pins}
    assert not names & (direct_names() | LOCKSTEP), "requirements.txt 패키지는 constraints.txt에 넣지 않는다"


def test_python_installs_use_constraints():
    """설치 경로 하나라도 -c constraints.txt가 빠지면 그 환경만 전이 의존성이 최신으로 풀린다(#307 같은 CI 붕괴)."""
    action = (ROOT / ".github" / "actions" / "setup-python-deps" / "action.yml").read_text(encoding="utf-8")
    assert "pip install ${{ inputs.install-args }} -c constraints.txt" in action
    backend_build = re.search(r'buildCommand: "([^"]+)"', _render_services()["nestlio"])
    assert backend_build and "pip install -r requirements.txt -c constraints.txt" in backend_build.group(1)
    for script in ("dev.sh", "dev.bat"):
        installs = re.findall(r"pip install[^\n]*", (ROOT / script).read_text(encoding="utf-8"))
        assert installs and all("-c constraints.txt" in cmd for cmd in installs), script
    for workflow in (ROOT / ".github" / "workflows").glob("*.yml"):
        assert "pip install" not in workflow.read_text(encoding="utf-8"), f"{workflow.name}는 setup-python-deps를 쓴다"
