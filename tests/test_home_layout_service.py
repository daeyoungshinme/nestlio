from typing import get_args

from app.models.user_setting import UserSetting
from app.schemas.settings import HomeCardId
from app.services import home_layout_service, user_setting_service
from tests.factories import make_user


def test_card_ids_match_the_schema_literal():
    """입력 검증(Literal)과 서비스 목록이 어긋나면 새 카드를 숨길 수 없거나 지운 카드가 422 없이 저장된다."""
    assert set(get_args(HomeCardId)) == set(home_layout_service.HOME_CARD_IDS)


def test_hidden_cards_are_per_person_and_kept_in_home_order(seeded_db):
    db, me = seeded_db["db"], seeded_db["user"]
    spouse = make_user(db)
    assert home_layout_service.get_hidden(db, me.id) == []

    saved = home_layout_service.set_hidden(db, me.id, ["coaching", "todos", "coaching"])
    assert saved == ["todos", "coaching"]  # 중복 없이 홈 순서로
    assert home_layout_service.get_hidden(db, me.id) == ["todos", "coaching"]
    assert home_layout_service.get_hidden(db, spouse.id) == []  # 배우자 홈은 그대로

    assert home_layout_service.set_hidden(db, me.id, []) == []
    assert home_layout_service.get_hidden(db, me.id) == []


def test_broken_or_stale_values_fall_back_quietly(seeded_db):
    db, me = seeded_db["db"], seeded_db["user"]
    key = f"{home_layout_service.PREFIX}{me.id}"
    user_setting_service.set_shared_setting(db, key, "not json", me.id)
    assert home_layout_service.get_hidden(db, me.id) == []
    user_setting_service.set_shared_setting(db, key, '{"coaching": true}', me.id)
    assert home_layout_service.get_hidden(db, me.id) == []
    user_setting_service.set_shared_setting(db, key, '["coaching", "removed_card"]', me.id)
    assert home_layout_service.get_hidden(db, me.id) == ["coaching"]  # 지운 카드 이름은 버린다
    assert db.query(UserSetting).filter(UserSetting.key == key).count() == 1
