"""기본 카테고리 벤치마크 표 — 시드와 백필 마이그레이션(d3a7e1c5b9f2)이 같은 표를 쓴다."""
import importlib
import importlib.util
from pathlib import Path

from app.constants.benchmark_groups import BENCHMARK_GROUPS, DEFAULT_CATEGORY_BENCHMARKS

MIGRATION = Path(__file__).resolve().parent.parent / "migrations" / "versions" / "d3a7e1c5b9f2_backfill_category_benchmark_groups.py"


def _migration_mapping() -> dict[str, str]:
    spec = importlib.util.spec_from_file_location("backfill_benchmarks", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.MAPPING


def test_default_benchmarks_use_known_groups():
    assert set(DEFAULT_CATEGORY_BENCHMARKS.values()) <= set(BENCHMARK_GROUPS)
    assert set(_migration_mapping().values()) <= set(BENCHMARK_GROUPS)


def test_migration_mapping_is_subset_of_current_defaults():
    """마이그레이션 사본은 작성 시점 값이다 — 이후 표에 이름을 더하는 건 괜찮지만 같은 이름의 그룹이 갈리면 안 된다."""
    current = DEFAULT_CATEGORY_BENCHMARKS
    for name, group in _migration_mapping().items():
        assert current.get(name) == group, name


def test_seed_tags_housing_and_food_defaults(monkeypatch):
    monkeypatch.syspath_prepend(str(MIGRATION.parents[2] / "scripts"))
    seed_names = {row[0] for row in importlib.import_module("seed_data").DEFAULT_CATEGORIES}
    # 시드 기본 카테고리 중 그룹 기반 규칙에 중요한 것들은 표에 있어야 한다.
    for name in ("주거비", "보험료", "식비", "교통", "의료"):
        assert name in seed_names
        assert name in DEFAULT_CATEGORY_BENCHMARKS
