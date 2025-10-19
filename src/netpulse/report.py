"""Shift handover report in Markdown."""

from __future__ import annotations

from datetime import datetime, timedelta

from .config import Config
from .store import Store, now


def _fmt_secs(secs: float) -> str:
    m, s = divmod(int(secs), 60)
    h, m = divmod(m, 60)
    return f"{h}h {m}m" if h else f"{m}m {s}s"


def build_report(config: Config, store: Store, hours: float = 8, analyst: str = "") -> str:
    end = now()
    start = end - timedelta(hours=hours)
    lines = [
        "# NetPulse Shift Handover Report",
        "",
        f"- Window: {start:%Y-%m-%d %H:%M} to {end:%Y-%m-%d %H:%M} UTC ({hours:g} h)",
        f"- Analyst: {analyst or 'not set'}",
        f"- Targets monitored: {len(config.targets)}",
        "",
        "## Availability",
        "",
        "| Target | Type | Uptime | Avg latency | Current state |",
        "|---|---|---|---|---|",
    ]
    for t in config.targets:
        up = store.uptime(t.name, start)
        series = [v for _, v in store.latency_series(t.name, start) if v is not None]
        avg = f"{sum(series) / len(series):.1f} ms" if series else "n/a"
        last = store.recent_results(t.name, 1)
        state = ("UP" if last[0]["ok"] else "DOWN") if last else "no data"
        lines.append(f"| {t.name} | {t.kind} | {'n/a' if up is None else f'{up}%'} | {avg} | {state} |")

    incidents = store.incidents(since=start)
    resolved = [i for i in incidents if i["resolved_at"]]
    open_ = [i for i in incidents if not i["resolved_at"]]
    if resolved:
        mttr = sum(
            (datetime.fromisoformat(i["resolved_at"]) - datetime.fromisoformat(i["opened_at"])).total_seconds()
            for i in resolved
        ) / len(resolved)
        mttr_text = _fmt_secs(mttr)
    else:
        mttr_text = "n/a"

    lines += [
        "",
        "## Incidents",
        "",
        f"- Total in window: {len(incidents)} (open {len(open_)}, resolved {len(resolved)})",
        f"- Mean time to resolve: {mttr_text}",
        "",
    ]
    if incidents:
        lines += ["| ID | Target | Severity | Opened (UTC) | Level | Acknowledged | Resolved | Detail |", "|---|---|---|---|---|---|---|---|"]
        for i in incidents:
            ack = f"{i['acked_by']} at {i['acked_at'][11:16]}" if i["acked_at"] else "no"
            res = i["resolved_at"][11:16] if i["resolved_at"] else "OPEN"
            lines.append(
                f"| {i['id']} | {i['target']} | {i['severity']} | {i['opened_at'][:16].replace('T', ' ')} "
                f"| L{i['level']} | {ack} | {res} | {i['detail']} |"
            )
    else:
        lines.append("No incidents in this window.")

    lines += ["", "## Handover notes", ""]
    if open_:
        lines += [f"- [ ] Follow up open incident #{i['id']} on {i['target']} (L{i['level']})" for i in open_]
    lines.append("- [ ] Add analyst notes here")
    return "\n".join(lines) + "\n"
