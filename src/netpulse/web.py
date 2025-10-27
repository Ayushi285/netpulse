"""FastAPI app: dashboard, JSON API, acknowledge endpoint, report download."""

from __future__ import annotations

import asyncio
import contextlib
from datetime import timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel

from .alerting import AlertEngine, Notifier
from .config import Config
from .monitor import monitor_forever
from .report import build_report
from .store import Store, now

STATIC = Path(__file__).parent / "static"


class AckBody(BaseModel):
    analyst: str
    note: str = ""


def create_app(config: Config, start_monitor: bool = True) -> FastAPI:
    store = Store(config.database)
    notifier = Notifier(config.escalation.webhook_url)
    engine = AlertEngine(config, store, notifier)

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        task = asyncio.create_task(monitor_forever(config, store, engine)) if start_monitor else None
        yield
        if task:
            task.cancel()

    app = FastAPI(title="NetPulse", lifespan=lifespan)
    app.state.store = store
    app.state.engine = engine

    @app.get("/")
    def dashboard() -> FileResponse:
        return FileResponse(STATIC / "dashboard.html")

    @app.get("/api/status")
    def status() -> dict:
        day_ago = now() - timedelta(hours=24)
        hour_ago = now() - timedelta(hours=1)
        targets = []
        for t in config.targets:
            last = store.recent_results(t.name, 1)
            last = last[0] if last else None
            targets.append({
                "name": t.name,
                "kind": t.kind,
                "group": t.group,
                "severity": t.severity,
                "state": None if last is None else ("up" if last["ok"] else "down"),
                "last_check": last["ts"] if last else None,
                "latency_ms": last["latency_ms"] if last else None,
                "detail": last["detail"] if last else "waiting for first check",
                "uptime_24h": store.uptime(t.name, day_ago),
                "latency_1h": [v for _, v in store.latency_series(t.name, hour_ago)][-60:],
            })
        incidents = [dict(i) for i in store.incidents(since=day_ago)]
        return {
            "generated_at": now().isoformat(timespec="seconds"),
            "interval_seconds": config.interval_seconds,
            "targets": targets,
            "incidents": incidents,
        }

    @app.get("/api/incidents/{incident_id}/log")
    def incident_log(incident_id: int) -> list[dict]:
        return [dict(r) for r in store.incident_log(incident_id)]

    @app.post("/api/incidents/{incident_id}/ack")
    def ack(incident_id: int, body: AckBody) -> dict:
        if not body.analyst.strip():
            raise HTTPException(400, "analyst name is required")
        if not store.ack_incident(incident_id, body.analyst.strip(), body.note.strip()):
            raise HTTPException(409, "incident not found, already acknowledged, or resolved")
        return {"ok": True}

    @app.get("/api/report", response_class=PlainTextResponse)
    def report(hours: float = 8, analyst: str = "") -> str:
        return build_report(config, store, hours, analyst)

    return app
