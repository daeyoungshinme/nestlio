import logging
import uuid
from collections.abc import Callable, Iterable

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.user_setting import UserSetting
from app.services import request_cache

logger = logging.getLogger(__name__)


def get_shared_setting(db: Session, key: str, default: str | None = None) -> str | None:
    """Settings like the emergency-fund balance are shared household state, not
    per-spouse — key는 가구 전체에서 unique(uq_user_settings_key)라 행은 많아야 하나다."""
    if request_cache.active():
        return _all_shared_settings(db).get(key, default)
    row = db.query(UserSetting).filter(UserSetting.key == key).first()
    return row.value if row else default


def get_shared_settings(db: Session, keys: list[str]) -> dict[str, str]:
    """Batched get_shared_setting() for multiple keys in a single query. Keys with no
    saved row are simply absent from the result."""
    if request_cache.active():
        saved = _all_shared_settings(db)
        return {key: saved[key] for key in keys if key in saved}
    rows = db.query(UserSetting).filter(UserSetting.key.in_(keys)).all()
    return {row.key: row.value for row in rows}


def get_shared_settings_with_prefix(db: Session, prefix: str) -> dict[str, str]:
    """`prefix`로 시작하는 키 전부 — 달별로 쌓이는 설정(정산 비율 `settlement_share:YYYY-MM` 등)."""
    if request_cache.active():
        return {key: value for key, value in _all_shared_settings(db).items() if key.startswith(prefix)}
    rows = db.query(UserSetting).filter(UserSetting.key.startswith(prefix, autoescape=True)).all()
    return {row.key: row.value for row in rows}


@request_cache.memoized
def _all_shared_settings(db: Session) -> dict[str, str]:
    """화면 응답 하나를 만드는 동안(`request_cache.scope()`)엔 설정 행 전체를 한 번만 읽는다 — 홈 bootstrap이 알림
    수신자·코칭 임계값·알림 종류·보험 기준을 각자 다른 키로 읽어 같은 표를 네 번 조회했다. 가구 공유 키-값이라 행이 적다."""
    return {row.key: row.value for row in db.query(UserSetting).all()}


def set_shared_setting(db: Session, key: str, value: str, user_id: uuid.UUID) -> None:
    set_shared_settings(db, {key: value}, user_id)


def set_shared_settings(db: Session, values: dict[str, str], user_id: uuid.UUID) -> None:
    """여러 키를 한 번의 조회 + 한 번의 커밋으로 저장한다 — 설정 화면 저장(코칭 임계값 ~25개 등)이
    키마다 커밋하면 중간 실패 시 일부만 저장돼 warn < critical 같은 짝이 깨진다."""
    if not values:
        return
    try:
        _apply_shared_settings(db, values, user_id)
        db.commit()
        request_cache.clear()
    except IntegrityError:
        # 두 사람이 같은 키를 처음 저장하는 순간이 겹치면 둘 다 INSERT해 uq_user_settings_key 위반(500)이 난다 —
        # 되돌리고 이번엔 상대가 만든 행을 갱신한다(나중 저장이 이긴다, 평소와 같은 규칙).
        db.rollback()
        _apply_shared_settings(db, values, user_id)
        db.commit()
        request_cache.clear()


def _apply_shared_settings(db: Session, values: dict[str, str], user_id: uuid.UUID) -> None:
    existing = {row.key: row for row in db.query(UserSetting).filter(UserSetting.key.in_(list(values))).all()}
    for key, value in values.items():
        row = existing.get(key)
        if row is None:
            db.add(UserSetting(user_id=user_id, key=key, value=value))
        else:
            row.value = value
            row.user_id = user_id  # 마지막으로 저장한 사람(행은 key당 하나라 소유자가 아니다)
    db.flush()


def get_overrides[T](
    db: Session, prefix: str, fields: Iterable[str], parse: Callable[[str], T], default: Callable[[str], T]
) -> dict[str, T]:
    """부부가 설정 화면에서 바꾼 값(키 = prefix + field)이 있으면 그 값, 없으면 default(field)(대개 app.config 기본값).
    코칭 임계값·보험 적정 기준이 같은 방식이다. 손상된 행(수기 편집·오래된 데이터) 때문에 대시보드·설정 화면이
    500이 나지 않게 파싱 실패도 기본값으로 폴백한다."""
    fields = list(fields)
    saved = get_shared_settings(db, [prefix + field for field in fields])
    result: dict[str, T] = {}
    for field in fields:
        raw = saved.get(prefix + field)
        if raw is None:
            result[field] = default(field)
            continue
        try:
            result[field] = parse(raw)
        except (TypeError, ValueError, ArithmeticError):  # Decimal은 InvalidOperation(ArithmeticError)
            logger.warning("setting %s%s has invalid value %r; using default", prefix, field, raw)
            result[field] = default(field)
    return result


def set_overrides(db: Session, prefix: str, fields: Iterable[str], values: dict, updated_by: uuid.UUID) -> None:
    """get_overrides의 저장 짝 — fields에 든 키만, 한 번의 커밋으로."""
    set_shared_settings(db, {prefix + field: str(values[field]) for field in fields if field in values}, updated_by)
