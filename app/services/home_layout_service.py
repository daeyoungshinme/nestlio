"""홈 화면 카드 각자 숨기기 — 사람마다 홈에서 보지 않을 카드를 고른다(순서는 바꾸지 않는다).

가구 공유 설정(`user_settings`)에 사람별 키 `home_hidden:<user id>`로 JSON 목록을 둔다(`allowance:` 키와 같은 사람별
패턴). 잡 멈춤·실패 배너, 대표 목표, 이번 달 흐름은 늘 보이므로 목록에 없다. 화면 라벨은 프론트
`constants/homeCards.ts`, 입력 검증은 `app/schemas/settings.HomeCardId`(이 튜플과 같은 값 — 테스트가 대조)."""

import json
import uuid

from sqlalchemy.orm import Session

from app.services import user_setting_service

PREFIX = "home_hidden:"
# 홈에 그려지는 순서. retrospective 다음 일곱(settlement~month_close)은 "확인할 것" 묶음의 줄이다.
HOME_CARD_IDS = (
    "retrospective",
    "settlement",
    "questions",
    "gift_followup",
    "low_balance",
    "maturity",
    "card_target",
    "upcoming_expense",
    "month_close",
    "today_schedule",
    "todos",
    "allowance",
    "coaching",
    "review_links",
)


def _key(user_id: uuid.UUID) -> str:
    return f"{PREFIX}{user_id}"


def get_hidden(db: Session, user_id: uuid.UUID) -> list[str]:
    """그 사람이 숨긴 카드(홈 순서). 저장값이 없거나 손상됐으면 빈 목록, 모르는 이름(지운 카드)은 버린다."""
    raw = user_setting_service.get_shared_setting(db, _key(user_id))
    if not raw:
        return []
    try:
        saved = json.loads(raw)
    except ValueError:
        return []
    if not isinstance(saved, list):
        return []
    return [card for card in HOME_CARD_IDS if card in saved]


def set_hidden(db: Session, user_id: uuid.UUID, card_ids: list[str]) -> list[str]:
    """숨길 카드를 통째로 바꾼다(빈 목록이면 모두 보임). 입력은 스키마가 `HomeCardId`로 검증한다."""
    normalized = [card for card in HOME_CARD_IDS if card in set(card_ids)]
    user_setting_service.set_shared_setting(db, _key(user_id), json.dumps(normalized), user_id)
    return normalized
