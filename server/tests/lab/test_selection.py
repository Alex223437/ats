"""lab.selection: drawdowns, allocations within the risk budget, the choice, the
preference for buy-and-hold without a reliable edge, cash, and the command line."""

from __future__ import annotations

import dataclasses
import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from lab import selection

FAST = {"reps": 800, "seed": 3}


def _returns(t=1500, seed=0, **columns):
    """Daily returns: name=(mean, volatility); buy_and_hold unless given."""
    rng = np.random.default_rng(seed)
    columns = {"buy_and_hold": (0.0004, 0.010), **columns}
    index = pd.bdate_range("2020-01-02", periods=t, tz="UTC")
    market = rng.standard_normal(t)
    data = {}
    for i, (name, (mean, vol)) in enumerate(columns.items()):
        own = rng.standard_normal(t)
        data[name] = mean + vol * (0.6 * market + 0.8 * own if i else market)
    return pd.DataFrame(data, index=index)


def test_max_drawdown_starts_from_the_starting_capital():
    paths = np.array([[0.1, -0.2, 0.05], [0.01, 0.02, 0.03], [-0.1, 0.0, 0.05]])
    assert selection.max_drawdowns(paths) == pytest.approx([0.2, 0.0, 0.1])
    assert selection.cvar(np.r_[np.full(95, 0.01), np.full(5, -0.1)]) == pytest.approx(-0.1)


def test_the_allocation_is_the_largest_share_within_the_drawdown_budget():
    returns = _returns(calm=(0.0003, 0.004), wild=(0.0006, 0.025))
    profile = selection.RiskProfile(max_drawdown=0.15, horizon_years=2, confidence=0.9)
    result = selection.select(returns, profile, **FAST)
    by = {c["name"]: c for c in result["candidates"]}
    assert by["calm"]["allocation"] > by["buy_and_hold"]["allocation"] > by["wild"]["allocation"]
    for c in result["candidates"]:
        assert c["drawdown"]["probability_beyond_limit"] <= 0.1 + 1e-12
    # One step more would break the budget (unless the share is already full).
    wild = by["wild"]["allocation"]
    indices = selection.stationary_indices(
        len(returns), selection.DEFAULT_BLOCK, 800, np.random.default_rng(3), length=504
    )
    above = selection.max_drawdowns((wild + 0.05) * returns["wild"].to_numpy()[indices])
    assert (above > 0.15).mean() > 0.1


def test_the_volatility_cap_limits_the_share():
    returns = _returns()
    profile = selection.RiskProfile(max_drawdown=0.5, max_volatility=0.05)
    bh = selection.select(returns, profile, **FAST)["candidates"][0]
    assert bh["volatility_at_allocation"] <= 0.05 + 1e-12
    assert bh["volatility_at_allocation"] > 0.05 - 0.05 * returns["buy_and_hold"].std() * 252**0.5


def test_a_reliably_better_strategy_is_chosen():
    returns = _returns(better=(0.0012, 0.010))
    result = selection.select(returns, selection.PRESETS["balanced"], **FAST)
    r = result["recommendation"]
    assert (r["strategy"], r["reason"]) == ("better", "best")
    assert r["edge_over_benchmark"] >= 0.9
    best = {c["name"]: c["best_on_paths"] for c in result["candidates"]}
    assert best["better"] > 0.9 and sum(best.values()) == pytest.approx(1.0)


def test_without_a_reliable_edge_buy_and_hold_wins():
    # "slightly" is buy-and-hold plus noise and an edge of 0.01 % a day: better in the
    # median, but far from always.
    returns = _returns()
    noise = np.random.default_rng(9).standard_normal(len(returns))
    returns["slightly"] = returns["buy_and_hold"] + 0.002 * (noise - noise.mean()) + 0.0001
    strict = dataclasses.replace(selection.PRESETS["balanced"], edge_confidence=0.999)
    r = selection.select(returns, strict, **FAST)["recommendation"]
    assert (r["strategy"], r["reason"], r["alternative"]) == (
        "buy_and_hold",
        "no_reliable_edge",
        "slightly",
    )
    assert 0.5 < r["edge_over_benchmark"] < 0.999
    lenient = dataclasses.replace(strict, edge_confidence=0.5)
    r = selection.select(returns, lenient, **FAST)["recommendation"]
    assert (r["strategy"], r["reason"]) == ("slightly", "best")


def test_cash_when_nothing_fits_or_nothing_gains():
    tight = selection.RiskProfile(max_drawdown=0.001, horizon_years=3, confidence=0.99)
    result = selection.select(_returns(other=(0.0004, 0.02)), tight, **FAST)
    assert result["recommendation"]["strategy"] == "cash"
    assert result["recommendation"]["reason"] == "nothing_fits"
    assert all(c["allocation"] == 0 for c in result["candidates"])

    losing = pd.DataFrame({"buy_and_hold": _returns()["buy_and_hold"] - 0.002})
    result = selection.select(losing, selection.PRESETS["aggressive"], **FAST)
    assert result["recommendation"]["reason"] in {"no_gain", "nothing_fits"}
    assert result["recommendation"]["strategy"] == "cash"


def test_same_days_for_every_candidate_and_reproducible():
    returns = _returns()
    returns["twin"] = returns["buy_and_hold"]
    a = selection.select(returns, selection.PRESETS["balanced"], **FAST)
    b = selection.select(returns, selection.PRESETS["balanced"], **FAST)
    assert a == b
    first, twin = a["candidates"][0], a["candidates"][1]
    assert first["horizon_return"] == twin["horizon_return"]
    assert twin["beats_benchmark"] == 0.0  # never strictly above its twin
    assert a["recommendation"]["strategy"] == "buy_and_hold"  # ties go to the first


@pytest.mark.parametrize(
    "fields",
    [
        {"max_drawdown": 0},
        {"max_drawdown": 1.5},
        {"max_drawdown": 0.2, "horizon_years": 0},
        {"max_drawdown": 0.2, "confidence": 1.0},
        {"max_drawdown": 0.2, "max_volatility": -1},
        {"max_drawdown": 0.2, "edge_confidence": 0.3},
    ],
)
def test_profiles_are_validated(fields):
    with pytest.raises(selection.SelectionError):
        selection.RiskProfile(**fields)


def _walk_forward(tmp_path, returns):
    path = tmp_path / "wf.returns.parquet"
    full = returns.copy()
    full.loc[full.index[:100], "gboost walk-forward"] = np.nan  # before the first choice
    full.to_parquet(path)
    report = {
        "kind": "walk-forward",
        "execution": {"periods_per_year": 252},
        "references": [{"name": "buy_and_hold"}, {"name": "sma"}],
        "selected": {"gboost": "gboost walk-forward"},
        "evaluation": {
            "first": str(returns.index[100]),
            "last": str(returns.index[-1]),
            "days": len(returns) - 100,
        },
        "returns_file": {
            "name": path.name,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()[:16],
        },
    }
    report_path = tmp_path / "wf.json"
    report_path.write_text(json.dumps(report))
    return report_path, report


def test_candidates_are_the_tradable_strategies_on_the_evaluation_span(tmp_path):
    returns = _returns(sma=(0.0002, 0.007), **{"gboost walk-forward": (0.0005, 0.01)})
    returns["trial[x]"] = 0.0
    _, report = _walk_forward(tmp_path, returns)
    frame = selection.candidates_of(report, returns)
    assert list(frame.columns) == ["buy_and_hold", "sma", "gboost walk-forward"]
    assert len(frame) == len(returns) - 100
    with pytest.raises(selection.SelectionError, match="walk-forward report"):
        selection.candidates_of({**report, "kind": None}, returns)


def test_cli_prints_and_writes_once(tmp_path, capsys):
    returns = _returns(sma=(0.0002, 0.007), **{"gboost walk-forward": (0.0005, 0.01)})
    report_path, _ = _walk_forward(tmp_path, returns)
    out = tmp_path / "selection.json"
    args = ["--report", str(report_path), "--profile", "balanced", "--reps", "300"]
    assert selection.main([*args, "--max-drawdown", "0.25", "--out", str(out)]) == 0
    written = json.loads(out.read_text())
    assert written["profile"]["max_drawdown"] == 0.25
    assert written["profile"]["horizon_years"] == 3
    assert written["days"] == len(returns) - 100
    printed = capsys.readouterr().out
    assert "recommendation:" in printed and "gboost walk-forward" in printed
    with pytest.raises(SystemExit, match="never overwritten"):
        selection.main([*args, "--out", str(out)])
    with pytest.raises(SystemExit):
        selection.main(["--report", str(report_path)])  # neither a profile nor a limit
