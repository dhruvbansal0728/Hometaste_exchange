import asyncio
import base64
import os
from contextlib import asynccontextmanager
from hmac import compare_digest
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles

from backend import db
from backend.main import app as local_api
from backend.seed import seed


@asynccontextmanager
async def lifespan(app):
    url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    password = os.environ.get("HT_DEMO_PASSWORD", "")
    if not url:
        raise RuntimeError("Set DATABASE_URL to the hosted PostgreSQL database")
    if len(password) < 24 or not password.isascii() or not password.isprintable():
        raise RuntimeError("Set HT_DEMO_PASSWORD to a random password of at least 24 ASCII characters")
    login_token = base64.b64encode(f"demo:{password}".encode("ascii"))
    target = db.postgres_engine(url)
    try:
        await asyncio.to_thread(db.bootstrap_postgres, target, seed)
        db.engine = target
        app.state.login_token = login_token
        yield
    finally:
        target.dispose()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.state.serverless = True
app.include_router(local_api.router)


@app.middleware("http")
async def require_demo_login(request: Request, call_next):
    if request.method in {"GET", "HEAD"} and request.url.path == "/healthz":
        return await call_next(request)
    if os.environ.get("HT_PUBLIC_DEMO") != "true":
        scheme, _, credentials = request.headers.get("Authorization", "").partition(" ")
        token = getattr(app.state, "login_token", b"")
        if not token or scheme.lower() != "basic" or not compare_digest(credentials.encode(), token):
            return PlainTextResponse("Sign in to the private demo", status_code=401, headers={
                "WWW-Authenticate": 'Basic realm="HomeTaste Exchange"',
                "Cache-Control": "no-store",
            })
    response = await call_next(request)
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.get("/healthz")
def health():
    ready = bool(getattr(app.state, "login_token", b""))
    return PlainTextResponse("ok" if ready else "starting", status_code=200 if ready else 503)


app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent / "dist", html=True, check_dir=False))
