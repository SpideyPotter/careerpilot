"""Shared deployment guards and transport limits."""
import os
from starlette.responses import JSONResponse


def validate_production(*tokens):
    mode = os.getenv("CP_ENV", "development")
    if mode not in {"development", "production"}:
        raise RuntimeError("CP_ENV must be development or production")
    if mode == "production":
        for name in tokens:
            if len(os.getenv(name, "")) < 32:
                raise RuntimeError(f"{name} must contain at least 32 characters in production")
        if len(tokens) > 1 and os.getenv(tokens[0]) == os.getenv(tokens[1]):
            raise RuntimeError("API and service credentials must be distinct")


class BodyLimitMiddleware:
    """Bound actual ASGI body bytes, including chunked and dishonest requests.

    Buffer only up to the limit before invoking the application so no handler can
    commit side effects before an oversized body is rejected.
    """
    def __init__(self, app, max_bytes=3_000_000):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        messages = []
        size = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            size += len(message.get("body", b""))
            if size > self.max_bytes:
                return await JSONResponse({"detail": "Request too large"}, status_code=413)(scope, receive, send)
            messages.append(message)
            if not message.get("more_body", False):
                break
        async def replay():
            if messages:
                return messages.pop(0)
            return await receive()
        await self.app(scope, replay, send)


def require_run_owner(request, run_id):
    store = request.app.state.store
    user_id = getattr(request.state, "user_id", None)
    if user_id is None or store.owner_of(run_id) != user_id:
        raise KeyError("Run not found")
