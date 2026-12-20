"""Tuning protocol on a synthetic market: trials, fits, returns, selection, cutoffs, the CLI.

The CNN-LSTM family is tuned in tests/lab/test_neural.py (it needs TensorFlow).
"""

from __future__ import annotations

import hashlib
import json
import math

import numpy as np
import pandas as pd
import pytest

from lab import metrics, tune, tuning
from lab.data import BarRequest

SMALL_GRID = {"logreg": {"C": (0.1, 1.0)}, "gboost": {"max_depth": (2,), "max_iter": (50,)}}
TRAIN_END, VALID_END = "2020-06-30", "2022-06-30"


@pytest.fixture(scope="module")
def market(momentum_market):
    return {f"S{i}": momentum_market(2_500, seed=i) for i in range(3)}


@pytest.fixture(scope="module")
def report(market):
    return tuning.run_tuning(
        market, TRAIN_END, VALID_END, grid=SMALL_GRID, horizons=(1,), entries=(0.5, 0.55)
    )


def test_every_combination_is_a_trial(report):
    # (2 logreg + 1 gboost fits) x 1 horizon x 2 entries x 2 sides
    assert report["n_trials"] == len(report["trials"]) == 12
    assert {t["family"] for t in report["trials"]} == {"logreg", "gboost"}
    assert report["trial_sharpe_std"] > 0


def test_every_fit_is_recorded_once(report):
    # Entry threshold and short side reuse one fit: 2 logreg + 1 gboost fits.
    assert [f["label"] for f in report["fits"]] == [
        "logreg[C=0.1] h=1",
        "logreg[C=1.0] h=1",
        "gboost[max_depth=2,max_iter=50] h=1",
    ]
    for fit in report["fits"]:
        assert fit["seconds"] >= 0 and fit["training_rows"] > 0
        assert fit["model"]["trained_until"].startswith(TRAIN_END)
    assert all(t["label"].startswith(f["label"]) for f, t in zip_fits(report))


def zip_fits(report):
    """Pairs (fit, trial): every trial label starts with the label of its fit."""
    for trial in report["trials"]:
        (fit,) = [f for f in report["fits"] if trial["label"].startswith(f["label"] + " ")]
        yield fit, trial


def test_returns_of_every_reference_and_trial_reproduce_their_metrics(report):
    returns = report["returns"]
    names = [r["name"] for r in report["references"]] + [t["label"] for t in report["trials"]]
    assert list(returns.columns) == names
    assert returns.index.min() > pd.Timestamp(TRAIN_END, tz="UTC") + pd.Timedelta(days=1)
    assert returns.index.max() <= pd.Timestamp(VALID_END, tz="UTC") + pd.Timedelta(days=1)
    assert not returns.isna().any().any()
    for record in [*report["references"], *report["trials"]]:
        name = record.get("label", record.get("name"))
        recomputed = metrics.summarize_returns(returns[name])
        assert recomputed == pytest.approx(record["portfolio"], nan_ok=True)


def test_selection_is_the_best_validation_sharpe_per_family(report):
    for family, label in report["selected"].items():
        family_trials = [t for t in report["trials"] if t["family"] == family]
        best = max(family_trials, key=lambda t: t["portfolio"]["sharpe"])
        assert best["label"] == label


def test_planted_momentum_beats_buy_and_hold(report):
    reference = {r["name"]: r for r in report["references"]}
    best = max(t["portfolio"]["sharpe"] for t in report["trials"])
    assert best > reference["buy_and_hold"]["portfolio"]["sharpe"]
    # Long from the first validation open on: flat only on the first bar.
    assert reference["buy_and_hold"]["mean_exposure"] > 0.99


def test_validation_uses_only_its_period(market):
    """Bars after valid_end never matter; positions exist only after train_end."""
    rewritten = {s: b.copy() for s, b in market.items()}
    for bars in rewritten.values():
        late = bars.index > pd.Timestamp(VALID_END, tz="UTC") + pd.Timedelta(days=1)
        bars.loc[late, ["open", "high", "low", "close"]] *= 3.0
    kwargs = {"grid": SMALL_GRID, "horizons": (1,), "entries": (0.55,), "short_sides": (False,)}
    a = tuning.run_tuning(market, TRAIN_END, VALID_END, **kwargs)
    b = tuning.run_tuning(rewritten, TRAIN_END, VALID_END, **kwargs)
    assert [t["portfolio"] for t in a["trials"]] == [t["portfolio"] for t in b["trials"]]
    assert a["data"]["S0"]["last"].startswith("2022-06-30")


def test_trial_labels_are_unique_and_reports_reproducible(market, report):
    labels = [t["label"] for t in report["trials"]]
    assert len(set(labels)) == len(labels)
    again = tuning.run_tuning(
        market, TRAIN_END, VALID_END, grid=SMALL_GRID, horizons=(1,), entries=(0.5, 0.55)
    )
    assert again["trials"] == report["trials"]


def test_isolated_fits_run_in_a_fresh_process_with_the_same_result(market, report):
    # The network family is isolated by default; here the scikit-learn families are.
    isolated = tuning.run_tuning(
        market,
        TRAIN_END,
        VALID_END,
        grid=SMALL_GRID,
        horizons=(1,),
        entries=(0.5, 0.55),
        isolated=set(SMALL_GRID),
    )
    assert isolated["trials"] == report["trials"]
    pd.testing.assert_frame_equal(isolated["returns"], report["returns"])


def test_train_end_must_precede_valid_end(market):
    with pytest.raises(ValueError, match="before"):
        tuning.run_tuning(market, VALID_END, TRAIN_END, grid=SMALL_GRID)


def test_cli_writes_strict_json(market, tmp_path, monkeypatch, capsys):
    class FakeSource:
        def __init__(self, *args, **kwargs):
            pass

        def get_bars(self, request: BarRequest):
            bars = market[request.symbol]
            return bars.loc[bars.index <= request.end]

    monkeypatch.setattr(tune, "AlpacaBarSource", lambda: None)
    monkeypatch.setattr(tune, "CachedBarSource", FakeSource)
    monkeypatch.setattr(tuning, "DEFAULT_GRID", SMALL_GRID)
    monkeypatch.setattr(
        tune,
        "run_tuning",
        lambda *a, **k: tuning.run_tuning(
            *a, **k, horizons=(1,), entries=(0.55,), short_sides=(False,)
        ),
    )
    out = tmp_path / "report.json"
    arguments = ["--train-end", TRAIN_END, "--valid-end", VALID_END, "--symbols", "S0", "S1"]
    code = tune.main([*arguments, "--out", str(out)])
    assert code == 0
    report = json.loads(out.read_text())  # strict JSON: no NaN tokens
    assert report["universe"] == ["S0", "S1"] and len(report["code"]) == 16
    printed = capsys.readouterr().out
    assert "references:" in printed and "fit time: logreg" in printed
    assert not any(isinstance(v, float) and math.isnan(v) for v in _floats(report))
    assert "returns" not in report and {t["family"] for t in report["trials"]} == set(SMALL_GRID)

    # The returns go to Parquet next to the report; the report holds its fingerprint.
    parquet = tmp_path / "report.returns.parquet"
    assert report["returns_file"]["name"] == parquet.name
    assert report["returns_file"]["sha256"] == hashlib.sha256(parquet.read_bytes()).hexdigest()[:16]
    returns = pd.read_parquet(parquet)
    assert list(returns.columns)[len(report["references"]) :] == [
        t["label"] for t in report["trials"]
    ]
    assert returns.shape == (report["returns_file"]["rows"], report["returns_file"]["columns"])

    tune.main([*arguments, "--families", "logreg", "--out", str(tmp_path / "logreg.json")])
    only = json.loads((tmp_path / "logreg.json").read_text())
    assert {t["family"] for t in only["trials"]} == {"logreg"}


def _floats(value):
    if isinstance(value, dict):
        for v in value.values():
            yield from _floats(v)
    elif isinstance(value, list):
        for v in value:
            yield from _floats(v)
    else:
        yield value


def test_code_fingerprint_changes_with_the_sources(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")
    first = tuning.code_fingerprint(tmp_path)
    (tmp_path / "a.py").write_text("x = 2\n")
    assert tuning.code_fingerprint(tmp_path) != first
    assert np.isfinite(len(first))
