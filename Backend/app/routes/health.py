import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    """Unauthenticated health check — verifies DB connectivity.

    Returns 503 when the database is unreachable, so the platform's health
    check (Render's healthCheckPath) sees the outage instead of a 200.
    """
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        logger.error("Health check: database unreachable: %s", type(exc).__name__)
        return JSONResponse(
            status_code=503, content={"status": "degraded", "database": False}
        )
    return {"status": "ok", "database": True}
