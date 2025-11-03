import asyncio
import socket

from netpulse.checks import run_check
from netpulse.config import Target


def test_tcp_open_and_closed_port():
    async def scenario():
        server = await asyncio.start_server(lambda r, w: w.close(), "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        async with server:
            up = await run_check(Target(name="open", kind="tcp", host="127.0.0.1", port=port, timeout=2))
        # find a port with nothing listening
        s = socket.socket(); s.bind(("127.0.0.1", 0)); free = s.getsockname()[1]; s.close()
        down = await run_check(Target(name="closed", kind="tcp", host="127.0.0.1", port=free, timeout=2))
        return up, down

    up, down = asyncio.run(scenario())
    assert up.ok and up.latency_ms is not None
    assert not down.ok and "refused" in down.detail


def test_ping_localhost():
    r = asyncio.run(run_check(Target(name="lo", kind="ping", host="127.0.0.1", timeout=2)))
    assert r.ok, r.detail


def test_system_thresholds():
    ok = asyncio.run(run_check(Target(name="sys", kind="system", cpu_max=101, mem_max=101, disk_max=101)))
    bad = asyncio.run(run_check(Target(name="sys", kind="system", cpu_max=101, mem_max=101, disk_max=0)))
    assert ok.ok
    assert not bad.ok and "disk" in bad.detail
