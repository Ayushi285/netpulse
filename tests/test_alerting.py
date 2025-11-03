import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from netpulse.alerting import AlertEngine, Notifier
from netpulse.checks import CheckResult
from netpulse.config import Config, Escalation, Target, _parse_target
from netpulse.report import build_report
from netpulse.store import Store

T0 = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)


@pytest.fixture
def env(tmp_path):
    cfg = Config(
        targets=[Target(name="web", kind="tcp", host="10.0.0.5", port=80, severity="high", fail_threshold=3)],
        escalation=Escalation(l2_after_minutes=15),
        database=str(tmp_path / "t.db"),
    )
    store = Store(cfg.database)
    notifier = Notifier()
    return cfg, store, notifier, AlertEngine(cfg, store, notifier)


def feed(store, engine, ok, ts):
    r = CheckResult("web", "tcp", ok, 5.0 if ok else None, "ok" if ok else "refused")
    store.add_result(r, ts)
    asyncio.run(engine.process(r, ts))


def test_single_failure_does_not_alert(env):
    _, store, notifier, engine = env
    feed(store, engine, False, T0)
    feed(store, engine, True, T0 + timedelta(seconds=30))
    assert notifier.sent == []
    assert store.incidents() == []


def test_threshold_opens_then_recovery_resolves(env):
    _, store, notifier, engine = env
    for i in range(3):
        feed(store, engine, False, T0 + timedelta(seconds=30 * i))
    assert [n["event"] for n in notifier.sent] == ["opened"]
    inc = store.open_incident("web")
    assert inc["severity"] == "high" and inc["level"] == 1

    feed(store, engine, False, T0 + timedelta(seconds=90))  # still down: no duplicate alert
    assert len(notifier.sent) == 1

    feed(store, engine, True, T0 + timedelta(minutes=5))
    assert [n["event"] for n in notifier.sent] == ["opened", "resolved"]
    assert store.open_incident("web") is None


def test_unacknowledged_incident_escalates_once(env):
    _, store, notifier, engine = env
    for i in range(3):
        feed(store, engine, False, T0 + timedelta(seconds=30 * i))
    asyncio.run(engine.escalate_overdue(T0 + timedelta(minutes=10)))
    assert store.open_incident("web")["level"] == 1
    asyncio.run(engine.escalate_overdue(T0 + timedelta(minutes=20)))
    asyncio.run(engine.escalate_overdue(T0 + timedelta(minutes=25)))
    assert store.open_incident("web")["level"] == 2
    assert [n["event"] for n in notifier.sent].count("escalated") == 1


def test_acknowledged_incident_does_not_escalate(env):
    _, store, _, engine = env
    for i in range(3):
        feed(store, engine, False, T0 + timedelta(seconds=30 * i))
    inc = store.open_incident("web")
    assert store.ack_incident(inc["id"], "ayushi", "checking switch port")
    assert not store.ack_incident(inc["id"], "someone")  # second ack rejected
    asyncio.run(engine.escalate_overdue(T0 + timedelta(hours=1)))
    assert store.open_incident("web")["level"] == 1


def test_uptime_percentage(env):
    _, store, _, engine = env
    for i, ok in enumerate([True, True, True, False]):
        feed(store, engine, ok, T0 + timedelta(seconds=30 * i))
    assert store.uptime("web", T0 - timedelta(minutes=1)) == 75.0


def test_report_lists_incident(env):
    cfg, store, _, engine = env
    now = datetime.now(timezone.utc)
    for i in range(3):
        feed(store, engine, False, now - timedelta(minutes=10 - i))
    feed(store, engine, True, now - timedelta(minutes=2))
    text = build_report(cfg, store, hours=1, analyst="Ayushi")
    assert "| web | tcp |" in text
    assert "resolved 1" in text
    assert "Analyst: Ayushi" in text


@pytest.mark.parametrize("raw", [
    {"name": "a", "kind": "smtp", "host": "x"},
    {"name": "a", "kind": "tcp", "host": "x"},
    {"name": "a", "kind": "http"},
    {"name": "a", "kind": "ping", "host": "x", "severity": "urgent"},
])
def test_invalid_targets_rejected(raw):
    with pytest.raises(ValueError):
        _parse_target(raw)
