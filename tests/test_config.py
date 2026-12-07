"""app/config.py의 시동 검증 — 운영에서 필수 설정 누락 시 fail-fast, 임계값 범위/순서 검증."""
import pytest

from app.config import Settings, validate_startup


def _prod_settings(**overrides):
    base = {
        "app_env": "production",
        "database_url": "postgresql+psycopg2://u:p@host/db",
        "supabase_project_url": "https://real.supabase.co",
        "internal_job_secret": "a-real-random-secret",
    }
    base.update(overrides)
    return Settings(**base)


def test_production_raises_on_default_sqlite(monkeypatch):
    monkeypatch.delenv("RENDER", raising=False)
    s = _prod_settings(database_url="sqlite:///./data/app.db")
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        validate_startup(s)


def test_production_raises_on_placeholder_secret(monkeypatch):
    monkeypatch.delenv("RENDER", raising=False)
    s = _prod_settings(internal_job_secret="change-me-to-a-random-secret")
    with pytest.raises(RuntimeError, match="INTERNAL_JOB_SECRET"):
        validate_startup(s)


def test_production_ok_when_required_present(monkeypatch):
    monkeypatch.delenv("RENDER", raising=False)
    validate_startup(_prod_settings())  # no raise


def test_render_env_forces_production(monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    s = Settings(app_env="development", supabase_project_url="")
    with pytest.raises(RuntimeError):
        validate_startup(s)


def test_development_never_raises(monkeypatch):
    monkeypatch.delenv("RENDER", raising=False)
    validate_startup(Settings(app_env="development", database_url="sqlite:///./data/app.db"))


def test_threshold_range_validation():
    with pytest.raises(ValueError, match="0-100"):
        Settings(budget_warn_pct=900)


def test_threshold_pair_ordering():
    with pytest.raises(ValueError, match="저축률"):
        Settings(savings_rate_warn=5, savings_rate_critical=10)
    with pytest.raises(ValueError, match="예산"):
        Settings(budget_warn_pct=100, budget_critical_pct=90)


def test_api_docs_are_closed_only_in_production(monkeypatch):
    """운영에선 /docs·/redoc·/openapi.json을 닫는다 — 개발·CI(타입 생성은 app.openapi()를 직접 덤프)는 그대로."""
    from fastapi.testclient import TestClient

    from app.main import app, docs_options

    monkeypatch.delenv("RENDER", raising=False)
    assert docs_options(_prod_settings()) == {"docs_url": None, "redoc_url": None, "openapi_url": None}
    assert docs_options(Settings(app_env="development")) == {}
    # 테스트 앱은 개발 설정이라 열려 있고, 스키마 덤프는 경로와 무관하게 된다
    assert TestClient(app).get("/openapi.json").status_code == 200
    assert app.openapi()["info"]["title"] == "Nestlio"
