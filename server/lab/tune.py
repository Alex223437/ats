"""Command line: tune the strategies on Alpaca data and write the full report.

Run inside the API image on the server (the Alpaca keys are in its environment)::

    docker compose -f deploy/docker-compose.yml run --rm --no-deps server \\
        python -m lab.tune --train-end 2023-12-31 --valid-end 2026-11-30

Bars are cached as Parquet (``--cache``), the report is JSON (``--out``); NaN values are
written as null.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path
from typing import Any

from .data import AlpacaBarSource, BarRequest, CachedBarSource
from .tuning import code_fingerprint, run_tuning
from .universe import DATA_START, UNIVERSE


def _clean(value: Any) -> Any:
    """JSON without NaN: NaN and infinities become null."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_clean(v) for v in value]
    return value


def _summary(report: dict[str, Any]) -> str:
    lines = ["references:"]
    for ref in report["references"]:
        p = ref["portfolio"]
        lines.append(
            f"  {ref['name']:<22} Sharpe {p['sharpe']:6.3f}  CAGR {p['cagr']:7.2%}"
            f"  MaxDD {p['max_drawdown']:7.2%}"
        )
    for family, label in report["selected"].items():
        family_trials = sorted(
            (
                t
                for t in report["trials"]
                if t["family"] == family and t["portfolio"]["sharpe"] is not None
            ),
            key=lambda t: -t["portfolio"]["sharpe"],
        )
        lines.append(f"{family}: {len(family_trials)} trials, best five:")
        for t in family_trials[:5]:
            p = t["portfolio"]
            marker = "*" if t["label"] == label else " "
            lines.append(
                f" {marker} {t['label']:<60} Sharpe {p['sharpe']:6.3f}"
                f"  CAGR {p['cagr']:7.2%}  MaxDD {p['max_drawdown']:7.2%}"
                f"  exposure {t['mean_exposure']:5.1%}"
            )
    lines.append(f"trials: {report['n_trials']}, std of trial Sharpe: {report['trial_sharpe_std']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m lab.tune", description=__doc__.split("\n")[0])
    parser.add_argument("--start", default=DATA_START)
    parser.add_argument("--train-end", required=True)
    parser.add_argument("--valid-end", required=True)
    parser.add_argument("--symbols", nargs="+", default=list(UNIVERSE))
    parser.add_argument("--cache", default=".lab_cache/bars")
    parser.add_argument("--out", default=None)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)

    source = CachedBarSource(AlpacaBarSource(), args.cache)
    bars = {}
    for symbol in args.symbols:
        bars[symbol] = source.get_bars(BarRequest(symbol, args.start, args.valid_end))
        frame = bars[symbol]
        print(
            f"{symbol:<6} {len(frame):5d} bars  {frame.index[0].date()} .. {frame.index[-1].date()}"
        )

    report = run_tuning(
        bars,
        args.train_end,
        args.valid_end,
        progress=print if args.verbose else (lambda message: None),
    )
    report = {
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "code": code_fingerprint(),
        "start": args.start,
        "universe": list(args.symbols),
        **report,
    }
    out = Path(args.out or f".lab_cache/tuning/tuning-{dt.date.today().isoformat()}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(_clean(report), indent=2, allow_nan=False))
    print(_summary(_clean(report)))
    print(f"report: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
