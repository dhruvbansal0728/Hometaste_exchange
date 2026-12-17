from contextlib import contextmanager
from uuid import UUID

from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import create_engine, event, inspect, select
from sqlalchemy.orm import Session

from .models import Audit, User, uid


def engine_for(path):
    engine = create_engine("sqlite:///" + str(path), connect_args={"timeout": 15, "check_same_thread": False})

    @event.listens_for(engine, "connect")
    def setup(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
    return engine


engine = engine_for(".local/home.db")


def migrate(target):
    config = Config()
    config.set_main_option("script_location", "migrations")
    with target.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")


@contextmanager
def transaction(target=None, actor="system", write=True):
    with Session(target or engine, expire_on_commit=False) as db, db.begin():
        if db.get_bind().dialect.name == "sqlite":
            db.connection().exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")
        db.info["actor"] = actor
        yield db


def row(obj, *omit):
    return jsonable_encoder({c.name: getattr(obj, c.name) for c in obj.__table__.columns if c.name not in omit})


def audit(db, obj, change, details):
    db.add(Audit(actor=db.info["actor"], entity=obj.__tablename__, record_id=obj.id,
                 change=change, details=jsonable_encoder(details)))


@event.listens_for(Session, "before_flush")
def track(db, *_):
    for obj in list(db.new) + list(db.dirty):
        if isinstance(obj, Audit) or not db.is_modified(obj):
            continue
        obj.id = obj.id or uid()
        changes = {attr.key: attr.value for attr in inspect(obj).attrs
                   if attr.history.has_changes() and attr.key not in
                   ("document", "message", "response", "payload", "alternatives", "key")}
        audit(db, obj, "create" if obj in db.new else "update", changes)


def require(ok, reason, status=409):
    if not ok:
        raise HTTPException(status, reason)


def get(db, model, key):
    try:
        key = str(UUID(str(key)))
    except ValueError:
        raise HTTPException(404, "NOT_FOUND")
    obj = db.get(model, key)
    require(obj, "NOT_FOUND", 404)
    return obj


def identity(db, actor, roles):
    user = get(db, User, actor)
    require(user.role in roles.split(), "ROLE_DENIED", 403)
    db.info["actor"] = user.id
    return user


def owned(obj, owner, user):
    require(owner == user.id, "NOT_FOUND", 404)
    return obj


def all_rows(db, model, *where):
    return db.scalars(select(model).where(*where).order_by(model.created, model.id)).all()


def save(db, obj):
    db.add(obj)
    db.flush()
    return obj
