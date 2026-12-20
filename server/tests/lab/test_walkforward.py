"""lab.walkforward: yearly refits, out-of-sample signals only, the selection sees only the
past, the report feeds lab.stats, the fit cache, and the command line."""

from __future__ import annotations

import hashlib
import json
import math

import numpy as np
import pandas as pd
import pytest

from lab import metrics, stats, tuning, walkforward
from lab.data import BarRequest

SMALL_GRID = {"logreg": {"C": (0.1, 1.0)}, "gboost": {"max_depth": (2,), "max_iter": (50,)}}
END = "2022-06-30"
OPTIONS = {"grid": SMALL_GRID, "horizons": (1,), "entries": (0.5, 0.55)}


@pytest.fixture(scope="module")
def market(momentum_market):
    return {f"S{i}": momentum_market(2_500, seed=i) for i in range(3)}


@pytest.fixture(scope="module")
def report(market):
    return walkforward.run_walk_forward(market, END, first_year=2018, min_history=2, **OPTIONS)


def _ts(text):
    return tuning.end_of_day(text)


def test_folds_are_calendar_years_up_to_the_end():
    folds = walkforward.yearly_folds(2018, END)
    assert [f.year for f in folds] == [2018, 2019, 2020, 2021, 2022]
    assert folds[0].train_end == _ts("2017-12-31") and folds[0].test_end == _ts("2018-12-31")
    assert folds[-1].test_end == _ts(END)
    with pytest.raises(ValueError, match="after end"):
        walkforward.yearly_folds(2023, END)


def test_every_candidate_is_refitted_every_year(report):
    fits = report["fits"]
    assert len(fits) == 5 * 3
    for fit in fits:
        assert fit["model"]["trained_until"].startswith(f"{fit['year'] - 1}-12-31")
    rows = {}
    for fit in fits:
        rows.setdefault(fit["label"], []).append(fit["training_rows"])
    # An expanding window: every year trains on more rows than the one before.
    assert all(np.all(np.diff(r) > 0) for r in rows.values())
    assert [f["year"] for f in report["folds"]] == [2018, 2019, 2020, 2021, 2022]


def test_out_of_sample_probabilities_are_those_of_the_fit_before_the_year(market):
    folds = walkforward.yearly_folds(2018, END)
    _, _, stitched = walkforward.out_of_sample_probabilities(
        market, folds, {"logreg": {"C": (0.1,)}}, (1,)
    )
    p = stitched["logreg[C=0.1] h=1"]["S1"]
    fold = folds[2]  # 2020
    visible = {s: b.loc[b.index <= fold.test_end] for s, b in market.items()}
    _, direct = tuning.fit_candidate("logreg", {"C": 0.1}, 1, visible, fold.train_end)
    year = fold.decisions(p.index)
    expected = direct["S1"][fold.decisions(direct["S1"].index)]
    pd.testing.assert_series_equal(p[year], expected, check_names=False)
    # The stitched probabilities cover exactly the out-of-sample decision bars.
    bars = market["S1"]
    oos = (bars.index > folds[0].train_end) & (bars.index <= folds[-1].test_end)
    assert p.index.equals(bars.index[oos])


def test_fits_in_a_fresh_process_give_the_same_probabilities(market):
    # The network family is fitted in a spawned process; here logistic regression is.
    folds = walkforward.yearly_folds(2020, END)
    grid = {"logreg": {"C": (0.1,)}}
    _, _, here = walkforward.out_of_sample_probabilities(market, folds, grid, (1,), isolated=())
    _, _, spawned = walkforward.out_of_sample_probabilities(
        market, folds, grid, (1,), isolated={"logreg"}
    )
    for symbol, p in here["logreg[C=0.1] h=1"].items():
        pd.testing.assert_series_equal(p, spawned["logreg[C=0.1] h=1"][symbol])


def test_nothing_after_a_day_changes_anything_before_it(market, report):
    # Prices from March 2021 on are rewritten: the folds 2018-2021 were fitted before
    # that, so all returns before it and the choices for 2020 and 2021 stay the same.
    cut = pd.Timestamp("2021-03-01", tz="UTC")
    rewritten = {}
    for symbol, bars in market.items():
        bars = bars.copy()
        bars.loc[bars.index >= cut, ["open", "high", "low", "close"]] *= 3.0
        rewritten[symbol] = bars
    other = walkforward.run_walk_forward(rewritten, END, first_year=2018, min_history=2, **OPTIONS)
    before = report["returns"].index < cut
    pd.testing.assert_frame_equal(report["returns"][before], other["returns"][before])
    for family, rows in report["choices"].items():
        assert rows[:2] == other["choices"][family][:2]
    assert not report["returns"].equals(other["returns"])


def test_the_choice_is_the_best_sharpe_ratio_of_all_earlier_years(report):
    returns = report["returns"]
    for family, rows in report["choices"].items():
        labels = [t["label"] for t in report["trials"] if t["family"] == family]
        assert [r["year"] for r in rows] == [2020, 2021, 2022]
        for row in rows:
            past = returns.loc[returns.index <= _ts(f"{row['year'] - 1}-12-31"), labels]
            ratios = {label: metrics.sharpe_ratio(past[label]) for label in labels}
            assert row["label"] == max(ratios, key=ratios.get)
            assert row["history_sharpe"] == pytest.approx(ratios[row["label"]])


def test_choose_skips_trials_that_never_traded_and_breaks_ties_by_order():
    index = pd.date_range("2018-01-02", periods=900, freq="D", tz="UTC")
    rng = np.random.default_rng(0)
    good = rng.normal(0.001, 0.01, len(index))
    returns = pd.DataFrame({"idle": 0.0, "a": good, "b": good}, index=index)
    folds = walkforward.yearly_folds(2018, "2020-06-30")
    choices = walkforward.choose(returns, {"x": ["idle", "a", "b"]}, folds, 1, 252)
    assert [(c["year"], c["label"]) for c in choices["x"]] == [(2019, "a"), (2020, "a")]
    with pytest.raises(ValueError, match="no trial"):
        walkforward.choose(returns, {"x": ["idle"]}, folds, 1, 252)


def test_stitch_trades_the_chosen_trial_in_its_year_only(market):
    folds = walkforward.yearly_folds(2018, END)
    bars = {"S0": market["S0"]}
    index = bars["S0"].index
    signals = {
        "up": {"S0": pd.Series(1.0, index=index)},
        "down": {"S0": pd.Series(-1.0, index=index)},
    }
    choices = [{"year": 2020, "label": "up"}, {"year": 2021, "label": "down"}]
    s = walkforward.stitch(signals, choices, folds, bars)["S0"]
    year = s.index.year
    assert (s[year == 2020] == 1).all() and (s[year == 2021] == -1).all()
    assert (s[(year < 2020) | (year > 2021)] == 0).all()


def test_selections_start_after_the_history_and_define_the_evaluation_span(report):
    returns = report["returns"]
    assert report["selected"] == {"logreg": "logreg walk-forward", "gboost": "gboost walk-forward"}
    first = pd.Timestamp(report["evaluation"]["first"])
    assert first.year == 2020 and first == returns.index[returns.index.year == 2020][0]
    for name in report["selected"].values():
        assert returns.loc[returns.index < first, name].isna().all()
        assert returns.loc[returns.index >= first, name].notna().all()
    assert report["evaluation"]["days"] == (returns.index >= first).sum()
    assert report["selection"] == {
        "kind": "walk-forward",
        "rule": walkforward.SELECTION_RULE,
        "min_history_years": 2,
        "first_year": 2020,
    }
    # Metrics in the report are those of the evaluation span.
    bh = next(r for r in report["references"] if r["name"] == "buy_and_hold")
    span = returns.loc[returns.index >= first, "buy_and_hold"]
    assert bh["portfolio"] == pytest.approx(metrics.summarize_returns(span), nan_ok=True)
    assert set(bh["per_year"]) == {"2018", "2019", "2020", "2021", "2022"}


def test_planted_momentum_is_found_out_of_sample(report):
    reference = {r["name"]: r["portfolio"]["sharpe"] for r in report["references"]}
    selections = {s["name"]: s["portfolio"]["sharpe"] for s in report["selections"]}
    assert min(selections.values()) > reference["buy_and_hold"]


def test_the_report_feeds_lab_stats(report):
    result = stats.evaluate(report, report["returns"], reps=200, seed=1)
    assert result["selection"] == "walk-forward"
    assert result["observations"] == report["evaluation"]["days"]
    assert result["first_day"] == report["evaluation"]["first"]
    assert result["strategies"]["gboost"]["label"] == "gboost walk-forward"
    assert set(result["search"]) == {"all", "logreg", "gboost"}
    assert "conservative bound" in stats.summary(result)
    with pytest.raises(stats.StatsError, match="evaluation span"):
        stats.evaluate(report, report["returns"].iloc[:-5], reps=10)


def test_cached_fits_give_the_same_report(market, report, tmp_path, monkeypatch):
    options = {"first_year": 2018, "min_history": 2, **OPTIONS, "cache": tmp_path / "fits"}
    first = walkforward.run_walk_forward(market, END, **options)
    assert len(list((tmp_path / "fits").glob("*.json"))) == 15
    pd.testing.assert_frame_equal(first["returns"], report["returns"])

    def no_fit(*args, **kwargs):
        raise AssertionError("fitted although cached")

    monkeypatch.setattr(walkforward, "fit_candidate", no_fit)
    again = walkforward.run_walk_forward(market, END, **options)
    pd.testing.assert_frame_equal(again["returns"], report["returns"])
    assert again["fits"] == first["fits"] and again["choices"] == first["choices"]


def test_errors_name_the_fold_and_the_history(market):
    with pytest.raises(ValueError, match="fold 2016"):
        walkforward.run_walk_forward(market, END, first_year=2016, min_history=2, **OPTIONS)
    with pytest.raises(ValueError, match="no year is left"):
        walkforward.run_walk_forward(market, END, first_year=2021, min_history=2, **OPTIONS)


def test_report_is_strict_json(report):
    body = {k: v for k, v in report.items() if k != "returns"}
    text = json.dumps(walkforward._clean(body), allow_nan=False)
    assert math.isfinite(len(text)) and "NaN" not in text


def test_cli_writes_the_report_once(market, tmp_path, monkeypatch, capsys):
    cli = walkforward
    original = walkforward.run_walk_forward

    class FakeSource:
        def __init__(self, *args, **kwargs):
            pass

        def get_bars(self, request: BarRequest):
            bars = market[request.symbol]
            return bars.loc[bars.index <= request.end]

    monkeypatch.setattr(cli, "AlpacaBarSource", lambda: None)
    monkeypatch.setattr(cli, "CachedBarSource", FakeSource)
    monkeypatch.setattr(
        cli,
        "run_walk_forward",
        lambda *a, **k: original(
            *a, **{**k, "grid": SMALL_GRID, "horizons": (1,), "entries": (0.55,)}
        ),
    )
    out = tmp_path / "wf.json"
    args = ["--end", END, "--first-year", "2018", "--symbols", "S0", "S1", "--out", str(out)]
    args += ["--fit-cache", str(tmp_path / "fits")]
    assert cli.main(args) == 0
    written = json.loads(out.read_text())
    parquet = tmp_path / "wf.returns.parquet"
    assert written["returns_file"]["name"] == parquet.name
    assert (
        written["returns_file"]["sha256"] == hashlib.sha256(parquet.read_bytes()).hexdigest()[:16]
    )
    assert written["universe"] == ["S0", "S1"] and len(written["code"]) == 16
    returns = pd.read_parquet(parquet)
    assert returns.shape == (written["returns_file"]["rows"], written["returns_file"]["columns"])
    assert "gboost walk-forward" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="never overwritten"):
        cli.main(args)
