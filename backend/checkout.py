from datetime import timedelta

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select, update
from .access import order_context, scoped_launch, parts
from .db import all_rows, audit, get, owned, require, row, save
from .models import (Cost, Feedback, Hold, Launch, Order, Permission, Quote, Recipe, Replay,
                     Slot, Ticket, now)


def once(db, user, action, key, body, run):
    require(key and key.strip() and len(key) <= 120, "IDEMPOTENCY_KEY_REQUIRED", 422)
    payload = body.model_dump(mode="json")
    prior = db.scalar(select(Replay).filter_by(actor=user.id, action=action, key=key))
    if prior:
        require(prior.payload == payload, "IDEMPOTENCY_CONFLICT")
        return prior.response
    response = jsonable_encoder(run())
    save(db, Replay(actor=user.id, action=action, key=key, payload=payload, response=response))
    return response


def variable(cost):
    return cost.ingredients + cost.labour + cost.packaging + cost.wastage


def available(launch, slot):
    return min(launch.stock - launch.used, slot.capacity - slot.used)


def conditions(db, l, t):
    dish, slot = parts(db, l)
    p = db.get(Permission, l.permission) if l.permission else None
    cost = db.get(Cost, l.cost) if l.cost else None
    reasons = []
    if l.fee is None or l.tax is None:
        reasons.append("PRICING_INCOMPLETE")
    if not p:
        reasons.append("PERMISSION_MISSING")
    elif p.status != "ACTIVE":
        reasons.append("PERMISSION_SUSPENDED")
    elif p.ends <= t or p.ends < slot.ends:
        reasons.append("PERMISSION_EXPIRED")
    elif p.starts > t or (p.scope, p.dish, p.host) != (l.catchment, dish.id, slot.host):
        reasons.append("PERMISSION_OUT_OF_SCOPE")
    if get(db, Recipe, l.recipe).status != "APPROVED":
        reasons.append("NO_QUALITY_APPROVAL")
    if not cost or cost.expires <= t or (cost.dish, cost.host) != (dish.id, slot.host):
        reasons.append("QUOTE_EXPIRED")
    if slot.ends <= t:
        reasons.append("SLOT_CLOSED")
    return reasons


def valid(db, l, q, t):
    errors = conditions(db, l, t)
    if l.status != "OPEN":
        errors.append("LAUNCH_NOT_OPEN")
    if q and (l.permission, l.cost, l.food, l.fee, l.tax) != (q.permission, q.cost, q.food, q.fee, q.tax):
        errors.append("QUOTE_CHANGED")
    return errors


def quote(db, user, key):
    l = scoped_launch(db, user, key)
    t = now()
    errors = valid(db, l, None, t)
    if errors:
        require(False, errors[0])
    exposure = variable(get(db, Cost, l.cost)) if l.launch_kind == "LEARNING_PILOT" else 0
    item = save(db, Quote(student=user.id, launch=l.id, permission=l.permission, cost=l.cost,
                          food=l.food, fee=l.fee, tax=l.tax, rate=get(db, Permission, l.permission).royalty_bps,
                          exposure=exposure, expires=t+timedelta(minutes=5)))
    return row(item, "rate", "cost", "permission", "exposure")


def adjust(db, obj, delta, exposure=0):
    criteria = [type(obj).id == obj.id]
    values = {"used": type(obj).used + delta}
    if isinstance(obj, Launch):
        criteria.append(Launch.used + delta <= Launch.stock)
        if exposure:
            values["spent"] = Launch.spent + exposure * delta
            if delta > 0:
                criteria.extend([Launch.approved.is_(True), Launch.spent + exposure <= Launch.budget])
    else:
        criteria.append(Slot.used + delta <= Slot.capacity)
    changed = db.execute(update(type(obj)).where(*criteria).values(**values)
                         .execution_options(synchronize_session=False)).rowcount
    if not changed:
        return False
    db.refresh(obj)
    audit(db, obj, "allocate" if delta == 1 else "release",
          {"used": obj.used, "budget_delta": delta * exposure})
    return True


def acquire(db, l, q):
    # A savepoint lets late payment reversals commit even when the second update fails.
    with db.begin_nested() as nested:
        if not adjust(db, l, 1, q.exposure):
            return "BUDGET_EXCEEDED" if l.stock > l.used and q.exposure else "CAPACITY_UNAVAILABLE"
        if not adjust(db, get(db, Slot, l.slot), 1):
            nested.rollback()
            db.expire(l)
            return "CAPACITY_UNAVAILABLE"
    return None


def release(db, h, q, l, state):
    if h.status in ("HELD", "COMMITTED"):
        adjust(db, l, -1, q.exposure)
        adjust(db, get(db, Slot, l.slot), -1)
        h.status = state


def expire(db, t):
    for h in all_rows(db, Hold, Hold.status == "HELD", Hold.expires <= t):
        q = get(db, Quote, h.quote)
        release(db, h, q, get(db, Launch, q.launch), "EXPIRED")
    db.flush()


def reserve(db, user, body, key):
    def run():
        q = get(db, Quote, body.id)
        owned(q, q.student, user)
        t = now()
        expire(db, t)
        require(q.expires > t, "QUOTE_EXPIRED")
        require(not db.scalar(select(Hold.id).filter_by(quote=q.id)), "QUOTE_USED")
        l = get(db, Launch, q.launch)
        errors = valid(db, l, q, t)
        if errors:
            require(False, errors[0])
        error = acquire(db, l, q)
        require(not error, error)
        return row(save(db, Hold(quote=q.id, expires=t+timedelta(minutes=2))))
    return once(db, user, "reserve", key, body, run)


def finish(db, order, h, q, l, outcome):
    t = now()
    expire(db, t)
    if outcome == "FAILURE":
        release(db, h, q, l, "RELEASED")
        order.status, order.payment = "FAILED", "FAILURE"
    elif valid(db, l, q, t) or (h.status == "EXPIRED" and acquire(db, l, q)):
        release(db, h, q, l, "RELEASED")
        order.status = order.payment = "REVERSED"
    else:
        h.status = "COMMITTED"
        order.status, order.payment = "PAID", "SUCCESS"
    db.flush()
    return row(order)


def pay(db, user, body, key):
    def run():
        h = get(db, Hold, body.id)
        q = get(db, Quote, h.quote)
        owned(h, q.student, user)
        require(h.status == "HELD" and h.expires > now(), "HOLD_EXPIRED")
        require(not db.scalar(select(Order.id).filter_by(hold=h.id)), "PAYMENT_EXISTS")
        l = get(db, Launch, q.launch)
        errors = valid(db, l, q, now())
        if errors:
            require(False, errors[0])
        o = save(db, Order(hold=h.id, status="PENDING", payment=body.outcome))
        if body.outcome == "DELAYED":
            h.expires = min(h.expires, now()+timedelta(seconds=5))
        if body.outcome in ("DELAYED", "UNKNOWN"):
            return row(o)
        return finish(db, o, h, q, l, body.outcome)
    return once(db, user, "order", key, body, run)


def resolve(db, user, body, key):
    def run():
        o, h, q, l = order_context(db, user, body.id)
        require(o.payment == "UNKNOWN", "INVALID_TRANSITION")
        return finish(db, o, h, q, l, body.outcome)
    return once(db, user, "resolve", key, body, run)


def tick(db):
    t = now()
    expire(db, t)
    for o in db.scalars(select(Order).join(Hold, Hold.id == Order.hold).where(
            Order.payment == "DELAYED", Hold.expires <= t, Hold.status == "EXPIRED")).all():
        h = get(db, Hold, o.hold)
        if t >= h.expires + timedelta(seconds=3):
            q = get(db, Quote, h.quote)
            finish(db, o, h, q, get(db, Launch, q.launch), "SUCCESS")


def cancel(db, user, key):
    o, h, q, l = order_context(db, user, key)
    require(o.status == "PAID", "CANNOT_CANCEL")
    release(db, h, q, l, "RELEASED")
    o.status, o.payment = "CANCELLED", "REVERSED"
    return row(o)


def comment(db, user, key, body, support=False):
    o, *_ = order_context(db, user, key)
    if support:
        return row(save(db, Ticket(order_id=o.id, message=body.message)))
    require(o.status == "DELIVERED", "NOT_DELIVERED")
    require(not db.scalar(select(Feedback.id).filter_by(order_id=o.id)), "ALREADY_RATED")
    return row(save(db, Feedback(order_id=o.id, scores=body.model_dump())))
