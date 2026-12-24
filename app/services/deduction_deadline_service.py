"""연말 공제 마감 — 12월 31일까지 넣어야 인정되는 연금저축·IRP와 청약저축에 올해 얼마를 더 넣을 수 있는지 모은다.

금액은 연말정산 화면과 같은 계산(pension_credit_service·housing_deduction_service)이다. 계좌가 없는 사람에게 가입을
권하지 않도록 **그 사람 명의의 활성 상품이 있을 때만** 담는다. 쓰는 곳은 notification_reminder_service.check_deduction_deadline."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.savings_product import SavingsProduct
from app.services import housing_deduction_service, pension_credit_service


@dataclass(frozen=True)
class PensionRoom:
    name: str
    room: Decimal
    pension_room: Decimal  # 그중 연금저축에 넣어도 되는 금액(나머지는 IRP)
    extra_refund: Decimal | None  # 총급여를 모르면 None


@dataclass(frozen=True)
class SubscriptionRoom:
    name: str
    room: Decimal
    extra_deduction: Decimal


def _owners(db: Session, condition) -> set:
    rows = db.query(SavingsProduct.owner_user_id).filter(
        condition, SavingsProduct.is_active.is_(True), SavingsProduct.owner_user_id.isnot(None)
    )
    return {owner_id for (owner_id,) in rows}


def remaining(db: Session, today: date) -> tuple[list[PensionRoom], list[SubscriptionRoom]]:
    """올해(`today`의 해) 더 넣으면 공제가 늘어나는 사람만. 공제 기준이 등록되지 않은 해면 둘 다 비어 있다."""
    pension: list[PensionRoom] = []
    subscription: list[SubscriptionRoom] = []
    pension_owners = _owners(db, SavingsProduct.pension_type.isnot(None))
    if pension_owners:
        for person in pension_credit_service.build(db, today.year, today)["people"]:
            est = person["estimate"]
            if est is not None and person["user_id"] in pension_owners and est.room > 0:
                pension.append(PensionRoom(person["display_name"], est.room, est.pension_room, est.extra_refund))
    subscription_owners = _owners(db, SavingsProduct.is_housing_subscription.is_(True))
    if subscription_owners:
        for person in housing_deduction_service.build(db, today.year, today)["people"]:
            est = person["estimate"]
            if est is not None and person["user_id"] in subscription_owners and est.subscription_room > 0:
                subscription.append(SubscriptionRoom(person["display_name"], est.subscription_room, est.extra_deduction))
    return pension, subscription
