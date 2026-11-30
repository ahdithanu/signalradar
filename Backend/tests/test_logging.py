"""Structured logging, request IDs and redaction.

Logs are JSON lines that carry the request ID of the request that produced
them, every response echoes that ID, and secrets or email addresses never
reach a log line.
"""

import io
import json
import logging
import uuid

import pytest

from app.logging_config import JsonFormatter, TextFormatter, configure_logging, redact


@pytest.mark.parametrize(
    "raw, expected",
    [
        (
            "Authorization: Bearer abc.def-ghi_jkl",
            "Authorization: Bearer [REDACTED]",
        ),
        (
            "token eyJhbGciOiJFUzI1NiJ9.eyJzdWIiOiIxMjMifQ.c2lnbmF0dXJl rejected",
            "token [REDACTED_JWT] rejected",
        ),
        (
            "GET https://api.example.com/v3/feed?page=1&apikey=SECRET123&limit=5",
            "GET https://api.example.com/v3/feed?page=1&apikey=[REDACTED]&limit=5",
        ),
        (
            "retrying with api_key=abc123 and access_token=xyz",
            "retrying with api_key=[REDACTED] and access_token=[REDACTED]",
        ),
        (
            '{"password": "hunter2", "user": "u1"}',
            '{"password": "[REDACTED]", "user": "u1"}',
        ),
        (
            "Created new user: 42 (jane.doe+crm@example.com)",
            "Created new user: 42 ([REDACTED_EMAIL])",
        ),
        (
            "connect postgresql://signal_user:s3cr3t@db.internal:5432/signal_radar failed",
            "connect postgresql://signal_user:[REDACTED]@db.internal:5432/signal_radar failed",
        ),
        (
            "Account 7 status changed 'New' -> 'Reviewing' by user 9",
            "Account 7 status changed 'New' -> 'Reviewing' by user 9",
        ),
    ],
)
def test_redact(raw, expected):
    assert redact(raw) == expected


def _emit(formatter: logging.Formatter, logger_name: str, msg: str, *args, **kwargs) -> str:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(formatter)
    log = logging.getLogger(logger_name)
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False
    try:
        log.info(msg, *args, **kwargs)
        if kwargs.get("exc_info"):
            pass
    finally:
        log.removeHandler(handler)
    return stream.getvalue()


class TestFormatters:
    def test_json_line_has_level_logger_message_and_fields(self):
        line = _emit(
            JsonFormatter(), "test.json", "Ingested %d items", 3,
            extra={"fields": {"feed": "fmp_ma", "errors": 0}},
        )
        record = json.loads(line)
        assert record["level"] == "INFO"
        assert record["logger"] == "test.json"
        assert record["msg"] == "Ingested 3 items"
        assert record["feed"] == "fmp_ma"
        assert record["errors"] == 0
        assert record["ts"].endswith("Z")

    def test_json_message_is_redacted(self):
        line = _emit(JsonFormatter(), "test.json", "user %s", "a@b.example")
        assert json.loads(line)["msg"] == "user [REDACTED_EMAIL]"

    def test_exception_text_is_redacted(self):
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(JsonFormatter())
        log = logging.getLogger("test.exc")
        log.addHandler(handler)
        log.propagate = False
        try:
            raise ValueError("bad token Bearer abc123")
        except ValueError:
            log.exception("failed")
        finally:
            log.removeHandler(handler)
        record = json.loads(stream.getvalue())
        assert "abc123" not in record["exc"]
        assert "Bearer [REDACTED]" in record["exc"]

    def test_text_formatter_redacts_too(self):
        line = _emit(TextFormatter(), "test.text", "apikey=%s", "SECRET")
        assert "SECRET" not in line
        assert "apikey=[REDACTED]" in line


class TestRequestIds:
    def test_response_echoes_a_valid_incoming_request_id(self, client):
        resp = client.get("/health", headers={"X-Request-Id": "req-abc_123"})
        assert resp.headers["X-Request-Id"] == "req-abc_123"

    def test_missing_or_unsafe_request_id_is_replaced(self, client):
        for headers in ({}, {"X-Request-Id": "bad id\nwith newline"}, {"X-Request-Id": "x" * 200}):
            rid = client.get("/health", headers=headers).headers["X-Request-Id"]
            assert len(rid) == 32 and all(c in "0123456789abcdef" for c in rid)

    def test_logs_written_during_a_request_carry_its_id(
        self, client, db_session, caplog, workspace_a
    ):
        from app.auth import WorkspaceContext, get_workspace_context
        from app.main import app
        from app.models.account import Account

        acct = Account(
            id=uuid.uuid4(), workspace_id=workspace_a["workspace"].id,
            name="Logged Co", domain="logged.example", status="New",
        )
        db_session.add(acct)
        db_session.flush()
        app.dependency_overrides[get_workspace_context] = lambda: WorkspaceContext(
            user=workspace_a["user"], workspace_id=workspace_a["workspace"].id,
            role="owner", db=db_session,
        )

        with caplog.at_level(logging.INFO):
            client.patch(
                f"/accounts/{acct.id}", json={"status": "Reviewing"},
                headers={"X-Request-Id": "trace-me-1"},
            )

        route_logs = [r for r in caplog.records if r.name == "app.routes.accounts"]
        assert route_logs, "expected the status change to be logged"
        assert all(r.request_id == "trace-me-1" for r in route_logs)

        access = [r for r in caplog.records if r.name == "app.access"]
        assert len(access) == 1
        fields = access[0].fields
        assert fields["method"] == "PATCH"
        assert fields["path"] == f"/accounts/{acct.id}"
        assert fields["status"] == 200
        assert fields["duration_ms"] >= 0
        assert access[0].request_id == "trace-me-1"

    def test_access_log_omits_the_query_string(self, client, caplog):
        with caplog.at_level(logging.INFO):
            client.get("/accounts?search=jane%40example.com")
        access = [r for r in caplog.records if r.name == "app.access"]
        assert access and access[-1].fields["path"] == "/accounts"


def test_configure_logging_is_idempotent():
    configure_logging("json", "INFO")
    configure_logging("json", "INFO")
    root = logging.getLogger()
    ours = [h for h in root.handlers if getattr(h, "_signal_radar", False)]
    assert len(ours) == 1
