"""categories: 비어 있는 benchmark_group을 흔한 카테고리 이름으로 채움(데이터 전용)

기본 시드가 benchmark_group을 넣지 않아, 그룹 기반 규칙(코칭 벤치마크 인사이트, 절감 점검 벤치마크, 정기결제 후보에서
주거·보험 제외)이 사실상 꺼져 있었다 — 주거비·관리비가 "구독 해지 후보"로 잡히기도 했다.
사용자가 이미 지정한 그룹은 건드리지 않고, 이름이 정확히 같은 지출 카테고리(저축·대출 제외)만 채운다.
운영 확인(2026-11-29, 읽기 전용): 지출 카테고리 26개 모두 그룹 없음, 이 표로 채워지는 행 11개
(주거비·임대료·관리비·보험료·자동차보험료·식비·장보기·여가·교통·의료·통신비).
다운그레이드는 이 표의 이름·그룹과 정확히 같은 행만 비운다(그 뒤 사용자가 같은 값으로 지정한 행도 비워지는 건 감수).

Revision ID: d3a7e1c5b9f2
Revises: c5f1a9d3e7b2
Create Date: 2026-11-29 12:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d3a7e1c5b9f2"
down_revision: Union[str, None] = "c5f1a9d3e7b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# app/constants/benchmark_groups.py::DEFAULT_CATEGORY_BENCHMARKS의 이 시점 사본(마이그레이션은 앱 코드에 기대지 않는다).
MAPPING: dict[str, str] = {
    "주거비": "housing",
    "임대료": "housing",
    "월세": "housing",
    "관리비": "housing",
    "보험료": "insurance",
    "자동차보험료": "insurance",
    "식비": "food",
    "장보기": "food",
    "외식": "food",
    "여가": "leisure",
    "교통": "transport",
    "교통비": "transport",
    "의료": "healthcare",
    "의료비": "healthcare",
    "통신비": "communication",
    "교육": "education",
    "교육비": "education",
}

_categories = sa.table(
    "categories",
    sa.column("name", sa.String),
    sa.column("kind", sa.String),
    sa.column("benchmark_group", sa.String),
    sa.column("is_savings", sa.Boolean),
    sa.column("is_debt", sa.Boolean),
    schema="household",
)


def upgrade() -> None:
    for name, group in MAPPING.items():
        op.execute(
            _categories.update()
            .where(
                _categories.c.name == name,
                _categories.c.kind == "expense",
                _categories.c.benchmark_group.is_(None),
                sa.not_(_categories.c.is_savings),
                sa.not_(_categories.c.is_debt),
            )
            .values(benchmark_group=group)
        )


def downgrade() -> None:
    for name, group in MAPPING.items():
        op.execute(
            _categories.update()
            .where(_categories.c.name == name, _categories.c.benchmark_group == group)
            .values(benchmark_group=None)
        )
