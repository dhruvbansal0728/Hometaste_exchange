from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Integer,
                        String, TypeDecorator, UniqueConstraint, Uuid)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column as col


def now():
    return datetime.now(timezone.utc)


def uid():
    return str(uuid4())


class UTC(TypeDecorator):
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.utcoffset() is None:
            raise ValueError("UTC offset required")
        return value.astimezone(timezone.utc)

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=timezone.utc) if value and not value.tzinfo else value


class Base(DeclarativeBase):
    id: Mapped[str] = col(Uuid(as_uuid=False), primary_key=True, default=uid)
    created: Mapped[datetime] = col(UTC, default=now)
    origin: Mapped[str] = col(default="SIMULATED")


def ref(table, nullable=False):
    return col(Uuid(as_uuid=False), ForeignKey(table + ".id"), nullable=nullable, index=True)


class User(Base):
    __tablename__ = "users"
    role: Mapped[str]
    name: Mapped[str]


class Dish(Base):
    __tablename__ = "dishes"
    source = ref("users")
    name: Mapped[str]
    portion: Mapped[str]
    allergens: Mapped[str]
    description: Mapped[str]
    art: Mapped[str]


class Recipe(Base):
    __tablename__ = "recipes"
    dish = ref("dishes")
    version: Mapped[int]
    document: Mapped[str]
    status: Mapped[str] = col(default="PENDING")
    __table_args__ = (UniqueConstraint("dish", "version"),)


class Slot(Base):
    __tablename__ = "slots"
    host = ref("users")
    starts = col(UTC, nullable=False)
    ends = col(UTC, nullable=False)
    capacity: Mapped[int]
    used: Mapped[int] = col(default=0)
    __table_args__ = (CheckConstraint("used >= 0 AND used <= capacity"),)


class Permission(Base):
    __tablename__ = "permissions"
    dish = ref("dishes")
    host = ref("users")
    scope: Mapped[str]
    version: Mapped[int]
    starts = col(UTC, nullable=False)
    ends = col(UTC, nullable=False)
    royalty_bps: Mapped[int]
    status: Mapped[str] = col(default="ACTIVE")
    __table_args__ = (UniqueConstraint("dish", "version"),
                      CheckConstraint("royalty_bps BETWEEN 0 AND 10000 AND ends > starts"))


class Cost(Base):
    __tablename__ = "costs"
    host = ref("users")
    dish = ref("dishes")
    ingredients: Mapped[int]
    packaging: Mapped[int]
    labour: Mapped[int]
    wastage: Mapped[int]
    setup: Mapped[int]
    expires = col(UTC, nullable=False)


class Launch(Base):
    __tablename__ = "launches"
    recipe = ref("recipes")
    slot = ref("slots")
    permission = ref("permissions", True)
    cost = ref("costs", True)
    catchment: Mapped[str]
    occasion: Mapped[str]
    launch_kind: Mapped[str]
    status: Mapped[str] = col(default="DRAFT")
    food: Mapped[int]
    fee: Mapped[int | None]
    tax: Mapped[int | None]
    stock: Mapped[int]
    used: Mapped[int] = col(default=0)
    minimum: Mapped[int] = col(default=1)
    budget: Mapped[int | None]
    approved: Mapped[bool] = col(default=False)
    spent: Mapped[int] = col(default=0)
    __table_args__ = (CheckConstraint("used BETWEEN 0 AND stock"),
                      CheckConstraint("spent >= 0 AND (budget IS NULL OR spent <= budget)"))


class Interest(Base):
    __tablename__ = "interests"
    launch = ref("launches")
    student = ref("users")
    active: Mapped[bool] = col(default=True)
    __table_args__ = (UniqueConstraint("launch", "student"),)


class Choice(Base):
    __tablename__ = "choices"
    launch = ref("launches")
    student = ref("users")
    option: Mapped[str]
    alternatives = col(JSON, nullable=False)


class Quote(Base):
    __tablename__ = "quotes"
    student = ref("users")
    launch = ref("launches")
    permission = ref("permissions")
    cost = ref("costs")
    food: Mapped[int]
    fee: Mapped[int]
    tax: Mapped[int]
    rate: Mapped[int]
    exposure: Mapped[int]
    expires = col(UTC, nullable=False)


class Hold(Base):
    __tablename__ = "holds"
    quote = ref("quotes")
    expires = col(UTC, nullable=False)
    status: Mapped[str] = col(default="HELD")
    __table_args__ = (UniqueConstraint("quote"),)


class Order(Base):
    __tablename__ = "orders"
    hold = ref("holds")
    status: Mapped[str]
    payment: Mapped[str]
    __table_args__ = (UniqueConstraint("hold"),)


class Feedback(Base):
    __tablename__ = "feedback"
    order_id = ref("orders")
    scores = col(JSON, nullable=False)
    __table_args__ = (UniqueConstraint("order_id"),)


class Ticket(Base):
    __tablename__ = "tickets"
    order_id = ref("orders")
    message: Mapped[str]


class Statement(Base):
    __tablename__ = "statements"
    source = ref("users")
    status: Mapped[str] = col(default="DRAFT")


class Refund(Base):
    __tablename__ = "refunds"
    order_id = ref("orders")
    event: Mapped[str] = col(unique=True)
    food: Mapped[int]
    fee: Mapped[int]


class Entry(Base):
    __tablename__ = "entries"
    statement = ref("statements")
    order_id = ref("orders")
    event: Mapped[str] = col(unique=True)
    amount: Mapped[int]
    reason: Mapped[str]


class Replay(Base):
    __tablename__ = "replays"
    actor = ref("users")
    action: Mapped[str]
    key: Mapped[str]
    payload = col(JSON, nullable=False)
    response = col(JSON, nullable=False)
    __table_args__ = (UniqueConstraint("actor", "action", "key"),)


class Audit(Base):
    __tablename__ = "audit"
    actor: Mapped[str]
    entity: Mapped[str]
    record_id: Mapped[str]
    change: Mapped[str]
    details = col(JSON, nullable=False)
