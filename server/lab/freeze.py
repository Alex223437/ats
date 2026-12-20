"""Command line: freeze the strategies selected by a tuning report, or verify a freeze.

On the server (the Alpaca keys are in the API image)::

    docker compose -f deploy/docker-compose.yml run --rm --no-deps server \\
        python -m lab.freeze --report .lab_cache/tuning/<report>.json --end 2026-12-18
    docker compose -f deploy/docker-compose.yml run --rm --no-deps server \\
        python -m lab.freeze --verify .lab_cache/registry/2026-12-18

The rules and the selected trial of every family are refitted on all bars from the
report's start to ``--end`` (a trading day after the validation period, with a bar of
every instrument). ``--verify`` loads every frozen strategy with all checks.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from . import registry
from .data import AlpacaBarSource, BarRequest, CachedBarSource
from .tuning import end_of_day


def _verify(root: Path) -> int:
    for name, frozen in registry.load_registry(root).items():
        manifest = frozen.manifest
        selected = manifest["selected_by"] or {}
        print(
            f"{name:<14} ok  trained until {manifest['trained_until'][:10]}"
            f"  files {len(manifest['files'])}  {selected.get('label', '')}"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m lab.freeze", description=__doc__.split("\n")[0]
    )
    parser.add_argument("--report", help="tuning report (JSON) whose selection is frozen")
    parser.add_argument("--end", help="freeze date: the last bar the models are fitted on")
    parser.add_argument("--out", help="registry directory (default .lab_cache/registry/<end>)")
    parser.add_argument("--cache", default=".lab_cache/bars")
    parser.add_argument("--verify", metavar="DIR", help="load and check an existing freeze")
    args = parser.parse_args(argv)
    if args.verify:
        return _verify(Path(args.verify))
    if not (args.report and args.end):
        parser.error("--report and --end are needed to freeze")

    report_path = Path(args.report)
    report = json.loads(report_path.read_text())
    end = end_of_day(args.end)
    if end <= pd.Timestamp(report["periods"]["valid_end"]):
        parser.error("the freeze date must follow the validation period of the report")
    out = Path(args.out or f".lab_cache/registry/{args.end}")

    source = CachedBarSource(AlpacaBarSource(), args.cache)
    bars = {}
    for symbol in report["universe"]:
        frame = source.get_bars(BarRequest(symbol, report["start"], args.end))
        print(
            f"{symbol:<6} {len(frame):5d} bars  {frame.index[0].date()} .. {frame.index[-1].date()}"
        )
        if frame.index[-1].date() != end.date():
            parser.error(f"{symbol} has no bar on {args.end}: freeze on a trading day with data")
        bars[symbol] = frame

    index = registry.freeze_selection(
        report,
        bars,
        args.end,
        out,
        report_path.name,
        registry.sha256_file(report_path),
        progress=lambda message: print(message, flush=True),
    )
    print(f"{len(index['strategies'])} strategies frozen until {index['frozen_until']}")
    index_path = out / registry.REGISTRY
    print(f"registry: {index_path}  sha256 {registry.sha256_file(index_path)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
