import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings


class InMemoryRateLimiter(BaseHTTPMiddleware):
    """Simple sliding-window per-client rate limiter middleware."""

    def __init__(self, app, requests_per_minute: int | None = None):
        super().__init__(app)
        self.rpm = requests_per_minute or get_settings().RATE_LIMIT_REQUESTS_PER_MINUTE
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next):
        if request.url.path in ("/api/health", "/api/health/db", "/docs", "/openapi.json"):
            return await call_next(request)

        # Skip strict throttling in automated pytest runs unless explicitly testing
        if get_settings().ENVIRONMENT.lower() == "test":
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        window_start = now - 60.0
        bucket = self._hits[client_ip]
        while bucket and bucket[0] < window_start:
            bucket.popleft()

        if len(bucket) >= self.rpm:
            return JSONResponse(
                status_code=429,
                content={
                    "error": {
                        "code": "RATE_LIMIT_EXCEEDED",
                        "message": f"Rate limit of {self.rpm} requests/minute exceeded. Retry shortly.",
                    }
                },
            )
        bucket.append(now)
        return await call_next(request)
