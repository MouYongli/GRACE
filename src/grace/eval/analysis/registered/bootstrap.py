"""The registered bootstrap routine (protocol section 7, "The registered bootstrap routine").

Every hypothesis interval is computed by `ratio_bootstrap` and `_quantile` of
`grace.eval.analysis.metrics.ablation_a`, the functions that produced the development table.
This module calls them with the registered constants and reimplements nothing: it only shapes
the rows into the arguments of that routine (one unit per row or per cluster; the routine sums
numerator and denominator per cluster, sorts the cluster names as strings and draws from one
`random.Random(SEED)`).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from grace.eval.analysis.metrics.ablation_a import ratio_bootstrap

SEED = 20261129
RESAMPLES = 10_000


def ratio_interval(num: Mapping[str, float], den: Mapping[str, float],
                   clusters: Mapping[str, str]) -> dict[str, Any]:
    """Ratio of sums with its registered 95% interval. `num`, `den`: unit -> value; `clusters`:
    unit -> cluster name. A unit with denominator 0 keeps its cluster among those resampled."""
    if set(num) - set(den):
        raise ValueError("a numerator has no denominator")
    for unit in den:
        if not isinstance(unit, str) or not isinstance(clusters[unit], str):
            raise TypeError("unit and cluster names must be strings (they are sorted as strings)")
    result = ratio_bootstrap(num, den, clusters, resamples=RESAMPLES, seed=SEED)
    if result is None:
        raise ValueError("the denominator of the ratio is 0")
    return {"value": result["value"], "ci95": list(result["ci95"]),
            "numerator": result["numerator"], "denominator": result["denominator"],
            "clusters": result["n_clusters"], "resamples": result["resamples"],
            "seed": result["seed"]}


def mean_interval(keys: Sequence[str], d: Sequence[float], cluster: Sequence[str],
                  all_clusters: Iterable[str] = ()) -> dict[str, Any]:
    """Mean of the row values `d` (a paired difference: the numerator is the sum of the row
    differences, the denominator the number of rows) with its registered interval.
    `all_clusters`: every cluster of the population; one without a row is resampled like the
    others and adds 0 to both sums."""
    if len(set(keys)) != len(keys):
        raise ValueError("row keys are not unique")
    num = dict(zip(keys, (float(x) for x in d), strict=True))
    den = dict.fromkeys(keys, 1.0)
    clusters = dict(zip(keys, cluster, strict=True))
    for name in sorted(set(all_clusters) - set(cluster)):
        unit = f"cluster without rows|{name}"
        if unit in den:
            raise ValueError(f"row key {unit!r} is reserved")
        num[unit], den[unit], clusters[unit] = 0.0, 0.0, name
    return ratio_interval(num, den, clusters)
