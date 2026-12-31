from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health_check():
    """Liveness check: the process is up and serving requests.

    It deliberately does not touch the database. Render calls this path every
    few seconds while the API runs, and the database (Neon) scales to zero
    when idle: a query here would keep it awake whenever the API is, and
    anyone can keep the API awake by requesting it every few minutes, which
    uses up the database's free compute hours. Database reachability is
    checked once at startup instead (app.main.lifespan), so a deploy with a
    broken DATABASE_URL still fails.
    """
    return {"status": "ok"}
