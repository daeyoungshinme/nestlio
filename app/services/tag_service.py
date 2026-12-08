"""거래 태그 — 이름 정리·저장할 때 만들기·목록·이름 바꾸기·합치기·삭제.

태그는 따로 만드는 화면이 없고 거래를 저장할 때 이름으로 만든다(`resolve_tags` — 빈 태그가 쌓이지 않게). 같은 태그
판정은 `name_key`(앞뒤 공백·앞의 `#`를 떼고 대소문자 무시)다. 거래·환불·휴지통이 함께 부르므로 `transaction_service`
계열을 import하지 않는다(저축 판정 조각만 `transaction_report_service`에서 가져온다)."""

from datetime import date, datetime, timedelta

from sqlalchemy import and_, case, delete, func, insert, not_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import ConflictError, InvalidInputError, NotFoundError
from app.models.tag import Tag, recurring_expense_tags, transaction_tags
from app.models.transaction import Transaction
from app.services.transaction_report_service import is_savings_transaction

# 태그를 가리키는 연결 표와 그 상대 칸 — 합치기·삭제가 모두 옮기고 지운다
_LINK_TABLES = ((transaction_tags, "transaction_id"), (recurring_expense_tags, "recurring_expense_id"))

# 거래 하나에 붙일 수 있는 태그 수 — 입력 스키마(`TransactionCreateIn.tags`)가 막는다
MAX_TAGS_PER_TRANSACTION = 10


class TagNameConflictError(ConflictError):
    pass


class InvalidTagNameError(InvalidInputError):
    pass


class TagNotFoundError(NotFoundError):
    pass


def normalize_name(raw: str) -> str:
    """"  #여행  " → "여행". 안쪽 공백은 한 칸으로 줄인다(같은 이름이 공백 수로 갈라지지 않게). 쉼표는 태그를 나누는
    글자라(화면 입력·CSV 태그 칸) 공백으로 바꾼다 — 남기면 내보낸 CSV를 다시 가져올 때 두 태그로 갈라진다."""
    return " ".join(raw.replace(",", " ").replace("，", " ").strip().lstrip("#").split())


def name_key(name: str) -> str:
    return normalize_name(name).casefold()


def clean_names(names: list[str]) -> list[str]:
    """정리한 이름 — 빈 이름은 버리고, 같은 태그(`name_key`)는 처음 것 하나만 남긴다(순서 유지)."""
    seen: set[str] = set()
    cleaned = []
    for raw in names:
        name = normalize_name(raw)
        key = name.casefold()
        if name and key not in seen:
            seen.add(key)
            cleaned.append(name)
    return cleaned


def resolve_tags(db: Session, names: list[str]) -> list[Tag]:
    """이름 → 태그(없으면 만든다, 커밋은 호출자). 두 사람이 같은 새 이름을 동시에 저장하면 한쪽이 고유 제약에
    걸리므로 그 태그만 savepoint로 되돌리고 먼저 만든 것을 다시 읽는다."""
    cleaned = clean_names(names)
    if not cleaned:
        return []
    keys = [name.casefold() for name in cleaned]
    found = {tag.name_key: tag for tag in db.scalars(select(Tag).where(Tag.name_key.in_(keys)))}
    for name, key in zip(cleaned, keys, strict=True):
        if key in found:
            continue
        try:
            with db.begin_nested():
                tag = Tag(name=name, name_key=key)
                db.add(tag)
            found[key] = tag
        except IntegrityError:
            found[key] = db.scalars(select(Tag).where(Tag.name_key == key)).one()
    return [found[key] for key in keys]


def same_tags(a: list[Tag], b: list[Tag]) -> bool:
    return {tag.id for tag in a} == {tag.id for tag in b}


def list_tags(db: Session) -> list[dict]:
    """모든 태그와 붙은 거래 수(환불 제외 — 지출 묶음 건수와 같은 기준)·반복거래 수(끈 것 포함 — 삭제·합치기가 함께
    옮기고 떼므로), 이름순."""
    is_refund = (Transaction.type == "expense") & (Transaction.amount < 0)
    counted = and_(Transaction.id == transaction_tags.c.transaction_id, ~is_refund)
    rows = db.execute(
        select(Tag, func.count(Transaction.id))
        .outerjoin(transaction_tags, transaction_tags.c.tag_id == Tag.id)
        .outerjoin(Transaction, counted)
        .group_by(Tag.id)
        .order_by(Tag.name, Tag.id)
    ).all()
    recurring = dict(
        db.execute(
            select(recurring_expense_tags.c.tag_id, func.count()).group_by(recurring_expense_tags.c.tag_id)
        ).all()
    )
    return [
        {"id": tag.id, "name": tag.name, "transaction_count": count, "recurring_count": recurring.get(tag.id, 0)}
        for tag, count in rows
    ]


def summary(db: Session, date_from: date | None = None, date_to: date | None = None) -> list[dict]:
    """기간(비우면 전체 기간) 안 태그별 합 — 지출 순액(환불 차감, 저축·투자 제외 — 가계부 지출과 같은 기준)·저축·투자·
    수입·건수(환불 제외). 그 기간에 붙은 거래가 없는 태그는 뺀다. 지출 큰 순.

    한 거래가 태그 여럿을 가지면 각 태그에 모두 더한다(태그끼리 합치면 겹친다 — 태그는 가로지르는 묶음이다)."""
    savings = is_savings_transaction()
    is_refund = (Transaction.type == "expense") & (Transaction.amount < 0)
    expense = func.sum(case(((Transaction.type == "expense") & not_(savings), Transaction.amount), else_=0))
    saved = func.sum(case(((Transaction.type == "expense") & savings, Transaction.amount), else_=0))
    income = func.sum(case((Transaction.type == "income", Transaction.amount), else_=0))
    count = func.count(case((not_(is_refund), Transaction.id)))
    query = (
        select(Tag.id, Tag.name, expense, saved, income, count)
        .join(transaction_tags, transaction_tags.c.tag_id == Tag.id)
        .join(Transaction, Transaction.id == transaction_tags.c.transaction_id)
        .group_by(Tag.id, Tag.name)
    )
    if date_from is not None:
        query = query.where(Transaction.transaction_date >= date_from)
    if date_to is not None:
        query = query.where(Transaction.transaction_date <= date_to)
    rows = [
        {"id": tag_id, "name": name, "expense": e or 0, "savings": s or 0, "income": i or 0, "transaction_count": c}
        for tag_id, name, e, s, i, c in db.execute(query).all()
    ]
    return sorted(rows, key=lambda r: (-r["expense"], r["name"]))


def _get(db: Session, tag_id: int) -> Tag:
    tag = db.get(Tag, tag_id)
    if tag is None:
        raise TagNotFoundError("태그를 찾을 수 없습니다.")
    return tag


def rename_tag(db: Session, tag_id: int, name: str) -> Tag:
    """다른 태그와 같은 이름이면 409 — 둘을 하나로 만들려면 합치기를 쓴다(조용히 합치면 되돌릴 수 없다)."""
    tag = _get(db, tag_id)
    cleaned = normalize_name(name)
    if not cleaned:
        raise InvalidTagNameError("태그 이름을 입력해 주세요.")
    key = cleaned.casefold()
    other = db.scalars(select(Tag).where(Tag.name_key == key, Tag.id != tag_id)).first()
    if other is not None:
        raise TagNameConflictError(f"'{other.name}' 태그가 이미 있어요. 하나로 만들려면 합치기를 써 주세요.")
    tag.name, tag.name_key = cleaned, key
    db.commit()
    db.refresh(tag)
    return tag


def merge_tag(db: Session, source_id: int, target_id: int) -> Tag:
    """`source` 태그가 붙은 거래·반복거래에 `target`을 붙이고(이미 있으면 그대로) `source`를 지운다."""
    if source_id == target_id:
        raise InvalidTagNameError("같은 태그로는 합칠 수 없습니다.")
    source = _get(db, source_id)
    target = _get(db, target_id)
    for table, owner in _LINK_TABLES:
        owner_col = table.c[owner]
        already = select(owner_col).where(table.c.tag_id == target.id)
        db.execute(
            insert(table).from_select(
                [owner, "tag_id"],
                select(owner_col, target.id).where(table.c.tag_id == source.id, owner_col.not_in(already)),
            )
        )
    _delete_links(db, source.id)
    db.delete(source)
    db.commit()
    db.expire_all()  # 거래의 tags 관계가 옛 연결을 들고 있지 않게
    return db.get(Tag, target_id)


def delete_tag(db: Session, tag_id: int) -> None:
    """태그를 지운다 — 거래·반복거래는 그대로 두고 연결만 사라진다."""
    tag = _get(db, tag_id)
    _delete_links(db, tag.id)
    db.delete(tag)
    db.commit()
    db.expire_all()


# 막 만든 태그는 정리하지 않는다 — 다른 요청이 `resolve_tags`로 만들고 아직 거래에 잇기 전일 수 있다
UNUSED_TAG_GRACE = timedelta(days=1)


def purge_unused(db: Session, *, now: datetime) -> int:
    """거래·반복거래 어디에도 안 붙은 태그를 지운다(daily-due-date-check, 멱등) — 오타로 만들었다 고친 태그가 자동완성에
    계속 남지 않게. 지운 거래를 되살리면 이름으로 다시 만들므로(`transaction_trash_service`) 잃는 것이 없다."""
    in_use = [select(table.c.tag_id) for table, _ in _LINK_TABLES]
    count = (
        db.query(Tag)
        .filter(Tag.created_at < now - UNUSED_TAG_GRACE, *(Tag.id.not_in(used) for used in in_use))
        .delete(synchronize_session=False)
    )
    db.commit()
    return count


def _delete_links(db: Session, tag_id: int) -> None:
    # FK가 CASCADE지만 SQLite 테스트·ORM 세션 상태와 무관하게 명시적으로 지운다.
    for table, _ in _LINK_TABLES:
        db.execute(delete(table).where(table.c.tag_id == tag_id))
