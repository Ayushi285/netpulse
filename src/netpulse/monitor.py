"""The monitoring loop: run every check on an interval, store, alert."""

from __future__ import annotations

import asyncio
import logging

from .alerting import AlertEngine
from .checks import CheckResult, run_check
from .config import Config
from .store import Store

log = logging.getLogger("netpulse.monitor")


async def run_cycle(config: Config, store: Store, engine: AlertEngine) -> list[CheckResult]:
    results = await asyncio.gather(*(run_check(t) for t in config.targets))
    for r in results:
        store.add_result(r)
        await engine.process(r)
    await engine.escalate_overdue()
    return results


async def monitor_forever(config: Config, store: Store, engine: AlertEngine) -> None:
    cycles = 0
    while True:
        try:
            results = await run_cycle(config, store, engine)
            down = [r.target for r in results if not r.ok]
            log.info("cycle done: %d checks, %d failing %s", len(results), len(down), down or "")
        except Exception:
            log.exception("monitor cycle failed")
        cycles += 1
        if cycles % 1000 == 0:
            store.prune()
        await asyncio.sleep(config.interval_seconds)
