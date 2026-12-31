"""ASGI middleware shared by every route."""

from __future__ import annotations

import json
import logging
import re
import time
import uuid

from app.logging_config import request_id_var

access_logger = logging.getLogger("app.access")

# Accept a caller's request ID only if it is short and log-safe.
_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
# Polled by the platform every few seconds; logged at DEBUG to avoid noise.
_QUIET_PATHS = {"/health"}


class RequestContextMiddleware:
    """Assign each request an ID, echo it in X-Request-Id, and log one access line.

    The ID comes from the caller's X-Request-Id header when it is safe to log,
    otherwise a new one is generated. It is available to every log record
    written while the request is handled. The access line records method,
    path (without the query string, which can hold search terms or personal
    data), status and duration.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = dict(scope["headers"]).get(b"x-request-id", b"").decode("latin-1")
        request_id = incoming if _SAFE_REQUEST_ID.match(incoming) else uuid.uuid4().hex
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status_code = 500

        async def send_with_request_id(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", request_id.encode()))
                # Stop a browser from MIME-sniffing a JSON response into
                # something executable; cheap on every response.
                headers.append((b"x-content-type-options", b"nosniff"))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            path = scope.get("path", "")
            access_logger.log(
                logging.DEBUG if path in _QUIET_PATHS else logging.INFO,
                "%s %s %s",
                scope.get("method", ""), path, status_code,
                extra={"fields": {
                    "method": scope.get("method", ""),
                    "path": path,
                    "status": status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                }},
            )
            request_id_var.reset(token)


class _BodyTooLarge(Exception):
    pass


async def _send_json(send, status: int, detail: str) -> None:
    body = json.dumps({"detail": detail}).encode()
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
        ],
    })
    await send({"type": "http.response.body", "body": body})


class BodySizeLimitMiddleware:
    """Reject request bodies larger than `max_bytes` with 413.

    A declared Content-Length over the limit is rejected before anything is
    read. A body sent without Content-Length (chunked) is counted as it
    streams in and rejected as soon as it passes the limit.
    """

    def __init__(self, app, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        too_large = f"Request body too large (limit {self.max_bytes} bytes)."
        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None:
            try:
                length = int(declared)
            except ValueError:
                await _send_json(send, 400, "Invalid Content-Length header.")
                return
            if length > self.max_bytes:
                await _send_json(send, 413, too_large)
                return
            # The server enforces the declared length, so nothing more to count.
            await self.app(scope, receive, send)
            return

        received = 0
        response_started = False

        async def counting_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise _BodyTooLarge()
            return message

        async def tracking_send(message):
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, counting_receive, tracking_send)
        except _BodyTooLarge:
            if response_started:
                raise
            await _send_json(send, 413, too_large)
