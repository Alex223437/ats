"""services.walkforward_service: the walk-forward evaluation as the platform shows it."""

from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from services import walkforward_service
from services.advisor_service import AdvisorUnavailable

MODEL = "gboost walk-forward"


def _write(directory, tests=True):
    """A report over 2018 to 2021 whose evaluation starts in 2020, and its tests."""
    index = pd.bdate_range("2018-01-02", "2021-12-31", tz="UTC") + pd.Timedelta(hours=5)
    rng = np.random.default_rng(0)
    market = rng.normal(0.0004, 0.01, len(index))
    returns = pd.DataFrame(
        {"buy_and_hold": market, "sma_50_200": market / 2, MODEL: market * 1.1}, index=index
    )
    evaluated = index[index.year >= 2020]
    returns.loc[index.year < 2020, MODEL] = np.nan
    parquet = directory / "walkforward-2022-01-03.returns.parquet"
    returns.to_parquet(parquet)

    def item(name):
        part = returns[name].dropna()
        years = {
            str(year): {"return": float((1 + r).prod() - 1), "sharpe": float("nan")}
            for year, r in part.groupby(part.index.year)
        }
        metrics = dict.fromkeys((*walkforward_service.METRICS, "sortino"), 0.5)
        return {"name": name, "portfolio": metrics, "per_year": years}

    trial = {"params": {"max_depth": 2}, "horizon": 1, "entry": 0.5, "allow_short": False}
    report = {
        "kind": "walk-forward",
        "universe": ["SPY"],
        "periods": {"first_year": 2018, "end": str(index[-1])},
        "execution": {"periods_per_year": 252, "costs": {"slippage_bps": 5.0}},
        "references": [item("buy_and_hold"), item("sma_50_200")],
        "selections": [item(MODEL)],
        "selected": {"gboost": MODEL},
        "trials": [{"label": "depth 2", **trial}],
        "choices": {"gboost": [{"year": y, "label": "depth 2"} for y in (2020, 2021)]},
        "evaluation": {
            "first": str(evaluated[0]),
            "last": str(evaluated[-1]),
            "days": len(evaluated),
        },
        "returns_file": {
            "name": parquet.name,
            "sha256": hashlib.sha256(parquet.read_bytes()).hexdigest()[:16],
        },
    }
    path = directory / "walkforward-2022-01-03.json"
    path.write_text(json.dumps(report))
    if tests:
        test = {
            "sharpe_difference": 0.1,
            "sharpe_difference_interval": [-0.2, 0.4],
            "p_sharpe_difference": 0.2,
            "p_sharpe_difference_holm": 0.4,
        }
        search = {"models": 180, "reality_check": 0.99, "spa_consistent": 0.98}
        path.with_name(path.stem + ".stats.json").write_text(
            json.dumps(
                {
                    "source": {"report_sha256": hashlib.sha256(path.read_bytes()).hexdigest()},
                    "strategies": {"sma_50_200": test, "gboost": test},
                    "search": {"all": search},
                }
            )
        )
    return path, returns.loc[evaluated]


def test_results_tests_and_choices_of_the_evaluated_years(tmp_path):
    path, returns = _write(tmp_path)
    result = walkforward_service.overview(tmp_path)
    json.dumps(result, allow_nan=False)
    assert result["report"] == path.name
    assert result["benchmark"]["name"] == "buy_and_hold"
    assert result["benchmark"]["comparison"] is None
    rule, model = result["strategies"]
    assert (rule["name"], rule["kind"], rule["choices"]) == ("sma_50_200", "rule", None)
    assert (model["name"], model["kind"]) == (MODEL, "model")
    assert model["choices"][0] == {
        "year": 2020,
        "params": {"max_depth": 2},
        "horizon": 1,
        "entry": 0.5,
        "allow_short": False,
    }
    # The rules have results since 2018, only the evaluated years are shown.
    assert list(rule["per_year"]) == list(model["per_year"]) == ["2020", "2021"]
    assert model["comparison"]["difference_interval"] == [-0.2, 0.4]
    assert model["comparison"]["p_holm"] == 0.4
    assert result["search"] == {"variants": 180, "reality_check": 0.99, "spa": 0.98}


def test_the_curve_is_the_growth_at_the_end_of_every_week(tmp_path):
    _, returns = _write(tmp_path)
    curve = walkforward_service.overview(tmp_path)["curve"]
    growth = (1 + returns).cumprod() - 1
    assert curve[-1]["date"] == returns.index[-1].date().isoformat()
    for name in returns:
        assert curve[-1][name] == pytest.approx(growth[name].iloc[-1])
    days = pd.DatetimeIndex([point["date"] for point in curve])
    assert (days.dayofweek == 4).all()  # business days without holidays end on Friday
    assert len(curve) == 105


def test_without_tests_there_is_no_verdict_and_foreign_tests_are_refused(tmp_path):
    path, _ = _write(tmp_path, tests=False)
    result = walkforward_service.overview(tmp_path)
    assert result["search"] is None
    assert all(item["comparison"] is None for item in result["strategies"])
    foreign = {"source": {"report_sha256": "0" * 64}}
    path.with_name(path.stem + ".stats.json").write_text(json.dumps(foreign))
    with pytest.raises(AdvisorUnavailable, match="does not belong"):
        walkforward_service.overview(tmp_path)


def test_no_report(tmp_path):
    with pytest.raises(AdvisorUnavailable):
        walkforward_service.overview(tmp_path)
