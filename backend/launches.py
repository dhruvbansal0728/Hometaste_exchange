from datetime import timedelta
from typing import Annotated, Literal

from pydantic import Field
from sqlalchemy import select, func, update
from .access import parts, recipe_doc, scoped_launch
from .contracts import Input, Money, Rate, Target, Text
from .checkout import available, conditions, variable, expire
from .db import get, owned, require, row, save, audit, all_rows
from .ledger import royalty
from .models import Cost, Hold, Interest, Launch, Permission, Quote, Recipe, Slot, now


class Scenario(Input):
    price: Money = 12000
    fees: Money = 2500
    host: Money = 6500
    commission: Rate = 1500
    royalty: Rate = 500
    delivery: Money = 3000
    payment: Money = 400
    support: Money = 200
    share: Rate = 6000
    overhead: Money = 500000
    setup: Money = 2500000
    volume: Annotated[int, Field(strict=True, ge=0, le=1_000_000)] = 600


def economics(s):
    commission = royalty(s.price, s.commission)
    source = royalty(s.price, s.royalty)
    host = s.price - commission - source - s.host
    platform = commission + s.fees - s.delivery - s.payment - s.support
    effective = royalty(platform, s.share)
    monthly = s.volume * effective - s.overhead
    return dict(inputs=s.model_dump(), source=source, host=host, platform=platform, effective=effective,
                breakeven=(s.overhead+effective-1)//effective if effective > 0 else None,
                monthly=monthly, payback=round(s.setup/monthly, 2) if monthly > 0 else None)


def demand(db, launch):
    return db.scalar(select(func.count()).select_from(Interest).filter_by(launch=launch.id, active=True))


def evaluate(db, launch):
    t = now()
    expire(db, t)
    _, slot = parts(db, launch)
    reasons = conditions(db, launch, t)
    cost = db.get(Cost, launch.cost) if launch.cost else None
    p = db.get(Permission, launch.permission) if launch.permission else None
    capacity = available(launch, slot)
    if capacity < 1:
        reasons.append("INSUFFICIENT_CAPACITY")
    count = demand(db, launch)
    if count < launch.minimum:
        reasons.append("DEMAND_BELOW_MINIMUM")
    host = None
    exposure = variable(cost) if cost else 0
    if cost and p:
        host = economics(Scenario(price=launch.food, host=exposure, royalty=p.royalty_bps))["host"]
        if host < 0:
            reasons.append("NEGATIVE_HOST_CONTRIBUTION")
    held = db.scalar(select(func.coalesce(func.sum(Quote.exposure), 0)).join(Hold, Hold.quote == Quote.id)
                     .where(Quote.launch == launch.id, Hold.status == "HELD"))
    if launch.launch_kind == "LEARNING_PILOT":
        if not launch.approved or not launch.budget:
            reasons.append("LEARNING_BUDGET_UNFUNDED")
        elif launch.spent + exposure > launch.budget:
            reasons.append("LEARNING_BUDGET_EXCEEDED")
    return dict(reasons=reasons, capacity=capacity, demand=count, host_contribution=host,
                exposure=exposure, held=held, committed=launch.spent-held)


class LaunchAction(Target):
    action: Literal["OPEN", "PAUSED", "CLOSED"]


def transition(db, user, body):
    l = scoped_launch(db, user, body.id)
    if user.role == "source":
        require(body.action == "PAUSED", "ROLE_DENIED", 403)
    allowed = {"OPEN": ("DRAFT","PAUSED","RESEARCH"), "PAUSED": ("OPEN",),
               "CLOSED": ("DRAFT","OPEN","PAUSED","RESEARCH")}
    require(l.status in allowed[body.action], "INVALID_TRANSITION")
    if body.action == "OPEN":
        check = evaluate(db, l)
        require(not check["reasons"], check["reasons"])
    l.status = body.action
    return row(l)


class Permit(Target):
    scope: Text
    days: Annotated[int, Field(ge=1, le=3650, strict=True)]
    royalty_bps: Rate


def mutable(db, user, key):
    l = scoped_launch(db, user, key)
    require(l.status not in ("CLOSED", "OPEN"), "PAUSE_BEFORE_EDIT")
    return l


def permit(db, user, body):
    launch = mutable(db, user, body.id)
    dish, slot = parts(db, launch)
    v = db.scalar(select(func.max(Permission.version)).filter_by(dish=dish.id)) or 0
    t = now()
    p = save(db, Permission(dish=dish.id, host=slot.host, starts=t, ends=t+timedelta(days=body.days),
                            scope=body.scope, royalty_bps=body.royalty_bps, version=v+1))
    launch.permission = p.id
    return row(p)


def suspend(db, user, key):
    launch = scoped_launch(db, user, key)
    p = get(db, Permission, launch.permission)
    p.status = "SUSPENDED"
    for item in all_rows(db, Launch, Launch.permission == p.id, Launch.status == "OPEN"):
        item.status = "PAUSED"
    return row(p)


class Decision(Target):
    status: Literal["APPROVED","REJECTED"]


def decide(db, user, body):
    recipe = recipe_doc(db, user, body.id)
    require(recipe.status == "PENDING", "ALREADY_REVIEWED")
    recipe.status = body.status
    return row(recipe)


class Assign(Target):
    recipe: Text


def assign(db, user, body):
    launch = mutable(db, user, body.id)
    recipe = recipe_doc(db, user, body.recipe)
    require(recipe.dish == parts(db, launch)[0].id and recipe.status == "APPROVED", "NO_QUALITY_APPROVAL")
    require(launch.used == 0, "EXISTING_COMMITMENTS")
    launch.recipe = recipe.id
    return row(launch)


class Estimate(Target):
    ingredients: Money
    packaging: Money
    labour: Money
    wastage: Money
    setup: Money
    days: Annotated[int, Field(ge=1, le=365, strict=True)]


def estimate(db, user, body):
    launch = mutable(db, user, body.id)
    dish, slot = parts(db, launch)
    cost = save(db, Cost(**body.model_dump(exclude={"id","days"}), host=slot.host, dish=dish.id,
                         expires=now()+timedelta(days=body.days)))
    launch.cost = cost.id
    return row(cost)


class Capacity(Target):
    capacity: Annotated[int, Field(ge=0, le=10000, strict=True)]


def capacity(db, user, body):
    expire(db, now())
    slot = get(db, Slot, body.id)
    owned(slot, slot.host, user)
    result = db.execute(update(Slot).where(Slot.id == slot.id, Slot.used <= body.capacity)
                        .values(capacity=body.capacity).execution_options(synchronize_session=False))
    require(result.rowcount, "BELOW_HELD_AND_COMMITTED")
    db.refresh(slot)
    audit(db, slot, "capacity", {"capacity": slot.capacity})
    return row(slot)


class Budget(Target):
    cap: Money


def fund(db, user, body):
    l = mutable(db, user, body.id)
    require(l.launch_kind == "LEARNING_PILOT" and body.cap >= l.spent and body.cap > 0, "INVALID_BUDGET")
    l.approved, l.budget = True, body.cap
    return row(l)
