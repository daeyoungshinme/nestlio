"""알림 관련 설정 두 종류를 함께 다룬다 — 둘 다 UserSetting(key/value) 위의 얇은 get/set
래퍼이고 항상 함께 쓰여 하나의 모듈로 합쳤다.

- 유형별 발송 on/off (NOTIF_TYPES / get_prefs / is_enabled / set_prefs): coaching_settings_service와
  동일한 패턴(household 공유 설정, 새 테이블 없음)이다. 저장된 값이 없으면 기본 on(항상 발송하던
  기존 동작)으로 취급해 하위호환을 지킨다.
- 수신자 목록 (get_recipients / set_recipients): household 구성원 가입 이메일을 기본값으로 쓰다가
  누군가 override 목록을 저장하면 그 이후로는 저장된 목록만 쓴다(새로 합류한 배우자가 저장된
  override에 자동으로 합쳐지지 않는다).
"""
import json
import logging
import uuid

from sqlalchemy.orm import Session

from app.config import settings
from app.models.user import User
from app.services import user_service, user_setting_service

logger = logging.getLogger(__name__)

# 설정 화면에서 켜고 끌 수 있는 알림 종류. 사용자가 직접 누르는 발송(테스트 메일·초대장)과 목표 응원은
# 토글 대상이 아니다. 일정 변경 알림(event_change)은 event_reminder 토글을, 거래 질문의 답(transaction_answer)은
# transaction_question 토글을, 함께 사기 목록의 의견(wish_item_vote)은 wish_item 토글을 함께 쓴다.
NOTIF_TYPES = (
    "email_weekly",
    "email_monthly",
    "threshold_alert",
    "goal_milestone",
    "challenge_success",
    "event_reminder",
    "savings_pace_reminder",
    "settlement_reminder",
    "insurance_renewal",
    "recurring_reminder",
    "gift_event_upcoming",
    "savings_maturity",
    "loan_maturity",
    "low_balance",
    "deduction_deadline",
    "partner_saving",
    "partner_daily_spending",
    "todo",
    "transaction_question",
    "big_expense",
    "wish_item",
)

NOTIFY_RECIPIENT_EMAILS_KEY = "notify_recipient_emails"


def _setting_key(notif_type: str) -> str:
    return f"notif_pref_{notif_type}"


def get_prefs(db: Session) -> dict[str, bool]:
    saved = user_setting_service.get_shared_settings(db, [_setting_key(t) for t in NOTIF_TYPES])
    return {t: saved.get(_setting_key(t), "on") != "off" for t in NOTIF_TYPES}


def is_enabled(db: Session, notif_type: str) -> bool:
    value = user_setting_service.get_shared_setting(db, _setting_key(notif_type))
    return value != "off"


def set_prefs(db: Session, values: dict[str, bool], updated_by: uuid.UUID) -> dict[str, bool]:
    user_setting_service.set_shared_settings(
        db,
        {_setting_key(t): "on" if values[t] else "off" for t in NOTIF_TYPES if t in values},
        updated_by,
    )
    return get_prefs(db)


def _default_recipients(db: Session) -> list[str]:
    # 소프트 삭제된(제거된) 배우자는 제외한다 — user_service.list_users와 같은 조건.
    emails = [u.email for u in sorted(user_service.list_users(db), key=lambda u: u.created_at)]
    return emails or [settings.notify_email_to]


def get_recipients(db: Session) -> list[str]:
    """저장한 수신자 목록(없으면 현재 구성원 이메일). 가구에서 제거된 배우자의 이메일은 저장 목록에 남아 있어도
    뺀다 — 제거 뒤에도 가계 요약·예산 경보가 그 주소로 계속 나갔다. 손상된 값은 기본값으로 폴백."""
    saved = user_setting_service.get_shared_setting(db, NOTIFY_RECIPIENT_EMAILS_KEY, None)
    if saved is None:
        return _default_recipients(db)
    try:
        emails = json.loads(saved)
        if not isinstance(emails, list) or not all(isinstance(e, str) for e in emails):
            raise ValueError("not a list of strings")
    except ValueError:
        logger.warning("알림 수신자 설정이 손상돼 기본값을 씁니다: %r", saved[:100])
        return _default_recipients(db)
    removed = {
        email.lower()
        for (email,) in db.query(User.email).filter(User.removed_at.isnot(None)).all()
        if email
    }
    kept = [email for email in emails if email.lower() not in removed]
    return kept or _default_recipients(db)


def recipients_excluding(db: Session, actor_id: uuid.UUID) -> list[str]:
    """설정된 수신자 중 행위자 본인을 뺀 목록 — 자기 자신에게 "방금 내가 한 행동" 메일을 보낼 필요는 없다."""
    actor = db.get(User, actor_id)
    actor_email = (actor.email or "").lower() if actor is not None else None
    # 설정 화면에 대소문자를 섞어 저장했어도 본인을 빼야 한다(get_recipients의 제거 계정 비교도 소문자).
    return [email for email in get_recipients(db) if email.lower() != actor_email]


def set_recipients(db: Session, emails: list[str], updated_by: uuid.UUID) -> list[str]:
    user_setting_service.set_shared_setting(db, NOTIFY_RECIPIENT_EMAILS_KEY, json.dumps(emails), updated_by)
    return get_recipients(db)
