from typing import Literal

from sqlalchemy import select
from .access import parts
from .db import all_rows, get, row, save, require
from .models import (User, Launch, Slot, Dish, Order, Hold, Quote, Interest, Feedback, Ticket,
                     Cost, Recipe, Permission, Audit, Choice, Refund, now)
from .checkout import available, conditions, variable
from .contracts import Target
from .ledger import reconcile, statements
from .launches import demand, evaluate


class Register(Target):
    active: bool


def register(db, user, body):
    l = get(db, Launch, body.id)
    interest = db.scalar(select(Interest).filter_by(student=user.id, launch=l.id))
    require(l.status == "RESEARCH" or (interest and not body.active), "NOT_RESEARCH")
    if not interest:
        interest = Interest(student=user.id, launch=l.id)
    interest.active = body.active
    return row(save(db, interest))


def listing(db, user, l):
    dish, slot = parts(db, l)
    base = dict(id=l.id, origin=l.origin, status=l.status, launch_kind=l.launch_kind, food=l.food,
                fee=l.fee, tax=l.tax, catchment=l.catchment, occasion=l.occasion, dish=row(dish),
                source=get(db, User, dish.source).name, host=get(db, User, slot.host).name,
                starts=slot.starts, ends=slot.ends, remaining=available(l, slot))
    if user.role == "student":
        interest = db.scalar(select(Interest).filter_by(student=user.id, launch=l.id, active=True))
        choice = db.scalar(select(Choice).filter_by(student=user.id, launch=l.id).order_by(Choice.created.desc()))
        if l.launch_kind == "LEARNING_PILOT" and l.cost:
            unit = variable(get(db, Cost, l.cost))
            if unit:
                base["remaining"] = min(base["remaining"], ((l.budget or 0)-l.spent)//unit)
        return dict(**base, interested=bool(interest), choice=choice.option if choice else None)
    base.update(recipe=l.recipe, version=get(db, Recipe,l.recipe).version, used=l.used, stock=l.stock)
    if user.role in ("source","ops"):
        base.update(permission=row(get(db, Permission, l.permission)) if l.permission else None,
                    demand=demand(db,l), minimum=l.minimum)
    if user.role in ("ops","host"):
        base["cost"] = row(get(db, Cost, l.cost)) if l.cost else None
    if user.role == "ops":
        base.update(check=evaluate(db, l), approved=l.approved, budget=l.budget, spent=l.spent)
    return base


def production(db, user):
    query = (select(Order, Quote, Launch).join(Hold, Hold.id == Order.hold)
             .join(Quote, Quote.id == Hold.quote).join(Launch, Launch.id == Quote.launch)
             .join(Slot, Slot.id == Launch.slot).order_by(Order.created.desc()))
    if user.role == "student":
        query = query.where(Quote.student == user.id)
    if user.role == "host":
        query = query.where(Slot.host == user.id, Order.payment == "SUCCESS")
    result = []
    for o, q, l in db.execute(query):
        dish, slot = parts(db, l)
        info = dict(**row(o,"hold"), dish=dish.name, starts=slot.starts, ends=slot.ends,
                    host=get(db,User,slot.host).name, art=dish.art)
        if user.role != "host":
            info.update(food=q.food, fee=q.fee, tax=q.tax,
                        feedback=[r.scores for r in all_rows(db,Feedback,Feedback.order_id==o.id)],
                        tickets=[row(r) for r in all_rows(db,Ticket,Ticket.order_id==o.id)],
                        refunds=[row(r) for r in all_rows(db,Refund,Refund.order_id==o.id)])
        result.append(info)
    return result


def workspace(db, user):
    role = user.role
    query = (select(Launch).join(Slot, Slot.id == Launch.slot).join(Recipe, Recipe.id == Launch.recipe)
             .join(Dish, Dish.id == Recipe.dish).order_by(Launch.created))
    if role == "student":
        query = query.where(Launch.status.in_(["OPEN","RESEARCH"]))
    if role == "source":
        query = query.where(Dish.source == user.id)
    if role == "host":
        query = query.where(Slot.host == user.id)
    launches = [listing(db,user,l) for l in db.scalars(query).all()
                if role != "student" or l.status != "OPEN" or not conditions(db,l,now())]
    result = dict(launches=launches, server_time=now())
    if role != "source":
        result["orders"] = production(db,user)
    if role == "student":
        result["holds"] = [dict(**row(h), launch=q.launch, food=q.food, fee=q.fee, tax=q.tax)
            for h,q in db.execute(select(Hold,Quote).join(Quote,Quote.id == Hold.quote)
            .where(Quote.student==user.id, Hold.status=="HELD", Hold.expires>now(),
                   ~Hold.id.in_(select(Order.hold))))]
    if role == "source":
        ids = select(Dish.id).where(Dish.source == user.id)
        result["recipes"] = [row(r) for r in all_rows(db,Recipe,Recipe.dish.in_(ids))]
        result["permissions"] = [row(p) for p in all_rows(db,Permission,Permission.dish.in_(ids))]
    if role == "host":
        result["slots"] = [row(s) for s in all_rows(db,Slot,Slot.host==user.id)]
    if role in ("ops","source"):
        result["statements"] = statements(db,user)
    if role == "ops":
        result["reconciliation"] = reconcile(db,user)
        result["audit"] = [row(a) for a in db.scalars(select(Audit).order_by(Audit.created.desc()))]
        result["choices"] = [row(c) for c in all_rows(db,Choice)]
    return result
