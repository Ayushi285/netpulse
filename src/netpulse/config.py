"""Load and validate the NetPulse YAML configuration."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

CHECK_KINDS = {"ping", "tcp", "dns", "http", "tls", "system"}
SEVERITIES = ("critical", "high", "medium", "low")


@dataclass
class Target:
    name: str
    kind: str
    host: str = ""
    port: int | None = None
    url: str = ""
    expect_status: int = 200
    record: str = "A"
    tls_warn_days: int = 14
    cpu_max: float = 90.0
    mem_max: float = 90.0
    disk_max: float = 90.0
    timeout: float = 5.0
    severity: str = "medium"
    fail_threshold: int = 3
    group: str = "default"


@dataclass
class Escalation:
    l2_after_minutes: float = 15.0
    webhook_url: str = ""


@dataclass
class Config:
    interval_seconds: float = 60.0
    database: str = "netpulse.db"
    targets: list[Target] = field(default_factory=list)
    escalation: Escalation = field(default_factory=Escalation)


def _parse_target(raw: dict) -> Target:
    t = Target(**raw)
    if t.kind not in CHECK_KINDS:
        raise ValueError(f"target {t.name}: unknown kind {t.kind!r}, expected one of {sorted(CHECK_KINDS)}")
    if t.severity not in SEVERITIES:
        raise ValueError(f"target {t.name}: severity must be one of {SEVERITIES}")
    if t.kind in {"ping", "dns", "tls", "tcp"} and not t.host:
        raise ValueError(f"target {t.name}: 'host' is required for {t.kind} checks")
    if t.kind == "tcp" and not t.port:
        raise ValueError(f"target {t.name}: 'port' is required for tcp checks")
    if t.kind == "http" and not t.url:
        raise ValueError(f"target {t.name}: 'url' is required for http checks")
    if t.fail_threshold < 1:
        raise ValueError(f"target {t.name}: fail_threshold must be at least 1")
    return t


def load_config(path: str | Path) -> Config:
    data = yaml.safe_load(Path(path).read_text()) or {}
    targets = [_parse_target(t) for t in data.get("targets", [])]
    names = [t.name for t in targets]
    dupes = {n for n in names if names.count(n) > 1}
    if dupes:
        raise ValueError(f"duplicate target names: {sorted(dupes)}")
    return Config(
        interval_seconds=float(data.get("interval_seconds", 60)),
        database=data.get("database", "netpulse.db"),
        targets=targets,
        escalation=Escalation(**(data.get("escalation") or {})),
    )
