"""The walk-forward evaluation for the platform: results, tests and yearly choices.

Reads the newest full report of ``lab.walkforward`` (the one the advisor works from) and
the statistical tests ``lab.stats`` wrote next to it; nothing is computed again except the
growth curves, from the report's own daily returns.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from lab.stats import DEFAULT_BENCHMARK, strict_json
from services import advisor_service
from services.advisor_service import AdvisorUnavailable

METRICS = ("total_return", "cagr", "volatility", "sharpe", "max_drawdown")


def _tests(report_path: Path) -> dict[str, Any] | None:
    """The statistics of this very report; None when they have not been computed."""
    path = report_path.with_name(report_path.stem + ".stats.json")
    if not path.exists():
        return None
    tests = json.loads(path.read_text())
    if tests["source"]["report_sha256"] != hashlib.sha256(report_path.read_bytes()).hexdigest():
        raise AdvisorUnavailable(f"{path.name} does not belong to {report_path.name}")
    return tests


def _comparison(test: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """The Sharpe ratio against buy-and-hold, in the shape of the platform's backtest."""
    if test is None:
        return None
    return {
        "difference": test["sharpe_difference"],
        "difference_interval": test["sharpe_difference_interval"],
        "p": test["p_sharpe_difference"],
        "p_holm": test["p_sharpe_difference_holm"],
    }


def _curve(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Growth since the first day, on the last trading day of every week."""
    growth = (1 + frame).cumprod() - 1
    weeks = pd.Series([stamp.isocalendar()[:2] for stamp in growth.index], index=growth.index)
    weekly = growth[weeks != weeks.shift(-1)]
    return [
        {"date": stamp.date().isoformat(), **{name: float(value) for name, value in row.items()}}
        for stamp, row in weekly.iterrows()
    ]


@lru_cache(maxsize=2)
def _overview(path: str, version: int, tests_version: int | None) -> dict[str, Any]:
    report_path, report, frame = advisor_service.load(Path(path).parent)
    tests = _tests(report_path)
    first_year = pd.Timestamp(report["evaluation"]["first"]).year
    trials = {trial["label"]: trial for trial in report["trials"]}
    families = {name: family for family, name in report["selected"].items()}

    def entry(item: Mapping[str, Any]) -> dict[str, Any]:
        name = item["name"]
        family = families.get(name)
        test = (tests or {}).get("strategies", {}).get(family or name)
        return {
            "name": name,
            "kind": "model" if family else "rule",
            "metrics": {key: item["portfolio"][key] for key in METRICS},
            "per_year": {
                year: value["return"]
                for year, value in item["per_year"].items()
                if int(year) >= first_year
            },
            "comparison": _comparison(test),
            "choices": [
                {
                    "year": choice["year"],
                    **{
                        key: trials[choice["label"]][key]
                        for key in ("params", "horizon", "entry", "allow_short")
                    },
                }
                for choice in report["choices"][family]
            ]
            if family
            else None,
        }

    items = {item["name"]: item for item in [*report["references"], *report["selections"]]}
    entries = [entry(items[name]) for name in frame.columns]
    search = (tests or {}).get("search", {}).get("all")
    return strict_json(
        {
            "report": report_path.name,
            "evaluation": report["evaluation"],
            "first_test_year": report["periods"]["first_year"],
            "universe": report["universe"],
            "slippage_bps": report["execution"]["costs"]["slippage_bps"],
            "benchmark": next(e for e in entries if e["name"] == DEFAULT_BENCHMARK),
            "strategies": [e for e in entries if e["name"] != DEFAULT_BENCHMARK],
            "search": {
                "variants": search["models"],
                "reality_check": search["reality_check"],
                "spa": search["spa_consistent"],
            }
            if search
            else None,
            "curve": _curve(frame),
        }
    )


def overview(directory: Path | None = None) -> dict[str, Any]:
    """The newest walk-forward evaluation; ``AdvisorUnavailable`` without a report."""
    path = advisor_service.latest_report(directory)
    tests = path.with_name(path.stem + ".stats.json")
    return _overview(
        str(path), path.stat().st_mtime_ns, tests.stat().st_mtime_ns if tests.exists() else None
    )
