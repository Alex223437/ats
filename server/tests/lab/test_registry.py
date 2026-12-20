"""Frozen strategies (lab.registry, python -m lab.freeze): a frozen strategy gives the
signals of the fitted one, and a strategy that would not is refused.

The CNN-LSTM round trip needs TensorFlow (CI job "pinned"); without it it is skipped.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path

import pandas as pd
import pytest

from lab import features, freeze, models, registry, tune, tuning
from lab.data import BarRequest

HAVE_TF = importlib.util.find_spec("tensorflow") is not None
needs_tf = pytest.mark.skipif(not HAVE_TF, reason="TensorFlow is not installed")

END = "2021-12-31"  # the synthetic market runs from 2016-01-04 to 2022-11, a bar every day
SMALL_GRID = {"logreg": {"C": (0.1,)}, "gboost": {"max_depth": (2,), "max_iter": (50,)}}
SPECS = [
    *[registry.rule_spec(rule) for rule in models.rules()],
    {"factory": "logreg", "params": {"C": 0.1, "horizon": 5, "entry": 0.52, "allow_short": True}},
    {
        "factory": "gboost",
        "params": {
            "max_depth": 2,
            "max_iter": 50,
            "horizon": 1,
            "entry": 0.5,
            "allow_short": False,
        },
    },
]


@pytest.fixture(scope="module")
def market(momentum_market):
    return {f"S{i}": momentum_market(2_500, seed=i) for i in range(3)}


@pytest.fixture(scope="module")
def probe(momentum_market):
    return momentum_market(800, seed=42)


@pytest.fixture
def frozen_logreg(market, tmp_path):
    registry.freeze("logreg", SPECS[4], market, END, tmp_path / "logreg")
    return tmp_path / "logreg"


@pytest.mark.parametrize("spec", SPECS, ids=lambda spec: spec["factory"])
def test_a_frozen_strategy_gives_the_signals_of_the_fitted_one(market, probe, tmp_path, spec):
    fitted = registry.build(spec).fit(market, end=tuning.end_of_day(END))
    manifest = registry.freeze("x", spec, market, END, tmp_path / "x")
    frozen = registry.load(tmp_path / "x").strategy
    pd.testing.assert_series_equal(frozen.signal(probe), fitted.signal(probe))
    if isinstance(fitted, models.ProbabilityStrategy):
        pd.testing.assert_series_equal(frozen.probability_up(probe), fitted.probability_up(probe))
        assert frozen.training_rows_ == fitted.training_rows_ > 0
        assert manifest["features"]["set"] == features.feature_set_fingerprint()
    # Trained on the bars up to the freeze date, every file in the manifest.
    assert manifest["trained_until"].startswith(END)
    assert all(
        pd.Timestamp(d["last"]).date() == pd.Timestamp(END).date()
        for d in manifest["data"].values()
    )
    on_disk = {p.name for p in (tmp_path / "x").iterdir()} - {registry.MANIFEST}
    assert set(manifest["files"]) == on_disk


@needs_tf
def test_a_frozen_network_gives_the_probabilities_of_the_fitted_one(market, probe, tmp_path):
    params = {
        "window": 10,
        "filters": 16,
        "units": 16,
        "batch_size": 64,
        "max_epochs": 40,
        "patience": 5,
        "seeds": (0, 1),
        "horizon": 1,
        "entry": 0.5,
        "allow_short": False,
    }
    spec = {"factory": "cnn_lstm", "params": params}
    fitted = registry.build(spec).fit(market, end=tuning.end_of_day(END))
    manifest = registry.freeze("cnn_lstm", spec, market, END, tmp_path / "cnn")
    frozen = registry.load(tmp_path / "cnn").strategy
    pd.testing.assert_series_equal(frozen.probability_up(probe), fitted.probability_up(probe))
    assert set(manifest["files"]) == {"seed0.keras", "seed1.keras"}
    assert len(manifest["state"]["mean"]) == len(features.DEFAULT_FEATURES)
    assert [h["seed"] for h in frozen.history_] == [0, 1]
    assert manifest["requires"]["keras"] is not None


def test_a_changed_model_file_is_refused(frozen_logreg):
    path = frozen_logreg / "model.joblib"
    path.write_bytes(path.read_bytes() + b"\0")
    with pytest.raises(registry.RegistryError, match="hash"):
        registry.load(frozen_logreg)


def test_changed_feature_definitions_are_refused(frozen_logreg, monkeypatch):
    monkeypatch.setattr(features, "DEFINITIONS_VERSION", "2")
    with pytest.raises(registry.RegistryError, match="feature definitions"):
        registry.load(frozen_logreg)


def test_changed_signal_code_or_libraries_are_refused_unless_allowed(frozen_logreg, monkeypatch):
    real_version = registry._version
    monkeypatch.setattr(registry, "signal_code_fingerprint", lambda root=None: "0" * 16)
    with pytest.raises(registry.RegistryError, match="signal code"):
        registry.load(frozen_logreg)
    registry.load(frozen_logreg, allow_code_change=True)

    monkeypatch.setattr(registry, "_version", lambda library: "0.0" + str(real_version(library)))
    with pytest.raises(registry.RegistryError, match="library versions"):
        registry.load(frozen_logreg, allow_code_change=True)
    registry.load(frozen_logreg, allow_code_change=True, allow_version_change=True)


def test_a_freeze_is_never_overwritten(market, frozen_logreg):
    with pytest.raises(FileExistsError):
        registry.freeze("logreg", SPECS[4], market, END, frozen_logreg)


def test_signal_code_fingerprint_covers_only_the_signal_modules(tmp_path):
    source = Path(registry.__file__).parent
    for name in (*registry.SIGNAL_CODE, "tuning.py"):
        shutil.copy(source / name, tmp_path / name)
    first = registry.signal_code_fingerprint(tmp_path)
    assert first == registry.signal_code_fingerprint()
    (tmp_path / "tuning.py").write_text("# another module\n")
    assert registry.signal_code_fingerprint(tmp_path) == first
    (tmp_path / "models.py").write_text((tmp_path / "models.py").read_text() + "\n# changed\n")
    assert registry.signal_code_fingerprint(tmp_path) != first


@pytest.fixture(scope="module")
def report(market):
    report = tuning.run_tuning(
        market, "2019-12-31", "2021-06-30", grid=SMALL_GRID, horizons=(1,), entries=(0.5, 0.55)
    )
    report.pop("returns")
    return tune._clean({**report, "start": "2016-01-04", "universe": sorted(market)})


def test_freeze_selection_freezes_the_rules_and_every_selected_trial(market, report, tmp_path):
    root = tmp_path / "registry"
    index = registry.freeze_selection(report, market, END, root, "report.json", "abc")
    rules = [rule.name for rule in models.rules()]
    assert list(index["strategies"]) == [*rules, "logreg", "gboost"]
    loaded = registry.load_registry(root)
    for family, label in report["selected"].items():
        manifest = loaded[family].manifest
        assert manifest["selected_by"]["label"] == label
        trial = next(t for t in report["trials"] if t["label"] == label)
        assert manifest["selected_by"]["validation"] == trial["portfolio"]
        assert manifest["spec"]["params"]["entry"] == trial["entry"]
    assert loaded["buy_and_hold"].manifest["selected_by"]["validation"] is not None

    manifest = root / "gboost" / registry.MANIFEST
    manifest.write_text(manifest.read_text().replace('"gboost"', '"gboost" ', 1))
    with pytest.raises(registry.RegistryError, match="registry"):
        registry.load_registry(root)
    with pytest.raises(registry.RegistryError, match="never overwritten"):
        registry.freeze_selection(report, market, END, root, "report.json", "abc")


def test_cli_freezes_a_report_and_verifies_the_freeze(
    market, report, tmp_path, monkeypatch, capsys
):
    class FakeSource:
        def __init__(self, *args, **kwargs):
            pass

        def get_bars(self, request: BarRequest):
            bars = market[request.symbol]
            return bars.loc[bars.index <= request.end]

    monkeypatch.setattr(freeze, "AlpacaBarSource", lambda: None)
    monkeypatch.setattr(freeze, "CachedBarSource", FakeSource)
    path = tmp_path / "report.json"
    path.write_text(json.dumps(report))
    out = tmp_path / "frozen"
    assert freeze.main(["--report", str(path), "--end", END, "--out", str(out)]) == 0
    index = json.loads((out / registry.REGISTRY).read_text())
    assert index["selected_by"] == {"report": "report.json", "sha256": registry.sha256_file(path)}
    assert freeze.main(["--verify", str(out)]) == 0
    printed = capsys.readouterr().out
    assert printed.count(" ok ") == len(index["strategies"]) == 6

    with pytest.raises(SystemExit):  # the freeze must follow the validation period
        freeze.main(["--report", str(path), "--end", "2021-01-04", "--out", str(tmp_path / "a")])
