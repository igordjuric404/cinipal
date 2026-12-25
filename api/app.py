"""The public REST API skeleton (M11-01).

Base paths (DECISIONS.md D12, recommended (a)): `/api/v1` for sessions, investigations
and knowledge files, `/api/v0` for the event log, which is beta. Until M01 (Postgres)
exists the API stores nothing; this module provides the base paths and the envelope
that every later REST ticket inherits. Where this app runs (its own container or the
connector process) waits on decision D7.
"""

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from .errors import register_error_handlers

# The event log under /api/v0 is the legacy surface and is marked beta with this header.
BETA_HEADER = "X-Cinipal-Beta"


def create_app(events=None) -> FastAPI:
    """Build the API app. `events` is the connector's EventLog (a `.get(channel)` method);
    None serves an empty log. No route checks a key until M11-02."""
    app = FastAPI(title="cinipal-api", openapi_url=None, docs_url=None, redoc_url=None)
    register_error_handlers(app)

    @app.get("/api/v1")
    def v1_index():
        return {
            "version": "v1",
            "resources": ["sessions", "investigations", "knowledge-files"],
        }

    @app.get("/api/v0/events")
    def v0_events(channel: str | None = None):
        body = events.get(channel) if events is not None else []
        return JSONResponse(body, headers={BETA_HEADER: "true"})

    return app
