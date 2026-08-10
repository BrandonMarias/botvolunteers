"""Read-only API serving the latest volunteer availability.

The scraper writes site/data.json every couple of hours; this serves it to the
static page on GitHub Pages. Nothing here writes, and nothing here talks to
Google - if this process dies, the worst case is a page that says it cannot
reach the board.

Bind it to localhost and put a reverse proxy in front, never expose it
directly: the page is served over HTTPS, so a plain-HTTP API would be blocked
by the browser as mixed content.
"""

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

DATA_FILE = Path(os.environ.get("VOLUNTEERS_DATA", "site/data.json")).resolve()

# Which sites may read this from a browser. Anything not listed is refused by
# the browser itself, so keep it to the real front ends.
DEFAULT_ORIGINS = (
    "https://volunteers.brandonmarias.dev,"
    "https://brandonmarias.github.io"
)
ORIGINS = [
    o.strip()
    for o in os.environ.get("VOLUNTEERS_ORIGINS", DEFAULT_ORIGINS).split(",")
    if o.strip()
]

app = FastAPI(
    title="English Chat volunteer availability",
    description="Read-only feed of open conversation slots.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGINS,
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
    max_age=3600,
)


class DataCache:
    """Serve the file from memory, reloading only when it changes on disk.

    The payload is small, but this runs on a two-core box and the file only
    changes every couple of hours, so re-reading and re-parsing it on every
    request would be pure waste.
    """

    def __init__(self, path: Path):
        self._path = path
        self._lock = threading.Lock()
        self._mtime: float | None = None
        self._payload: dict | None = None

    def get(self) -> dict:
        try:
            mtime = self._path.stat().st_mtime
        except OSError as exc:
            raise HTTPException(
                status_code=503,
                detail="Availability data has not been generated yet.",
            ) from exc

        with self._lock:
            if self._payload is None or mtime != self._mtime:
                try:
                    with self._path.open(encoding="utf-8") as fh:
                        self._payload = json.load(fh)
                except (OSError, json.JSONDecodeError) as exc:
                    # A half-written file during a scrape is the likely cause.
                    # Keep serving the last good copy rather than erroring.
                    if self._payload is None:
                        raise HTTPException(
                            status_code=503,
                            detail="Availability data is unreadable.",
                        ) from exc
                else:
                    self._mtime = mtime
            return self._payload


cache = DataCache(DATA_FILE)


def age_minutes(payload: dict) -> float | None:
    """How long ago the scrape that produced this payload finished."""
    stamp = payload.get("generated_at")
    if not stamp:
        return None
    try:
        when = datetime.fromisoformat(stamp)
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return round((datetime.now(timezone.utc) - when).total_seconds() / 60, 1)


@app.get("/", include_in_schema=False)
def index():
    return {
        "service": "English Chat volunteer availability",
        "availability": "/availability",
        "health": "/health",
        "docs": "/docs",
    }


@app.get("/availability")
def availability():
    """The same payload the static site used to read from data.json."""
    payload = cache.get()
    return JSONResponse(
        payload,
        headers={
            # The scrape runs every 2 hours; a minute of caching costs nothing
            # and absorbs a room full of students refreshing at once.
            "Cache-Control": "public, max-age=60",
        },
    )


@app.get("/health")
def health():
    """Liveness plus data freshness, so a stuck scraper is visible."""
    try:
        payload = cache.get()
    except HTTPException:
        return JSONResponse(
            {"status": "no-data"},
            status_code=503,
            headers={"Cache-Control": "no-store"},
        )

    return JSONResponse(
        {
            "status": "ok",
            "generated_at": payload.get("generated_at"),
            "age_minutes": age_minutes(payload),
            "total_volunteers": payload.get("total_volunteers"),
            "with_availability": payload.get("with_availability"),
        },
        headers={"Cache-Control": "no-store"},
    )
