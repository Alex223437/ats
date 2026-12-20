"""Differential test: lab.stats against arch (K. Sheppard).

The variance of the mean implied by the stationary bootstrap, the Politis & White
block length, and the Reality Check and SPA p-values on the very bootstrap samples
arch draws. Runs only where arch is installed (CI job "reference",
requirements-reference.txt). Setting REQUIRE_REFERENCE=1 turns a missing arch into a
failure instead of a skip.
"""

from __future__ import annotations

import os

import numpy as np
import pytest

from lab import stats

if os.getenv("REQUIRE_REFERENCE") == "1":
    import arch.bootstrap as ab
    from arch.bootstrap import multiple_comparison as mc
else:
    ab = pytest.importorskip("arch.bootstrap")
    mc = pytest.importorskip("arch.bootstrap.multiple_comparison")

RTOL = 1e-10


def _data(seed, t=500, k=12):
    """A benchmark and k alternatives with a common factor, persistence and spread means."""
    rng = np.random.default_rng(seed)
    common = rng.standard_normal((t, 1)) * 0.01
    noise = rng.standard_normal((t, k)) * 0.004
    for i in range(1, t):
        noise[i] += 0.3 * noise[i - 1]
    bench = common[:, 0] + 0.0003
    models = common + noise + np.linspace(-0.0004, 0.0006, k) + 0.0003
    return bench, models


@pytest.mark.parametrize("block", [1, 4, 13])
def test_bootstrap_variance_equals_arch_kernel(block):
    bench, models = _data(1)
    excess = models - bench[:, None]
    kernel = mc._KernelVariance(ab.StationaryBootstrap(block, excess), len(excess))
    assert stats.BootstrapVariance(len(excess), block)(excess) == pytest.approx(
        kernel(excess), rel=RTOL
    )


def test_optimal_block_length_equals_arch():
    bench, models = _data(2)
    excess = models - bench[:, None]
    expected = ab.optimal_block_length(excess)["stationary"].to_numpy()
    ours = [stats.optimal_block_length(excess[:, i]) for i in range(excess.shape[1])]
    assert ours == pytest.approx(expected, rel=RTOL)


@pytest.mark.parametrize("seed", [3, 4])
def test_spa_and_reality_check_equal_arch_on_the_same_bootstrap_samples(seed):
    bench, models = _data(seed)
    excess = models - bench[:, None]
    block, reps = 6, 500
    # The samples arch's SPA draws: its stationary bootstrap with the same seed.
    sampler = ab.StationaryBootstrap(block, excess, seed=seed)
    indices = []
    for _ in sampler.bootstrap(reps):
        indices.append(np.asarray(sampler.index).copy())
    ours = stats.spa(excess, np.asarray(indices), block)

    # arch compares losses: the negative returns.
    options = {"block_size": block, "reps": reps, "bootstrap": "stationary", "seed": seed}
    studentized = ab.SPA(-bench, -models, studentize=True, **options)
    studentized.compute()
    plain = ab.SPA(-bench, -models, studentize=False, **options)
    plain.compute()
    assert ours["spa_lower"] == studentized.pvalues["lower"]
    assert ours["spa_consistent"] == studentized.pvalues["consistent"]
    assert ours["spa_upper"] == studentized.pvalues["upper"]
    assert ours["reality_check"] == plain.pvalues["upper"]
