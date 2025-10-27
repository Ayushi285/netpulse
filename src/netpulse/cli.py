"""Command line entry point: `netpulse run | check | report`."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from .alerting import AlertEngine, Notifier
from .config import load_config
from .monitor import run_cycle
from .report import build_report
from .store import Store


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="netpulse", description="Infrastructure and uptime monitoring")
    p.add_argument("-c", "--config", default="netpulse.yaml", help="path to YAML config")
    sub = p.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run", help="start the monitor and web dashboard")
    run.add_argument("--host", default="127.0.0.1")
    run.add_argument("--port", type=int, default=8080)

    sub.add_parser("check", help="run every check once and print the results")

    rep = sub.add_parser("report", help="print a shift handover report (Markdown)")
    rep.add_argument("--hours", type=float, default=8)
    rep.add_argument("--analyst", default="")
    rep.add_argument("-o", "--output", help="write to file instead of stdout")

    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    config = load_config(args.config)

    if args.cmd == "run":
        import uvicorn

        from .web import create_app

        uvicorn.run(create_app(config), host=args.host, port=args.port, log_level="warning")
        return 0

    store = Store(config.database)
    if args.cmd == "check":
        engine = AlertEngine(config, store, Notifier(config.escalation.webhook_url))
        results = asyncio.run(run_cycle(config, store, engine))
        width = max(len(r.target) for r in results) if results else 10
        for r in results:
            lat = f"{r.latency_ms:>8.1f} ms" if r.latency_ms is not None else "       -   "
            print(f"{'UP  ' if r.ok else 'DOWN'}  {r.target:<{width}}  {r.kind:<6} {lat}  {r.detail}")
        return 0 if all(r.ok for r in results) else 1

    text = build_report(config, store, args.hours, args.analyst)
    if args.output:
        Path(args.output).write_text(text)
        print(f"report written to {args.output}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
