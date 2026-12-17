from sqlalchemy import select
from .db import get, owned, require
from .models import Dish, Recipe, Order, Slot, Launch, Quote, Hold, Permission, now


def parts(db, launch):
    recipe = get(db, Recipe, launch.recipe)
    return get(db, Dish, recipe.dish), get(db, Slot, launch.slot)


def scoped_launch(db, user, key):
    launch = get(db, Launch, key)
    dish, slot = parts(db, launch)
    if user.role == "student":
        require(launch.status in ("OPEN", "RESEARCH"), "NOT_FOUND", 404)
    elif user.role == "source":
        owned(launch, dish.source, user)
    elif user.role == "host":
        owned(launch, slot.host, user)
    else:
        require(user.role == "ops", "ROLE_DENIED", 403)
    return launch


def recipe_doc(db, user, key):
    recipe = get(db, Recipe, key)
    if user.role == "source":
        return owned(recipe, get(db, Dish, recipe.dish).source, user)
    require(user.role == "host", "ROLE_DENIED", 403)
    allowed = db.scalar(select(Launch.id).join(Slot, Slot.id == Launch.slot)
        .join(Permission, Permission.id == Launch.permission).where(
            Launch.recipe == key, Slot.host == user.id, Launch.status == "OPEN",
            Permission.host == user.id, Permission.dish == recipe.dish,
            Permission.scope == Launch.catchment, Permission.status == "ACTIVE",
            Permission.starts <= now(), Permission.ends >= Slot.ends, Slot.ends > now()))
    require(allowed and recipe.status == "APPROVED", "NOT_FOUND", 404)
    return recipe


def order_context(db, user, key):
    order = get(db, Order, key)
    hold = get(db, Hold, order.hold)
    quote = get(db, Quote, hold.quote)
    launch = get(db, Launch, quote.launch)
    if user.role == "student":
        owned(order, quote.student, user)
    elif user.role == "host":
        owned(order, get(db, Slot, launch.slot).host, user)
        require(order.payment == "SUCCESS", "NOT_FOUND", 404)
    else:
        require(user.role == "ops", "ROLE_DENIED", 403)
    return order, hold, quote, launch
