"""The registered bootstrap routine (protocol section 7, "The registered bootstrap routine").

Every hypothesis interval is computed by `ratio_bootstrap` and `_quantile` of
`grace.eval.analysis.metrics.ablation_a`, the functions that produced the development table.
This module calls them with the registered constants and reimplements nothing: it only shapes
the rows into the arguments of that routine (one unit per row or per cluster, in the order of
the sorted unit names; the routine sums numerator and denominator per cluster, sorts the
cluster names as strings and draws from one `random.Random(SEED)`).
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


def row_units(keys: Sequence[str], d: Sequence[float], cluster: Sequence[str],
              all_clusters: Iterable[str] = ()
              ) -> tuple[dict[str, float], dict[str, float], dict[str, str]]:
    """Numerator, denominator and cluster per unit for the mean of the row values `d`: one unit
    per row (numerator the row value, denominator 1), in the order of the sorted row keys, so
    that the sums per cluster do not depend on the order of the records in a file. A cluster of
    `all_clusters` without a row gets one unit with numerator 0 and denominator 0: it is
    resampled like the others and adds 0 to both sums."""
    if len(set(keys)) != len(keys):
        raise ValueError("row keys are not unique")
    order = sorted(range(len(keys)), key=lambda i: keys[i])
    if not (len(keys) == len(d) == len(cluster)):
        raise ValueError("keys, values and clusters differ in length")
    num = {keys[i]: float(d[i]) for i in order}
    den = dict.fromkeys(num, 1.0)
    clusters = {keys[i]: cluster[i] for i in order}
    for name in sorted(set(all_clusters) - set(cluster)):
        unit = f"cluster without rows|{name}"
        if unit in den:
            raise ValueError(f"row key {unit!r} is reserved")
        num[unit], den[unit], clusters[unit] = 0.0, 0.0, name
    return num, den, clusters


def mean_interval(keys: Sequence[str], d: Sequence[float], cluster: Sequence[str],
                  all_clusters: Iterable[str] = ()) -> dict[str, Any]:
    """Mean of the row values `d` (a paired difference: the numerator is the sum of the row
    differences, the denominator the number of rows) with its registered interval."""
    return ratio_interval(*row_units(keys, d, cluster, all_clusters))
