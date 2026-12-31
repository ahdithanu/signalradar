import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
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


# The interactive docs and the OpenAPI schema enumerate every route for an
# attacker; serve them only outside production. (The code is public, so this is
# defence in depth, not secrecy.)
_docs_enabled = not settings.is_production
app = FastAPI(
    title="Signal Radar API",
    version="0.3.0",
    docs_url="/docs" if _docs_enabled else None,
    redoc_url=None,
    openapi_url="/openapi.json" if _docs_enabled else None,
    lifespan=lifespan,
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
app.include_router(health.router)
app.include_router(accounts.router)
app.include_router(signals.router)
app.include_router(workspaces.router)
app.include_router(admin.router)
