"""Strategy advisor of the platform: ``lab.selection`` on the newest walk-forward report.

The report and its returns come from the forward-test repository, mounted read-only in
the API container (``SELECTION_DIR``, by default ``/forward/walkforward``). Only full
reports count (``walkforward-<date>.json``; quick checks are not committed there). A
report is loaded once per file version and checked against the hash of its returns.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from lab.selection import PRESETS, RiskProfile, as_json, candidates_of, select

API_REPS = 2_000
_NAME = re.compile(r"^walkforward-\d{4}-\d{2}-\d{2}\.json$")


class AdvisorUnavailable(RuntimeError):
    """No walk-forward report to advise from."""


def selection_dir() -> Path:
    return Path(os.getenv("SELECTION_DIR", "/forward/walkforward"))


def latest_report(directory: Path | None = None) -> Path:
    directory = directory or selection_dir()
    reports = sorted(p for p in directory.glob("walkforward-*.json") if _NAME.match(p.name))
    if not reports:
        raise AdvisorUnavailable(f"no walk-forward report in {directory}")
    return reports[-1]


@lru_cache(maxsize=4)
def _load(path: str, version: int) -> tuple[dict[str, Any], pd.DataFrame]:
    report_path = Path(path)
    report = json.loads(report_path.read_text())
    returns_path = report_path.with_name(report["returns_file"]["name"])
    digest = hashlib.sha256(returns_path.read_bytes()).hexdigest()
    if not digest.startswith(report["returns_file"]["sha256"]):
        raise AdvisorUnavailable(f"{returns_path.name} does not match {report_path.name}")
    return report, candidates_of(report, pd.read_parquet(returns_path))


def load(directory: Path | None = None) -> tuple[Path, dict[str, Any], pd.DataFrame]:
    path = latest_report(directory)
    report, frame = _load(str(path), path.stat().st_mtime_ns)
    return path, report, frame


def _source(path: Path, report: dict[str, Any], frame: pd.DataFrame) -> dict[str, Any]:
    return {
        "report": path.name,
        "evaluation": report["evaluation"],
        "candidates": list(frame.columns),
    }


def info(directory: Path | None = None) -> dict[str, Any]:
    """What the advisor works from, and the preset profiles."""
    path, report, frame = load(directory)
    return {
        "source": _source(path, report, frame),
        "presets": {name: dataclasses.asdict(p) for name, p in PRESETS.items()},
    }


def advise(
    fields: dict[str, Any], preset: str | None = None, directory: Path | None = None
) -> dict[str, Any]:
    """The selection for a profile: a preset with changes, or the fields alone.

    Raises ``ValueError`` (``SelectionError``) for an invalid profile and
    ``AdvisorUnavailable`` without a report.
    """
    fields = {key: value for key, value in fields.items() if value is not None}
    if preset is not None:
        if preset not in PRESETS:
            raise ValueError(f"unknown preset {preset!r}")
        profile = dataclasses.replace(PRESETS[preset], **fields)
    else:
        profile = RiskProfile(**fields)
    path, report, frame = load(directory)
    result = select(
        frame, profile, reps=API_REPS, periods_per_year=int(report["execution"]["periods_per_year"])
    )
    return as_json({"source": _source(path, report, frame), **result})
