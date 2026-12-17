from fastapi import APIRouter, Header
from . import checkout as service
from .contracts import Target, Payment, Resolution, Support, Rating
from .access import order_context
from .db import row


def routes(auth):
    api = APIRouter(prefix="/api")
    student = auth("student")

    @api.post("/quotes")
    def quote(body: Target, ctx=student):
        return service.quote(*ctx, body.id)

    @api.post("/reservations")
    def reserve(body: Target, idempotency_key: str = Header(), ctx=student):
        return service.reserve(*ctx, body, idempotency_key)

    @api.post("/orders")
    def pay(body: Payment, idempotency_key: str = Header(), ctx=student):
        return service.pay(*ctx, body, idempotency_key)

    @api.get("/orders/{key}")
    def order(key: str, ctx=auth("host student ops")):
        return row(order_context(*ctx, key)[0])

    @api.post("/resolve")
    def resolve(body: Resolution, idempotency_key: str = Header(), ctx=student):
        return service.resolve(*ctx, body, idempotency_key)

    @api.post("/orders/{key}/cancel")
    def cancel(key: str, ctx=student):
        return service.cancel(*ctx, key)

    @api.post("/orders/{key}/feedback")
    def feedback(key: str, body: Rating, ctx=student):
        return service.comment(*ctx, key, body)

    @api.post("/orders/{key}/support")
    def support(key: str, body: Support, ctx=student):
        return service.comment(*ctx, key, body, True)

    return api
