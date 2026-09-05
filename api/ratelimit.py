"""A per-client sliding-window limit on the endpoints that spend money.

The monthly cap in `compose.py` stops the bill from growing without bound; this stops one caller
from consuming the whole month in an afternoon. In-memory and per-process, which is the right
size for a single container — a multi-instance deployment wants a shared store instead.
"""

import os
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

WINDOW_SECONDS = 3600
LIMIT = int(os.environ.get("JAWAB_RATE_LIMIT_PER_HOUR", "40"))
MAX_TRACKED_CLIENTS = 10_000  # bounded so a flood of distinct IPs cannot grow this without limit

_hits: defaultdict[str, deque[float]] = defaultdict(deque)
_lock = threading.Lock()


def client_key(request: Request) -> str:
    """Identify the caller, trusting a proxy header only for its FIRST hop.

    Behind a reverse proxy the socket address is the proxy's, so `X-Forwarded-For` is the only
    way to tell callers apart. It is client-controlled, so this is a courtesy limit, not a
    security boundary — deployments that need a real one enforce it at the proxy.
    """
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _prune(now: float) -> None:
    """Drop clients with no activity in the window, so the table cannot grow unbounded."""
    for key in [k for k, v in _hits.items() if not v or now - v[-1] > WINDOW_SECONDS]:
        del _hits[key]


def rate_limit(request: Request) -> None:
    """FastAPI dependency. Raises 429 with Retry-After once a client is over the limit."""
    if LIMIT <= 0:  # 0 disables the limit, for local work
        return
    now = time.monotonic()
    key = client_key(request)

    with _lock:
        if len(_hits) > MAX_TRACKED_CLIENTS:
            _prune(now)
        window = _hits[key]
        while window and now - window[0] > WINDOW_SECONDS:
            window.popleft()
        if len(window) >= LIMIT:
            retry_after = int(WINDOW_SECONDS - (now - window[0])) + 1
            raise HTTPException(
                status_code=429,
                detail=f"Rate limit reached: {LIMIT} questions an hour. Try again shortly.",
                headers={"Retry-After": str(retry_after)},
            )
        window.append(now)
