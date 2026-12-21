"""services.advisor_service: the newest full walk-forward report, presets, validation."""

from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from services import advisor_service


def _report(directory, name="walkforward-2026-12-20", seed=0):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2020-01-02", periods=1200, tz="UTC")
    market = rng.normal(0.0004, 0.01, len(index))
    returns = pd.DataFrame(
        {
            "buy_and_hold": market,
            "sma_50_200": market * (rng.random(len(index)) > 0.3),
            "gboost walk-forward": market + rng.normal(0, 0.003, len(index)),
        },
        index=index,
    )
    returns.loc[returns.index[:200], "gboost walk-forward"] = np.nan
    parquet = directory / f"{name}.returns.parquet"
    returns.to_parquet(parquet)
    report = {
        "kind": "walk-forward",
        "execution": {"periods_per_year": 252},
        "references": [{"name": "buy_and_hold"}, {"name": "sma_50_200"}],
        "selected": {"gboost": "gboost walk-forward"},
        "evaluation": {
            "first": str(index[200]),
            "last": str(index[-1]),
            "days": len(index) - 200,
        },
        "returns_file": {
            "name": parquet.name,
            "sha256": hashlib.sha256(parquet.read_bytes()).hexdigest()[:16],
        },
    }
    path = directory / f"{name}.json"
    path.write_text(json.dumps(report))
    return path


def test_the_newest_full_report_is_used(tmp_path):
    with pytest.raises(advisor_service.AdvisorUnavailable):
        advisor_service.latest_report(tmp_path)
    _report(tmp_path, "walkforward-2026-12-20")
    _report(tmp_path, "walkforward-2026-12-21-check")  # a quick check is not a report
    newest = _report(tmp_path, "walkforward-2027-01-05")
    (tmp_path / "walkforward-2027-01-05.stats.json").write_text("{}")
    assert advisor_service.latest_report(tmp_path) == newest


def test_info_names_the_source_and_the_presets(tmp_path):
    _report(tmp_path)
    info = advisor_service.info(tmp_path)
    assert info["source"]["report"] == "walkforward-2026-12-20.json"
    assert info["source"]["candidates"] == ["buy_and_hold", "sma_50_200", "gboost walk-forward"]
    assert set(info["presets"]) == {"conservative", "balanced", "aggressive"}
    assert info["presets"]["balanced"]["max_drawdown"] == 0.2


def test_advice_from_a_preset_with_changes_is_strict_json(tmp_path):
    _report(tmp_path)
    result = advisor_service.advise(
        {"max_drawdown": 0.25, "confidence": None}, "balanced", tmp_path
    )
    assert result["profile"]["max_drawdown"] == 0.25
    assert result["profile"]["confidence"] == 0.9  # unchanged from the preset
    assert result["method"]["reps"] == advisor_service.API_REPS
    assert result["days"] == 1000
    assert result["recommendation"]["strategy"] in {
        "cash",
        "buy_and_hold",
        "sma_50_200",
        "gboost walk-forward",
    }
    json.dumps(result, allow_nan=False)


def test_invalid_profiles_and_broken_reports_are_refused(tmp_path):
    path = _report(tmp_path)
    with pytest.raises(ValueError, match="max_drawdown"):
        advisor_service.advise({"max_drawdown": 2.0}, None, tmp_path)
    with pytest.raises(ValueError, match="unknown preset"):
        advisor_service.advise({}, "reckless", tmp_path)
    report = json.loads(path.read_text())
    report["returns_file"]["sha256"] = "0" * 16
    path.write_text(json.dumps(report))
    with pytest.raises(advisor_service.AdvisorUnavailable, match="does not match"):
        advisor_service.advise({}, "balanced", tmp_path)
