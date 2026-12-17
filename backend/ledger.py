import csv
from io import StringIO
from typing import Literal
from uuid import UUID

from sqlalchemy import select

from .access import order_context, parts
from .checkout import once
from .contracts import Target, Money
from .db import all_rows, get, require, row, save
from .models import Entry, Order, Refund, Statement


class ReturnFunds(Target):
    event: UUID
    food: Money
    fee: Money


class Move(Target):
    status: Literal["ACKNOWLEDGED", "READY", "DELIVERED"]


class Settle(Target):
    status: Literal["RECONCILED", "APPROVED"]


def royalty(eligible_food_paise, rate_bps):
    return (eligible_food_paise * rate_bps + 5000) // 10000


def totals(db, order):
    refunds = all_rows(db, Refund, Refund.order_id == order.id)
    return sum(r.food for r in refunds), sum(r.fee for r in refunds)


def balance(db, order_id):
    return sum(e.amount for e in all_rows(db, Entry, Entry.order_id == order_id))


def post(db, source, order, amount, event, reason):
    statement = db.scalar(select(Statement).filter_by(source=source, status="DRAFT"))
    if not statement:
        statement = save(db, Statement(source=source))
    save(db, Entry(statement=statement.id, order_id=order.id, amount=amount, event=event, reason=reason))


def advance(db, user, body):
    order, _, q, l = order_context(db, user, body.id)
    if order.status == body.status:
        return row(order)
    transitions = {"PAID": "ACKNOWLEDGED", "ACKNOWLEDGED": "READY", "READY": "DELIVERED"}
    require(transitions.get(order.status) == body.status, "INVALID_TRANSITION")
    order.status = body.status
    if order.status == "DELIVERED":
        post(db, parts(db, l)[0].source, order, royalty(q.food, q.rate), "delivery:"+order.id, "Fulfilment")
    return row(order)


def refund(db, user, body, key):
    def run():
        o, _, q, l = order_context(db, user, body.id)
        require(o.status == "DELIVERED", "NOT_DELIVERED")
        event = str(body.event)
        previous = db.scalar(select(Refund).filter_by(event=event))
        if previous:
            require((previous.order_id, previous.food, previous.fee) == (o.id, body.food, body.fee),
                    "EVENT_CONFLICT")
            return row(previous)
        food, fee = totals(db, o)
        require(body.food + body.fee > 0 and food+body.food <= q.food and fee+body.fee <= q.fee,
                "INVALID_REFUND")
        item = save(db, Refund(order_id=o.id, food=body.food, fee=body.fee, event=event))
        target = royalty(q.food-food-body.food, q.rate)
        adjustment = target - balance(db, o.id)
        if adjustment:
            post(db, parts(db, l)[0].source, o, adjustment, "refund:"+event, "Food refund")
        return row(item)
    return once(db, user, "refund", key, body, run)


def reconcile(db, user):
    records = []
    for o in all_rows(db, Order, Order.status == "DELIVERED"):
        _, _, q, _ = order_context(db, user, o.id)
        food, fee = totals(db, o)
        expected = royalty(q.food-food, q.rate)
        actual = balance(db, o.id)
        records.append(dict(order_id=o.id, origin=o.origin, food=q.food, fee=q.fee, rate_bps=q.rate,
                            food_refunded=food, fee_refunded=fee, expected=expected, recorded=actual,
                            difference=actual-expected))
    return records


def export(db, user):
    stream = StringIO()
    data = reconcile(db, user)
    fields = "order_id origin food fee rate_bps food_refunded fee_refunded expected recorded difference"
    writer = csv.DictWriter(stream, fields.split())
    writer.writeheader()
    writer.writerows(data)
    return stream.getvalue()


def statements(db, user):
    where = [] if user.role == "ops" else [Statement.source == user.id]
    result = []
    for s in all_rows(db, Statement, *where):
        entries = all_rows(db, Entry, Entry.statement == s.id)
        result.append(dict(**row(s), total=sum(e.amount for e in entries), entries=[row(e) for e in entries]))
    return result


def settle(db, user, body):
    s = get(db, Statement, body.id)
    require({"DRAFT":"RECONCILED", "RECONCILED":"APPROVED"}.get(s.status) == body.status,
            "INVALID_TRANSITION")
    require(all(not item["difference"] for item in reconcile(db, user)), "UNBALANCED")
    s.status = body.status
    return row(s)
