"""Incident engine: turns check results into incidents and escalations.

Rules (mirrors docs/SOP.md):
1. A target that fails `fail_threshold` checks in a row opens an incident (L1).
   One off failures are recorded but do not alert.
2. The first passing check after that resolves the incident.
3. An incident that is not acknowledged within `l2_after_minutes` escalates to L2.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

import httpx

from .checks import CheckResult
from .config import Config, Target
from .store import Store, now

log = logging.getLogger("netpulse.alerting")


class Notifier:
    def __init__(self, webhook_url: str = ""):
        self.webhook_url = webhook_url
        self.sent: list[dict] = []  # kept for tests and the dashboard feed

    async def send(self, event: str, target: str, severity: str, text: str) -> None:
        payload = {"event": event, "target": target, "severity": severity, "text": f"[NetPulse] {text}"}
        self.sent.append(payload)
        level = logging.WARNING if event in {"opened", "escalated"} else logging.INFO
        log.log(level, "%s | %s | %s | %s", event.upper(), severity, target, text)
        if self.webhook_url:
            try:
                async with httpx.AsyncClient(timeout=5) as c:
                    await c.post(self.webhook_url, json=payload)
            except httpx.HTTPError as e:
                log.error("webhook delivery failed: %s", e)


class AlertEngine:
    def __init__(self, config: Config, store: Store, notifier: Notifier):
        self.config = config
        self.store = store
        self.notifier = notifier
        self.targets = {t.name: t for t in config.targets}

    async def process(self, result: CheckResult, ts: datetime | None = None) -> None:
        t = self.targets[result.target]
        incident = self.store.open_incident(t.name)
        if result.ok:
            if incident:
                self.store.resolve_incident(incident["id"], result.detail, ts)
                down_for = _duration(incident["opened_at"], ts)
                await self.notifier.send("resolved", t.name, incident["severity"], f"{t.name} recovered after {down_for}: {result.detail}")
            return
        if incident:
            return
        if self._consecutive_failures(t) >= t.fail_threshold:
            self.store.create_incident(t.name, t.severity, result.detail, ts)
            await self.notifier.send(
                "opened", t.name, t.severity,
                f"{t.name} DOWN ({t.fail_threshold} consecutive failures): {result.detail}",
            )

    def _consecutive_failures(self, t: Target) -> int:
        count = 0
        for row in self.store.recent_results(t.name, t.fail_threshold):
            if row["ok"]:
                break
            count += 1
        return count

    async def escalate_overdue(self, ts: datetime | None = None) -> None:
        ts = ts or now()
        limit = timedelta(minutes=self.config.escalation.l2_after_minutes)
        for inc in self.store.incidents(open_only=True):
            if inc["acked_at"] or inc["level"] >= 2:
                continue
            opened = datetime.fromisoformat(inc["opened_at"])
            if ts - opened >= limit:
                self.store.escalate_incident(inc["id"], 2, ts)
                await self.notifier.send(
                    "escalated", inc["target"], inc["severity"],
                    f"{inc['target']} escalated to L2: unacknowledged for {_duration(inc['opened_at'], ts)}",
                )


def _duration(opened_iso: str, ts: datetime | None) -> str:
    secs = int(((ts or now()) - datetime.fromisoformat(opened_iso)).total_seconds())
    h, rem = divmod(secs, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h {m}m" if h else f"{m}m {s}s"
