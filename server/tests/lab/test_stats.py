"""lab.stats: the deflated Sharpe ratio against the paper's example, the bootstrap
pieces, the Reality Check and SPA on constructed data, Holm, and a whole evaluation
of a small tuning report through the command line."""

from __future__ import annotations

import hashlib
import json
import math

import numpy as np
import pandas as pd
import pytest

from lab import stats


def test_deflated_sharpe_ratio_reproduces_the_example_of_bailey_and_lopez_de_prado():
    # Annual SR 2.5 over 5 years of 250 days, skew -3, kurtosis 10, 100 trials whose
    # annualized Sharpe ratios have a variance of 0.5: SR0 = 0.1132, DSR = 0.9004.
    sr = 2.5 / math.sqrt(250)
    dsr, sr0 = stats.deflated_sharpe_ratio(sr, 1250, -3.0, 10.0, 0.5 / 250, 100)
    assert sr0 == pytest.approx(0.1132, abs=1e-4)
    assert dsr == pytest.approx(0.9004, abs=5e-4)


def test_probabilistic_sharpe_ratio_and_minimum_track_record():
    assert stats.probabilistic_sharpe_ratio(0.1, 0.1, 500, 0.0, 3.0) == pytest.approx(0.5)
    normal = stats.NORMAL.cdf(0.1 * math.sqrt(499) / math.sqrt(1 + 0.1**2 / 2))
    assert stats.probabilistic_sharpe_ratio(0.1, 0.0, 500, 0.0, 3.0) == pytest.approx(normal)
    # Negative skew and fat tails make the same estimate less convincing.
    assert stats.probabilistic_sharpe_ratio(0.1, 0.0, 500, -1.0, 8.0) < normal

    trl = stats.min_track_record_length(0.1, 0.0, -0.5, 5.0)
    assert stats.probabilistic_sharpe_ratio(0.1, 0.0, trl, -0.5, 5.0) == pytest.approx(0.95)
    assert stats.min_track_record_length(0.0, 0.0, 0.0, 3.0) is None
    # More trials raise the bar, from zero for a single one and without a jump between.
    assert stats.expected_max_sharpe(0.01, 1000) > stats.expected_max_sharpe(0.01, 10) > 0
    assert stats.expected_max_sharpe(0.01, 1) == stats.expected_max_sharpe(0.01, 1.1) == 0.0
    grid = [stats.expected_max_sharpe(1.0, n) for n in np.linspace(1, 3, 41)]
    assert np.all(np.diff(grid) >= 0) and np.max(np.diff(grid)) < 0.06
    # The exact expectation of the larger of two standard normals is 1/sqrt(pi).
    assert stats.expected_max_sharpe(1.0, 2) == pytest.approx(1 / math.sqrt(math.pi), abs=0.05)


def test_moments_and_effective_trials():
    rng = np.random.default_rng(1)
    x = rng.standard_normal(200_000)
    mean, std, skew, kurt = stats.moments(x)
    assert (abs(mean), std, abs(skew), kurt) == pytest.approx((0, 1, 0, 3), abs=0.03)
    with pytest.raises(stats.StatsError):
        stats.moments(np.ones(10))

    base = rng.standard_normal((500, 1))
    assert stats.effective_trials(np.hstack([base] * 5)) == pytest.approx(1.0)
    two = np.hstack([base] * 3 + [rng.standard_normal((500, 1))] * 3)
    assert stats.effective_trials(two) == pytest.approx(2.0, abs=0.05)
    assert stats.effective_trials(rng.standard_normal((5000, 10))) > 9.5


def test_holm():
    assert stats.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert stats.holm([0.5, 0.001]) == pytest.approx([0.5, 0.002])
    assert stats.holm([0.9, 0.8]) == pytest.approx([1.0, 1.0])


def test_stationary_indices_have_the_requested_mean_block_length():
    rng = np.random.default_rng(7)
    idx = stats.stationary_indices(500, 8, 400, rng)
    assert idx.shape == (400, 500) and idx.min() >= 0 and idx.max() < 500
    continues = (np.diff(idx, axis=1) == 1) | ((idx[:, 1:] == 0) & (idx[:, :-1] == 499))
    # A block ends with probability 1/8 (or continues by chance at the right place).
    assert 1 - continues.mean() == pytest.approx(1 / 8 * (1 - 1 / 500), abs=0.005)
    again = stats.stationary_indices(500, 8, 400, np.random.default_rng(7))
    assert (idx == again).all()
    with pytest.raises(stats.StatsError):
        stats.stationary_indices(10, 0.5, 1, rng)


def test_bootstrap_variance_is_the_sample_variance_without_blocks():
    rng = np.random.default_rng(3)
    x = rng.standard_normal((301, 4))
    variance = stats.BootstrapVariance(301, 1)(x)
    assert variance == pytest.approx(x.var(axis=0), rel=1e-12)
    # Positive autocorrelation raises the variance of the mean with longer blocks.
    walk = np.convolve(rng.standard_normal(1000), np.ones(10), mode="same")[:, None]
    assert stats.BootstrapVariance(1000, 20)(walk)[0] > 3 * walk.var()


def test_optimal_block_length_is_short_for_noise_and_long_for_persistent_series():
    rng = np.random.default_rng(5)
    noise = stats.optimal_block_length(rng.standard_normal(1000))
    ar = np.zeros(1000)
    shocks = rng.standard_normal(1000)
    for i in range(1, 1000):
        ar[i] = 0.8 * ar[i - 1] + shocks[i]
    assert noise < 3 < stats.optimal_block_length(ar)


def _excess(rng, t, means):
    return rng.standard_normal((t, len(means))) * 0.01 + np.asarray(means)


def test_spa_finds_real_skill_and_does_not_invent_it():
    rng = np.random.default_rng(11)
    t = 750
    indices = stats.stationary_indices(t, 5, 1000, np.random.default_rng(12))

    null = stats.spa(_excess(rng, t, [0.0] * 20), indices, 5)
    assert min(null["reality_check"], null["spa_consistent"]) > 0.05

    skilled = stats.spa(_excess(rng, t, [0.0] * 19 + [0.002]), indices, 5)
    assert skilled["best"] == 19
    assert skilled["reality_check"] < 0.01 and skilled["spa_consistent"] < 0.01
    assert skilled["spa_lower"] <= skilled["spa_consistent"] <= skilled["spa_upper"]


def test_the_mean_of_one_poor_strategy_is_not_given_even_odds():
    # The consistent SPA p-value centres a clearly poor model on its own mean (about
    # 0.5 with one model); the test of one mean uses the boundary of the null.
    rng = np.random.default_rng(31)
    indices = stats.stationary_indices(750, 5, 1000, np.random.default_rng(32))
    poor = stats.spa(_excess(rng, 750, [-0.002]), indices, 5)
    assert poor["spa_upper"] > 0.99 and 0.2 < poor["spa_consistent"] < 0.8


def test_spa_is_not_drowned_by_poor_models_unlike_the_reality_check():
    # Hansen's argument: adding many bad alternatives inflates White's p-value.
    rng = np.random.default_rng(21)
    t = 750
    indices = stats.stationary_indices(t, 5, 1000, np.random.default_rng(22))
    good = _excess(rng, t, [0.0009])
    poor = rng.standard_normal((t, 300)) * 0.03 - 0.004
    alone = stats.spa(good, indices, 5)
    crowded = stats.spa(np.hstack([good, poor]), indices, 5)
    assert crowded["reality_check"] > alone["reality_check"] + 0.05
    assert crowded["spa_consistent"] < crowded["reality_check"]
    assert crowded["spa_consistent"] == pytest.approx(alone["spa_consistent"], abs=0.03)


def test_bootstrap_sharpe_matches_the_sample_sharpe_on_the_identity_sample():
    rng = np.random.default_rng(4)
    x = rng.standard_normal((200, 2)) * 0.01 + 0.001
    identity = np.arange(200)[None, :]
    boot = stats.bootstrap_sharpe(x, stats._counts(identity, 200))
    assert boot[0] == pytest.approx([stats.sharpe(x[:, 0]), stats.sharpe(x[:, 1])])


def _report(tmp_path, t=400, seed=0):
    """A tuning report of two families and two rules over constructed returns."""
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2024-01-02", periods=t, tz="UTC", name="timestamp")
    market = rng.standard_normal(t) * 0.01 + 0.0004
    columns = {
        "buy_and_hold": market,
        "sma_50_200": market * (rng.random(t) > 0.3),
        "rsi_14_30_70": market * (rng.random(t) > 0.6),
    }
    trials = []
    for family, count, edge in (("logreg", 6, 0.0), ("gboost", 10, 0.0006)):
        for i in range(count):
            label = f"{family}[{i}]"
            columns[label] = market + rng.standard_normal(t) * 0.004 + (edge if i == 0 else 0.0)
            trials.append({"label": label, "family": family})
    returns = pd.DataFrame(columns, index=index)
    path = tmp_path / "returns.parquet"
    returns.to_parquet(path)
    report = {
        "execution": {"periods_per_year": 252},
        "references": [{"name": n} for n in ("buy_and_hold", "sma_50_200", "rsi_14_30_70")],
        "trials": trials,
        "selected": {"logreg": "logreg[0]", "gboost": "gboost[0]"},
        "returns_file": {
            "name": path.name,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()[:16],
        },
    }
    report_path = tmp_path / "tuning.json"
    report_path.write_text(json.dumps(report))
    return report_path, report, returns


def test_evaluate_reports_every_test_for_rules_and_selected_models(tmp_path):
    _, report, returns = _report(tmp_path)
    result = stats.evaluate(report, returns, reps=300, seed=1)

    assert set(result["strategies"]) == {"sma_50_200", "rsi_14_30_70", "logreg", "gboost"}
    bench = result["benchmark"]
    assert bench["name"] == "buy_and_hold"
    assert bench["sharpe"] == pytest.approx(stats.sharpe(returns["buy_and_hold"]) * math.sqrt(252))
    gboost = result["strategies"]["gboost"]
    assert gboost["kind"] == "model" and gboost["label"] == "gboost[0]"
    assert gboost["sharpe"] == pytest.approx(stats.sharpe(returns["gboost[0]"]) * math.sqrt(252))
    low, high = gboost["sharpe_interval"]
    assert low < gboost["sharpe"] < high and 0 <= gboost["psr"] <= 1
    for deflated, unit in ((gboost["deflated"], "sharpe"), (gboost["excess"]["deflated"], "ir")):
        family, everything = deflated["family"], deflated["all"]
        assert (family["trials"], everything["trials"]) == (10, 16)
        assert 1 <= family["effective_trials"] <= 10
        assert everything[f"expected_max_{unit}"] >= everything[f"expected_max_{unit}_effective"]
        assert everything[f"expected_max_{unit}"] > 0 and 0 <= everything["dsr"] <= 1
    # The trials share the market, so their excess returns are less alike than their returns.
    assert (
        gboost["deflated"]["all"]["effective_trials"]
        < gboost["excess"]["deflated"]["all"]["effective_trials"]
    )
    assert "deflated" not in result["strategies"]["sma_50_200"]

    excess = (returns["gboost[0]"] - returns["buy_and_hold"]).to_numpy()
    influence = gboost["excess"]["influence"]
    largest = np.argsort(-np.abs(excess))
    assert [d["excess"] for d in influence["days"]] == pytest.approx(excess[largest[:3]])
    assert influence["days"][0]["day"] == returns.index[largest[0]].date().isoformat()
    without = influence["information_ratio_without"]
    expected = stats.sharpe(np.delete(excess, largest[:3])) * math.sqrt(252)
    assert set(without) == {"1", "3"} and without["3"] == pytest.approx(expected)
    for s in result["strategies"].values():
        assert s["p_sharpe_difference_holm"] >= s["p_sharpe_difference"]
        assert s["excess"]["p_mean_holm"] >= s["excess"]["p_mean"]

    assert set(result["search"]) == {"all", "logreg", "gboost"}
    assert result["search"]["all"]["models"] == 16
    assert result["search"]["gboost"]["best"].startswith("gboost[")
    assert result["bootstrap"]["block_length"] >= 1
    assert set(result["sensitivity"]) <= {
        str(max(1, round(result["bootstrap"]["block_length"] * f))) for f in (0.5, 2)
    }
    json.dumps(result, allow_nan=False)


def test_a_trial_that_never_traded_counts_but_adds_no_bet(tmp_path):
    _, report, returns = _report(tmp_path)
    full = stats.evaluate(report, returns, reps=50, seed=1)
    returns["logreg[3]"] = 0.0
    idle = stats.evaluate(report, returns, reps=50, seed=1)
    family = idle["strategies"]["logreg"]["deflated"]["family"]
    assert family["trials"] == 6 and family["dsr"] is not None
    assert (
        family["effective_trials"]
        < full["strategies"]["logreg"]["deflated"]["family"]["effective_trials"]
    )


def test_evaluate_refuses_incomplete_returns(tmp_path):
    _, report, returns = _report(tmp_path)
    with pytest.raises(stats.StatsError, match="without columns"):
        stats.evaluate(report, returns.drop(columns=["gboost[3]"]), reps=10)
    broken = returns.copy()
    broken.iloc[5, 2] = np.nan
    with pytest.raises(stats.StatsError, match="missing values"):
        stats.evaluate(report, broken, reps=10)


def test_cli_writes_the_results_once_and_checks_the_returns_file(tmp_path, capsys):
    report_path, report, returns = _report(tmp_path)
    args = ["--report", str(report_path), "--reps", "200", "--block", "4"]
    assert stats.main(args) == 0
    out = tmp_path / "tuning.stats.json"
    result = json.loads(out.read_text())
    assert result["source"]["returns_sha256"].startswith(report["returns_file"]["sha256"])
    assert result["bootstrap"]["block_length"] == 4
    assert "gboost" in capsys.readouterr().out

    with pytest.raises(SystemExit, match="never overwritten"):
        stats.main(args)
    returns.iloc[:5].to_parquet(tmp_path / "returns.parquet")
    with pytest.raises(SystemExit, match="not the returns file"):
        stats.main([*args, "--out", str(tmp_path / "other.json")])
