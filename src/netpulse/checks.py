"""Individual health checks. Each returns a CheckResult and never raises."""

from __future__ import annotations

import asyncio
import platform
import re
import ssl
import time
from dataclasses import dataclass
from datetime import datetime, timezone

import dns.asyncresolver
import httpx
import psutil

from .config import Target


@dataclass
class CheckResult:
    target: str
    kind: str
    ok: bool
    latency_ms: float | None
    detail: str


def _ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 1)


async def check_ping(t: Target) -> CheckResult:
    # macOS ping takes -W in milliseconds, Linux in seconds.
    if platform.system() == "Darwin":
        args = ["ping", "-c", "1", "-W", str(int(t.timeout * 1000)), t.host]
    else:
        args = ["ping", "-c", "1", "-W", str(max(1, int(t.timeout))), t.host]
    start = time.perf_counter()
    try:
        proc = await asyncio.create_subprocess_exec(
            *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=t.timeout + 2)
    except (asyncio.TimeoutError, OSError) as e:
        return CheckResult(t.name, t.kind, False, None, f"ping failed: {e.__class__.__name__}")
    text = out.decode(errors="replace")
    if proc.returncode != 0:
        return CheckResult(t.name, t.kind, False, None, "host unreachable (no ICMP reply)")
    m = re.search(r"time[=<]([\d.]+)\s*ms", text)
    rtt = float(m.group(1)) if m else _ms(start)
    return CheckResult(t.name, t.kind, True, rtt, f"reply from {t.host}")


async def check_tcp(t: Target) -> CheckResult:
    start = time.perf_counter()
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(t.host, t.port), timeout=t.timeout)
        writer.close()
        await writer.wait_closed()
    except asyncio.TimeoutError:
        return CheckResult(t.name, t.kind, False, None, f"tcp {t.host}:{t.port} timed out")
    except OSError as e:
        reason = "connection refused" if isinstance(e, ConnectionRefusedError) or "refused" in str(e).lower() else (e.strerror or "unreachable")
        return CheckResult(t.name, t.kind, False, None, f"tcp {t.host}:{t.port} {reason}")
    return CheckResult(t.name, t.kind, True, _ms(start), f"port {t.port} open")


async def check_dns(t: Target) -> CheckResult:
    resolver = dns.asyncresolver.Resolver()
    resolver.lifetime = t.timeout
    start = time.perf_counter()
    try:
        answer = await resolver.resolve(t.host, t.record)
    except Exception as e:  # dnspython raises many exception types
        return CheckResult(t.name, t.kind, False, None, f"dns {t.record} {t.host} failed: {e.__class__.__name__}")
    records = ", ".join(sorted(r.to_text() for r in answer)[:3])
    return CheckResult(t.name, t.kind, True, _ms(start), f"{t.record} {records}")


async def check_http(t: Target) -> CheckResult:
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=t.timeout, follow_redirects=True) as client:
            r = await client.get(t.url)
    except httpx.HTTPError as e:
        return CheckResult(t.name, t.kind, False, None, f"http error: {e.__class__.__name__}")
    latency = _ms(start)
    if r.status_code != t.expect_status:
        return CheckResult(t.name, t.kind, False, latency, f"status {r.status_code}, expected {t.expect_status}")
    return CheckResult(t.name, t.kind, True, latency, f"status {r.status_code}")


async def check_tls(t: Target) -> CheckResult:
    port = t.port or 443
    ctx = ssl.create_default_context()
    start = time.perf_counter()
    try:
        _, writer = await asyncio.wait_for(
            asyncio.open_connection(t.host, port, ssl=ctx, server_hostname=t.host), timeout=t.timeout
        )
        cert = writer.get_extra_info("peercert")
    except ssl.SSLCertVerificationError as e:
        return CheckResult(t.name, t.kind, False, None, f"certificate invalid: {e.verify_message}")
    except (asyncio.TimeoutError, OSError, ssl.SSLError) as e:
        return CheckResult(t.name, t.kind, False, None, f"tls handshake failed: {e.__class__.__name__} {e}".strip())
    latency = _ms(start)
    # Some servers end TLS sessions abruptly; a messy close is not a failed check.
    writer.close()
    try:
        await asyncio.wait_for(writer.wait_closed(), timeout=2)
    except (asyncio.TimeoutError, OSError, ssl.SSLError):
        pass
    expires = datetime.fromtimestamp(ssl.cert_time_to_seconds(cert["notAfter"]), tz=timezone.utc)
    days = (expires - datetime.now(timezone.utc)).days
    ok = days >= t.tls_warn_days
    detail = f"certificate expires in {days} days ({expires:%Y-%m-%d})"
    return CheckResult(t.name, t.kind, ok, latency, detail)


async def check_system(t: Target) -> CheckResult:
    cpu = await asyncio.to_thread(psutil.cpu_percent, 0.5)
    mem = psutil.virtual_memory().percent
    disk = psutil.disk_usage("/").percent
    problems = []
    if cpu > t.cpu_max:
        problems.append(f"CPU {cpu:.0f}% > {t.cpu_max:.0f}%")
    if mem > t.mem_max:
        problems.append(f"RAM {mem:.0f}% > {t.mem_max:.0f}%")
    if disk > t.disk_max:
        problems.append(f"disk {disk:.0f}% > {t.disk_max:.0f}%")
    detail = f"CPU {cpu:.0f}%, RAM {mem:.0f}%, disk {disk:.0f}%"
    if problems:
        return CheckResult(t.name, t.kind, False, None, "threshold breached: " + "; ".join(problems))
    return CheckResult(t.name, t.kind, True, None, detail)


CHECKS = {
    "ping": check_ping,
    "tcp": check_tcp,
    "dns": check_dns,
    "http": check_http,
    "tls": check_tls,
    "system": check_system,
}


async def run_check(t: Target) -> CheckResult:
    try:
        return await CHECKS[t.kind](t)
    except Exception as e:  # a bug in one check must not stop the monitor
        return CheckResult(t.name, t.kind, False, None, f"check crashed: {e!r}")
