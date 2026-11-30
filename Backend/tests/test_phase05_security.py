"""Security baseline from the V2 Phase 0 audit.

- Authentication is on unless explicitly disabled, and may only be disabled
  for local development and tests; the API refuses to start otherwise.
- Workspace roles are enforced: admin data is owner-only.
- Each user has a request budget; going over it returns 429 with Retry-After.
- Request bodies are capped, whether or not the client sends Content-Length.
"""

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app import auth
from app.auth import WorkspaceContext, get_workspace_context
from app.config import Settings, settings
from app.main import app
from app.middleware import BodySizeLimitMiddleware
from app.rate_limit import RateLimiter

REAL_SUPABASE = "https://real-project.supabase.co"


# ── Fail-closed authentication ──────────────────────────────────────────────

class TestAuthFailsClosed:
    def test_auth_is_enabled_unless_explicitly_disabled(self, monkeypatch):
        monkeypatch.delenv("AUTH_ENABLED", raising=False)
        assert Settings(_env_file=None).auth_enabled is True

    @pytest.mark.parametrize(
        "app_env, allowed",
        [
            ("development", True),
            ("test", True),
            ("staging", False),
            ("preview", False),
            ("production", False),
        ],
    )
    def test_auth_may_be_disabled_only_for_local_development_and_tests(
        self, app_env, allowed
    ):
        s = Settings(
            _env_file=None,
            app_env=app_env,
            auth_enabled=False,
            supabase_url=REAL_SUPABASE,
        )
        auth_errors = [e for e in s.config_errors() if "AUTH_ENABLED" in e]
        assert (auth_errors == []) is allowed

    def test_valid_production_config_has_no_errors(self):
        s = Settings(
            _env_file=None,
            app_env="production",
            auth_enabled=True,
            supabase_url=REAL_SUPABASE,
        )
        assert s.config_errors() == []

    def test_api_refuses_to_start_with_auth_disabled_outside_development(
        self, monkeypatch
    ):
        monkeypatch.setattr(settings, "app_env", "staging")
        monkeypatch.setattr(settings, "auth_enabled", False)
        with pytest.raises(RuntimeError, match="invalid configuration"):
            with TestClient(app):
                pass


# ── Roles ───────────────────────────────────────────────────────────────────

def _as_role(db_session, workspace, role: str):
    app.dependency_overrides[get_workspace_context] = lambda: WorkspaceContext(
        user=workspace["user"],
        workspace_id=workspace["workspace"].id,
        role=role,
        db=db_session,
    )


class TestOwnerOnlyAdmin:
    def test_member_cannot_read_ingestion_runs(self, client, db_session, workspace_a):
        _as_role(db_session, workspace_a, "member")

        resp = client.get("/admin/ingestion-runs")

        assert resp.status_code == 403
        # The frontend treats a 403 that mentions the workspace as "you were
        # removed from this workspace" and resets the session's workspace.
        assert "workspace" not in resp.json()["detail"].lower()

    def test_owner_can_read_ingestion_runs(self, client, db_session, workspace_a):
        _as_role(db_session, workspace_a, "owner")

        resp = client.get("/admin/ingestion-runs")

        assert resp.status_code == 200
        assert resp.json() == {"data": []}


# ── Rate limiting ───────────────────────────────────────────────────────────

class _Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class TestRateLimiter:
    def test_allows_the_budget_then_reports_when_to_retry(self):
        clock = _Clock()
        limiter = RateLimiter(per_minute=3, clock=clock)

        assert [limiter.hit("u1") for _ in range(3)] == [None, None, None]
        retry_after = limiter.hit("u1")

        assert retry_after == pytest.approx(20.0)  # one request refills every 60/3 s

    def test_budget_refills_over_time(self):
        clock = _Clock()
        limiter = RateLimiter(per_minute=3, clock=clock)
        for _ in range(3):
            limiter.hit("u1")

        clock.now += 20.0

        assert limiter.hit("u1") is None
        assert limiter.hit("u1") is not None

    def test_each_user_has_their_own_budget(self):
        limiter = RateLimiter(per_minute=1, clock=_Clock())
        assert limiter.hit("u1") is None
        assert limiter.hit("u1") is not None
        assert limiter.hit("u2") is None

    def test_zero_disables_the_limit(self):
        limiter = RateLimiter(per_minute=0, clock=_Clock())
        assert all(limiter.hit("u1") is None for _ in range(1000))


class TestRateLimitedApi:
    def test_requests_over_budget_get_429_with_retry_after(self, client, monkeypatch):
        clock = _Clock()
        monkeypatch.setattr(auth, "rate_limiter", RateLimiter(per_minute=2, clock=clock))

        codes = [client.get("/accounts/dashboard").status_code for _ in range(3)]

        assert codes == [200, 200, 429]
        limited = client.get("/accounts/dashboard")
        assert limited.headers["Retry-After"] == "30"

        clock.now += 30.0
        assert client.get("/accounts/dashboard").status_code == 200

    def test_workspace_listing_is_rate_limited_too(self, client, monkeypatch):
        monkeypatch.setattr(auth, "rate_limiter", RateLimiter(per_minute=1, clock=_Clock()))

        codes = [client.get("/workspaces").status_code for _ in range(2)]

        assert codes == [200, 429]


# ── Request body size ───────────────────────────────────────────────────────

def _echo_app(max_bytes: int) -> TestClient:
    inner = FastAPI()

    @inner.post("/echo")
    async def echo(request: Request):
        return {"received": len(await request.body())}

    inner.add_middleware(BodySizeLimitMiddleware, max_bytes=max_bytes)
    return TestClient(inner)


class TestBodySizeLimit:
    def test_body_within_limit_is_accepted(self):
        resp = _echo_app(100).post("/echo", content=b"x" * 100)
        assert resp.status_code == 200
        assert resp.json() == {"received": 100}

    def test_declared_length_over_limit_is_rejected_before_reading(self):
        resp = _echo_app(100).post("/echo", content=b"x" * 101)
        assert resp.status_code == 413

    def test_streamed_body_over_limit_is_rejected(self):
        def chunks():
            yield b"x" * 60
            yield b"x" * 60

        resp = _echo_app(100).post("/echo", content=chunks())  # no Content-Length
        assert resp.status_code == 413

    def test_streamed_body_within_limit_is_accepted(self):
        def chunks():
            yield b"x" * 40
            yield b"x" * 40

        resp = _echo_app(100).post("/echo", content=chunks())
        assert resp.status_code == 200
        assert resp.json() == {"received": 80}

    def test_api_rejects_a_body_over_the_configured_limit(self, client):
        oversized = b"x" * (settings.max_request_body_bytes + 1)
        resp = client.post(
            "/workspaces", content=oversized, headers={"Content-Type": "application/json"}
        )
        assert resp.status_code == 413
