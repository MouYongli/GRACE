"""The mixed-model test of the preregistration protocol (section 7, "The mixed-model test").

Model: d_ij = mu + u_i + e_ij for row j of cluster i, u_i ~ N(0, tau2), e_ij ~ N(0, sigma2).
The restricted likelihood is profiled over mu and sigma2 and is a function of the single number
lam = tau2 / sigma2 >= 0. With K clusters, n_i rows and mean m_i per cluster, N = sum n_i and
SSW = sum_i sum_j (d_ij - m_i)^2:

    w_i(lam)    = n_i / (1 + n_i lam)
    mu(lam)     = sum w_i m_i / sum w_i
    Q(lam)      = SSW + sum w_i (m_i - mu(lam))^2
    sigma2(lam) = Q(lam) / (N - 1)
    l(lam)      = -1/2 [ (N - 1) (ln 2 pi + ln sigma2(lam) + 1) + sum ln(1 + n_i lam)
                         + ln sum w_i(lam) ]

Maximisation, as registered: (1) l(0); (2) l on the 121 grid points lam = 10^x,
x = -10.0, -9.9, ..., 2.0, the grid point with the largest value (the smallest x on a tie);
(3) bounded scalar minimisation of -l(10^x) over [x* - 0.1, x* + 0.1] cut to [-10, 2]
(`scipy.optimize.minimize_scalar`, method `bounded`, `xatol` 1e-10, at most 500 iterations), the
grid point kept if its value is larger; (4) lam = 0 unless the value found exceeds l(0) by more
than 1e-8 * max(1, |l(0)|). Estimate mu(lam), standard error sqrt(sigma2(lam) / sum w_i(lam)),
z their ratio, p two-sided from the standard normal distribution.

Availability: N >= 2, estimate and standard error finite, standard error positive. All
differences identical: "not available: all differences identical". No other model, link,
estimator or test is ever substituted.

The arithmetic follows the script that produced the development table of the protocol
(`runs/T033/artifacts/mixed-model-20261201/recheck.py`) operation by operation, so that the
table is reproduced. Software: numpy and scipy at the versions pinned in `uv.lock`
(`NUMPY_VERSION`, `SCIPY_VERSION`; `check_software` fails on any other version).
"""

from __future__ import annotations

import math
from collections.abc import Hashable, Sequence
from typing import Any

import numpy as np
import scipy
from scipy.optimize import minimize_scalar

NUMPY_VERSION = "2.5.5"
SCIPY_VERSION = "1.18.1"
GRID_LOG10 = tuple(round(-10 + 0.1 * k, 1) for k in range(121))   # -10.0, -9.9, ..., 2.0
GRID_STEP = 0.1
XATOL = 1e-10
MAXITER = 500
BOUNDARY_TOLERANCE = 1e-8        # times max(1, |l(0)|)
UPPER_END_MARGIN = 1e-6          # in log10(lam): an optimiser result this close to 2 is flagged
ALPHA = 0.05
ALL_IDENTICAL = "all differences identical"


def check_software() -> dict[str, str]:
    """The numpy and scipy versions in use; an error unless they are the registered ones."""
    found = {"numpy": np.__version__, "scipy": scipy.__version__}
    expected = {"numpy": NUMPY_VERSION, "scipy": SCIPY_VERSION}
    if found != expected:
        raise RuntimeError(f"the mixed-model test is registered with {expected}; found {found}")
    return found


def mixed_model_test(d: Sequence[float], cluster: Sequence[Hashable]) -> dict[str, Any]:
    """The registered test on the differences `d` with one cluster label per row.

    Always returns `rows`, `clusters` and `available`. When not available, `reason` says why.
    When available: `mu`, `se`, `z`, `p`, `tau2`, `sigma2`, `lambda`, `reml_loglik` (at the
    estimate), `reml_loglik_at_tau2_0`, `gain_over_tau2_0`, `at_boundary` (the estimate is
    lam = 0, where the test is the one-sample z-test on the rows), `at_upper_bound` (the
    estimate is the upper end lam = 100, or within `UPPER_END_MARGIN` of it in log10: the
    bounded optimiser approaches a bound and does not return it) and the optimiser's own report
    (`optimizer`; a result that did not converge within the iteration limit is used as it is
    and `success` is false)."""
    groups: dict[Hashable, list[float]] = {}
    for value, c in zip(d, cluster, strict=True):
        groups.setdefault(c, []).append(float(value))
    groups = {c: groups[c] for c in sorted(groups, key=str)}     # independent of row order
    n = np.array([len(g) for g in groups.values()], dtype=float)
    big_n, k = sum(len(g) for g in groups.values()), len(groups)
    out: dict[str, Any] = {"rows": big_n, "clusters": k}
    if big_n < 2:
        return {**out, "available": False, "reason": "fewer than two rows"}
    if any(not math.isfinite(x) for g in groups.values() for x in g):
        raise ValueError("a difference is not finite")
    first = next(iter(groups.values()))[0]
    if all(x == first for g in groups.values() for x in g):
        return {**out, "available": False, "reason": ALL_IDENTICAL}
    ybar = np.array([math.fsum(g) / len(g) for g in groups.values()])
    ssw = math.fsum((x - m) ** 2 for g, m in zip(groups.values(), ybar, strict=True) for x in g)

    def parts(lam: float) -> tuple[Any, float, float]:
        w = n / (1.0 + n * lam)
        mu = float((w * ybar).sum() / w.sum())
        q = ssw + float((w * (ybar - mu) ** 2).sum())
        return w, mu, q

    def loglik(lam: float) -> float:
        w, _, q = parts(lam)
        if q <= 0:
            return -math.inf
        return -0.5 * ((big_n - 1) * (math.log(2 * math.pi) + math.log(q / (big_n - 1)) + 1)
                       + float(np.log1p(n * lam).sum()) + math.log(float(w.sum())))

    if parts(0.0)[2] <= 0:       # Q(0) = 0 although the rows differ: below double precision
        return {**out, "available": False, "reason": "standard error is not positive"}
    ll0 = loglik(0.0)                                                         # step (1)
    grid = [(loglik(10.0 ** x), x) for x in GRID_LOG10]                       # step (2)
    _, x_best = max(grid, key=lambda t: (t[0], -t[1]))     # the smallest x on a tie
    lo = max(x_best - GRID_STEP, GRID_LOG10[0])                               # step (3)
    hi = min(x_best + GRID_STEP, GRID_LOG10[-1])
    res = minimize_scalar(lambda x: -loglik(10.0 ** x), bounds=(lo, hi), method="bounded",
                          options={"xatol": XATOL, "maxiter": MAXITER})
    lam, ll = 10.0 ** float(res.x), -float(res.fun)
    if loglik(10.0 ** x_best) > ll:
        lam, ll = 10.0 ** x_best, loglik(10.0 ** x_best)
    if not ll - ll0 > BOUNDARY_TOLERANCE * max(1.0, abs(ll0)):                # step (4)
        lam, ll = 0.0, ll0
    w, mu, q = parts(lam)
    sigma2 = q / (big_n - 1)
    se = math.sqrt(sigma2 / float(w.sum()))
    if not (math.isfinite(mu) and math.isfinite(se)):
        return {**out, "available": False, "reason": "estimate or standard error is not finite"}
    if not se > 0:
        return {**out, "available": False, "reason": "standard error is not positive"}
    z = mu / se
    return {**out, "available": True, "mu": mu, "se": se, "z": z,
            "p": math.erfc(abs(z) / math.sqrt(2)), "tau2": lam * sigma2, "sigma2": sigma2,
            "lambda": lam, "reml_loglik": ll, "reml_loglik_at_tau2_0": ll0,
            "gain_over_tau2_0": ll - ll0, "at_boundary": lam == 0.0,
            "at_upper_bound": lam > 0 and (lam >= 10.0 ** GRID_LOG10[-1] or math.log10(lam)
                                           >= GRID_LOG10[-1] - UPPER_END_MARGIN),
            "optimizer": {"grid_log10_lambda": x_best, "bounds": [lo, hi],
                          "log10_lambda": float(res.x), "iterations": int(res.nit),
                          "success": bool(res.success)}}
