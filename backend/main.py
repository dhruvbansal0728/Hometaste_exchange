import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, Header
from fastapi.responses import PlainTextResponse

from . import db as database, purchases, checkout, ledger, views, provider
from . import launches as launch
from .access import recipe_doc
from .contracts import Target
from .db import all_rows, get, row, owned, identity
from .models import User, Slot


def sweep():
    with database.transaction(actor="worker") as db:
        checkout.tick(db)


@asynccontextmanager
async def lifespan(app):
    if getattr(app.state, "serverless", False):
        yield
        return

    async def worker():
        while True:
            await asyncio.sleep(2)
            await asyncio.to_thread(sweep)
    task = asyncio.create_task(worker())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def auth(roles, *, write=True):
    def check(x_demo_user: str = Header(...)):
        with database.transaction(actor=x_demo_user, write=write) as db:
            yield db, identity(db, x_demo_user, roles)
    return Depends(check, scope="function")


app.include_router(purchases.routes(auth))


@app.get("/api/accounts")
def accounts():
    with database.transaction(write=False) as db:
        return [row(u) for u in all_rows(db, User)]


@app.get("/api/recipes/{key}")
def recipe(key: str, ctx=auth("source host")):
    return row(recipe_doc(*ctx, key))


@app.get("/api/slots/{key}")
def slot(key: str, ctx=auth("host")):
    db, user = ctx
    item = get(db, Slot, key)
    return row(owned(item, item.host, user))


@app.post("/api/production")
def production(body: ledger.Move, ctx=auth("host")):
    return ledger.advance(*ctx, body)


@app.post("/api/refunds")
def refund(body: ledger.ReturnFunds, idempotency_key: str = Header(), ctx=auth("ops")):
    return ledger.refund(*ctx, body, idempotency_key)


@app.post("/api/settle")
def settle(body: ledger.Settle, ctx=auth("ops")):
    return ledger.settle(*ctx, body)


@app.get("/api/reconcile.csv")
def export(ctx=auth("ops")):
    return PlainTextResponse(ledger.export(*ctx), media_type="text/csv",
                             headers={"Content-Disposition":"attachment; filename=reconciliation.csv"})



@app.post("/api/economics")
def economics(body: launch.Scenario, ctx=auth("ops")):
    return launch.economics(body)


@app.post("/api/evaluate")
def evaluate(body: Target, ctx=auth("ops")):
    return launch.evaluate(ctx[0], launch.scoped_launch(*ctx, body.id))


@app.post("/api/launch")
def transition(body: launch.LaunchAction, ctx=auth("source ops")):
    return launch.transition(*ctx, body)


@app.post("/api/permissions")
def permit(body: launch.Permit, ctx=auth("source")):
    return launch.permit(*ctx, body)


@app.post("/api/suspend")
def suspend(body: Target, ctx=auth("source")):
    return launch.suspend(*ctx, body.id)


@app.post("/api/decision")
def decide(body: launch.Decision, ctx=auth("source")):
    return launch.decide(*ctx, body)


@app.post("/api/assign")
def assign(body: launch.Assign, ctx=auth("source")):
    return launch.assign(*ctx, body)


@app.post("/api/cost")
def cost(body: launch.Estimate, ctx=auth("host")):
    return launch.estimate(*ctx, body)


@app.post("/api/capacity")
def capacity(body: launch.Capacity, ctx=auth("host")):
    return launch.capacity(*ctx, body)


@app.post("/api/budget")
def budget(body: launch.Budget, ctx=auth("ops")):
    return launch.fund(*ctx, body)



@app.get("/api/workspace")
def workspace(ctx=auth("student source host ops")):
    if ctx[0].get_bind().dialect.name == "postgresql":
        checkout.tick(ctx[0])
    return views.workspace(*ctx)


@app.post("/api/interest")
def interest(body: views.Register, ctx=auth("student")):
    return views.register(*ctx, body)



@app.get("/api/compare/{key}")
def compare(key: str, ctx=auth("student", write=False)):
    return provider.compare(*ctx, key)


@app.post("/api/choices")
def choose(body: provider.Selection, ctx=auth("student")):
    return provider.choose(*ctx, body)
