"""Frozen strategies: the exact models of the forward test, each saved with a manifest.

``freeze`` fits a strategy on all bars up to the freeze date (a rule has nothing to fit)
and writes a directory with

* the fitted model: ``model.joblib`` (scikit-learn) or one ``seed<k>.keras`` per seed
  (CNN-LSTM, whose scaler is stored in the manifest); a rule has no files,
* ``manifest.json``: what the strategy is (factory and parameters), what it was trained
  on (cutoff, rows, a fingerprint of every instrument's bars), the feature definitions,
  a digest of the code that turns bars into signals, the library versions, the
  validation result that selected it and the SHA-256 of every model file.

``load`` rebuilds the strategy and refuses it when a file does not match its hash, when
the feature definitions are not the frozen ones or - unless explicitly allowed - when
the signal code or a library version differs: a frozen model must produce the frozen
signals. ``freeze_selection`` freezes the rules and the selected trial of every family
of a tuning report and writes ``registry.json`` with the hashes of all manifests;
committing it timestamps the freeze before the forward period starts.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import platform
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import models, neural, tuning
from .data import frame_fingerprint
from .features import DEFINITIONS_VERSION, HISTORY_BARS, WARMUP_BARS, feature_set_fingerprint

FORMAT = 1
MANIFEST = "manifest.json"
REGISTRY = "registry.json"
# The modules that turn bars into signals: their digest must match when a model loads.
SIGNAL_CODE = ("features.py", "labels.py", "models.py", "neural.py")
# Libraries whose version can change what a strategy computes, by kind of strategy.
_BASE_LIBRARIES = ("numpy", "pandas")
_CLASSIFIER_LIBRARIES = ("scikit-learn", "joblib")
_NETWORK_LIBRARIES = ("tensorflow", "tensorflow-cpu", "keras")


class RegistryError(Exception):
    """A frozen strategy cannot be used as it is."""


@dataclass
class Frozen:
    """A loaded frozen strategy with its manifest."""

    name: str
    strategy: models.Strategy
    manifest: dict[str, Any]
    directory: Path


def signal_code_fingerprint(root: Path | None = None) -> str:
    """Digest of the modules that compute signals (``SIGNAL_CODE``)."""
    root = root or Path(__file__).parent
    digest = hashlib.sha256()
    for name in SIGNAL_CODE:
        digest.update(name.encode())
        digest.update((root / name).read_bytes())
    return digest.hexdigest()[:16]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _version(library: str) -> str | None:
    try:
        return metadata.version(library)
    except metadata.PackageNotFoundError:
        return None


def _requirements(strategy: models.Strategy) -> dict[str, str | None]:
    libraries = list(_BASE_LIBRARIES)
    if isinstance(strategy, models.ClassifierStrategy):
        libraries += _CLASSIFIER_LIBRARIES
    if isinstance(strategy, neural.CnnLstmStrategy):
        libraries += _NETWORK_LIBRARIES
    return {library: _version(library) for library in libraries}


def build(spec: Mapping[str, Any]) -> models.Strategy:
    """An unfitted strategy from ``{"factory": ..., "params": {...}}``.

    The factory is a tuned family (``lab.tuning.FACTORIES``) or a rule class
    (``lab.models.RULES``).
    """
    factory, params = spec["factory"], dict(spec["params"])
    if factory in tuning.FACTORIES:
        return tuning.FACTORIES[factory](**params)
    if factory in models.RULES:
        return models.RULES[factory](**params)
    raise RegistryError(f"unknown factory {factory!r}")


def rule_spec(rule: models.Strategy) -> dict[str, Any]:
    """The spec of a rule: its class and constructor parameters (its description)."""
    params = {k: v for k, v in rule.describe().items() if k not in ("name", "type")}
    return {"factory": type(rule).__name__, "params": params}


def _state(strategy: models.Strategy) -> dict[str, Any]:
    """The fitted state that is not in model files."""
    if not isinstance(strategy, models.ProbabilityStrategy):
        return {}
    trained = strategy.trained_until_
    state: dict[str, Any] = {
        "trained_until": None if trained is None else str(trained),
        "training_rows": strategy.training_rows_,
    }
    if isinstance(strategy, neural.CnnLstmStrategy):
        state |= {
            "mean": [float(v) for v in strategy.mean_],
            "scale": [float(v) for v in strategy.scale_],
            "stopping_rows": strategy.stopping_rows_,
            "history": strategy.history_,
        }
    return state


def _save_model(strategy: models.Strategy, directory: Path) -> list[str]:
    if isinstance(strategy, neural.CnnLstmStrategy):
        names = []
        for seed, model in zip(strategy.network["seeds"], strategy.models_, strict=True):
            names.append(f"seed{seed}.keras")
            model.save(directory / names[-1])
        return names
    if isinstance(strategy, models.ClassifierStrategy):
        import joblib

        joblib.dump(strategy.model_, directory / "model.joblib")
        return ["model.joblib"]
    return []


def _restore(strategy: models.Strategy, directory: Path, state: Mapping[str, Any]) -> None:
    if not isinstance(strategy, models.ProbabilityStrategy):
        return
    trained = state["trained_until"]
    strategy.trained_until_ = None if trained is None else pd.Timestamp(trained)
    strategy.training_rows_ = state["training_rows"]
    if isinstance(strategy, neural.CnnLstmStrategy):
        keras = neural._keras()
        strategy.models_ = [
            keras.saving.load_model(directory / f"seed{seed}.keras", compile=False)
            for seed in strategy.network["seeds"]
        ]
        strategy.mean_ = np.asarray(state["mean"], dtype=float)
        strategy.scale_ = np.asarray(state["scale"], dtype=float)
        strategy.stopping_rows_ = state["stopping_rows"]
        strategy.history_ = state["history"]
    elif isinstance(strategy, models.ClassifierStrategy):
        import joblib

        strategy.model_ = joblib.load(directory / "model.joblib")


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _finite(value: Any) -> Any:
    """Strict JSON: NaN and infinities (e.g. an undefined ratio) become null."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: _finite(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_finite(v) for v in value]
    return value


def _write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(_finite(value), indent=2, allow_nan=False))


def freeze(
    name: str,
    spec: Mapping[str, Any],
    bars_by_symbol: Mapping[str, pd.DataFrame],
    end: pd.Timestamp | str,
    directory: Path | str,
    selected_by: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Fit the strategy on the bars up to ``end`` and write it to ``directory``."""
    end = tuning.end_of_day(end)
    bars_by_symbol = {s: b.loc[b.index <= end] for s, b in sorted(bars_by_symbol.items())}
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)  # a freeze is never overwritten
    strategy = build(spec)
    strategy.fit(bars_by_symbol, end=end)
    files = _save_model(strategy, directory)
    manifest: dict[str, Any] = {
        "format": FORMAT,
        "name": name,
        "spec": {"factory": spec["factory"], "params": dict(spec["params"])},
        "description": strategy.describe(),
        "trained_until": str(end),
        "state": _state(strategy),
        "data": {
            symbol: {
                "rows": len(b),
                "first": str(b.index[0]),
                "last": str(b.index[-1]),
                "fingerprint": frame_fingerprint(b),
            }
            for symbol, b in bars_by_symbol.items()
            if len(b)
        },
        "signal_code": signal_code_fingerprint(),
        "requires": _requirements(strategy),
        "python": platform.python_version(),
        "selected_by": dict(selected_by) if selected_by else None,
        "files": {f: sha256_file(directory / f) for f in files},
        "created_at": _now(),
    }
    if isinstance(strategy, models.ProbabilityStrategy):
        manifest["features"] = {
            "names": list(strategy.features),
            "set": feature_set_fingerprint(strategy.features),
            "definitions_version": DEFINITIONS_VERSION,
            "warmup_bars": WARMUP_BARS,
            "history_bars": HISTORY_BARS,
        }
        manifest["fit"] = strategy.fit_info()
    _write_json(directory / MANIFEST, manifest)
    return json.loads((directory / MANIFEST).read_text())


def load(
    directory: Path | str, allow_code_change: bool = False, allow_version_change: bool = False
) -> Frozen:
    """Rebuild a frozen strategy; refuse it when it would not compute the frozen signals."""
    directory = Path(directory)
    manifest = json.loads((directory / MANIFEST).read_text())
    if manifest.get("format") != FORMAT:
        raise RegistryError(f"{directory}: unknown manifest format {manifest.get('format')!r}")
    for file, digest in manifest["files"].items():
        if sha256_file(directory / file) != digest:
            raise RegistryError(f"{directory / file} does not match its hash in the manifest")
    strategy = build(manifest["spec"])
    if isinstance(strategy, models.ProbabilityStrategy):
        frozen = manifest["features"]["set"]
        if feature_set_fingerprint(strategy.features) != frozen:
            raise RegistryError(
                f"{manifest['name']}: the feature definitions differ from the frozen ones "
                f"(frozen with version {manifest['features']['definitions_version']})"
            )
    if manifest["signal_code"] != signal_code_fingerprint() and not allow_code_change:
        raise RegistryError(f"{manifest['name']}: the signal code differs from the frozen one")
    current = {library: _version(library) for library in manifest["requires"]}
    if current != manifest["requires"] and not allow_version_change:
        raise RegistryError(
            f"{manifest['name']}: library versions differ: frozen {manifest['requires']}, "
            f"installed {current}"
        )
    _restore(strategy, directory, manifest["state"])
    return Frozen(manifest["name"], strategy, manifest, directory)


def freeze_selection(
    report: Mapping[str, Any],
    bars_by_symbol: Mapping[str, pd.DataFrame],
    end: pd.Timestamp | str,
    root: Path | str,
    report_name: str,
    report_sha256: str,
    progress: Callable[[str], None] = lambda message: None,
) -> dict[str, Any]:
    """Freeze the rules and the selected trial of every family; write ``registry.json``."""
    root = Path(root)
    if root.exists():
        raise RegistryError(f"{root} exists: a freeze is never overwritten")
    source = {"report": report_name, "sha256": report_sha256}
    references = {r["name"]: r for r in report["references"]}
    trials = {t["label"]: t for t in report["trials"]}
    plan: list[tuple[str, dict[str, Any], dict[str, Any]]] = []
    for rule in models.rules():
        validation = references.get(rule.name, {}).get("portfolio")
        plan.append(
            (rule.name, rule_spec(rule), {**source, "label": rule.name, "validation": validation})
        )
    for family, label in report["selected"].items():
        trial = trials[label]
        params = {
            **trial["params"],
            "horizon": trial["horizon"],
            "entry": trial["entry"],
            "allow_short": trial["allow_short"],
        }
        selected = {**source, "label": label, "validation": trial["portfolio"]}
        plan.append((family, {"factory": family, "params": params}, selected))

    entries = {}
    for name, spec, selected in plan:
        manifest = freeze(name, spec, bars_by_symbol, end, root / name, selected)
        entries[name] = {
            "manifest_sha256": sha256_file(root / name / MANIFEST),
            "files": manifest["files"],
        }
        progress(f"frozen {name}: {selected['label']}")
    registry = {
        "format": FORMAT,
        "frozen_until": str(tuning.end_of_day(end)),
        "created_at": _now(),
        "selected_by": source,
        "universe": sorted(bars_by_symbol),
        "signal_code": signal_code_fingerprint(),
        "strategies": entries,
    }
    _write_json(root / REGISTRY, registry)
    return registry


def load_registry(
    root: Path | str, allow_code_change: bool = False, allow_version_change: bool = False
) -> dict[str, Frozen]:
    """Load every strategy of a registry after checking its manifest against the registry."""
    root = Path(root)
    registry = json.loads((root / REGISTRY).read_text())
    loaded = {}
    for name, entry in registry["strategies"].items():
        if sha256_file(root / name / MANIFEST) != entry["manifest_sha256"]:
            raise RegistryError(f"{root / name / MANIFEST} does not match the registry")
        loaded[name] = load(root / name, allow_code_change, allow_version_change)
    return loaded


__all__ = [
    "FORMAT",
    "Frozen",
    "RegistryError",
    "SIGNAL_CODE",
    "build",
    "freeze",
    "freeze_selection",
    "load",
    "load_registry",
    "rule_spec",
    "sha256_file",
    "signal_code_fingerprint",
]
