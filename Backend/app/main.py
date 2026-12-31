import json
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from app.config import Settings, settings
from app.db import SessionLocal
from app.logging_config import configure_logging
from app.middleware import BodySizeLimitMiddleware, RequestContextMiddleware
from app.models import Account, Signal, AccountSource, RawEvent, User, Workspace, WorkspaceMember  # noqa: F401
from app.routes import health, accounts, signals, workspaces, admin

configure_logging(settings.log_format, settings.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- Configuration safety checks (every environment) ---
    errors = settings.config_errors()
    if errors:
        for err in errors:
            logger.critical("FATAL CONFIG ERROR: %s", err)
        # Raising (rather than sys.exit) makes uvicorn report "Application
        # startup failed" and exit non-zero, and lets tests observe it.
        raise RuntimeError(
            f"Refusing to start with invalid configuration (APP_ENV={settings.app_env}). "
            "Fix the errors logged above and restart."
        )

    # --- Database reachability (once per start, every environment) ---
    # /health does not query the database (see app/routes/health.py), so this
    # is what makes a deploy with a broken DATABASE_URL fail instead of going
    # live and erroring on every request.
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        logger.critical("FATAL: database unreachable at startup: %s", type(exc).__name__)
        raise RuntimeError("Refusing to start: the database is unreachable.") from exc
    finally:
        db.close()

    # --- Dev seeding (only in non-production) ---
    if not settings.is_production:
        from app.services.seed import seed_dev_context, seed_accounts, seed_account_sources

        db = SessionLocal()
        try:
            ctx_count = seed_dev_context(db)
            if ctx_count:
                logger.info("Seeded dev context (%d new rows).", ctx_count)

            inserted = seed_accounts(db)
            if inserted:
                logger.info("Seeded %d account(s).", inserted)
            else:
                logger.info("Seed accounts already present, skipping.")

            sources_inserted = seed_account_sources(db)
            if sources_inserted:
                logger.info("Seeded %d account source(s).", sources_inserted)
            else:
                logger.info("Seed account sources already present, skipping.")
        finally:
            db.close()
    else:
        logger.info("Production mode — skipping dev seed data.")

    yield


def api_docs_paths(s: Settings) -> dict[str, str | None]:
    """Where FastAPI serves its interactive docs and OpenAPI schema.

    They are for local work. Production serves neither, so the API does not
    hand every visitor a map of its routes.
    """
    if s.is_production:
        return {"docs_url": None, "openapi_url": None}
    return {"docs_url": "/docs", "openapi_url": "/openapi.json"}


app = FastAPI(
    title="Signal Radar API",
    version="0.3.0",
    redoc_url=None,
    lifespan=lifespan,
    **api_docs_paths(settings),
)
# Added before CORS so CORS stays outermost and its headers reach the browser
# on a 413 too.
app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_body_bytes)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-Id"],
)
# Outermost, so every response (including 413 and CORS preflight) gets a
# request ID and an access-log line.
app.add_middleware(RequestContextMiddleware)
class _AsciiJSONResponse(JSONResponse):
    """JSON with every non-ASCII character escaped.

    A 422 repeats the rejected input back. When that input holds an unpaired
    surrogate, the default UTF-8 rendering raises and the 422 becomes a 500;
    an escaped surrogate is plain ASCII.
    """

    def render(self, content) -> bytes:
        return json.dumps(
            content, ensure_ascii=True, allow_nan=False, separators=(",", ":")
        ).encode("ascii")


@app.exception_handler(RequestValidationError)
async def _request_validation_error(request: Request, exc: RequestValidationError):
    # Same body as FastAPI's default handler, rendered safely.
    return _AsciiJSONResponse(status_code=422, content={"detail": jsonable_encoder(exc.errors())})


app.include_router(health.router)
app.include_router(accounts.router)
app.include_router(signals.router)
app.include_router(workspaces.router)
app.include_router(admin.router)
