"""Sensitivity analyses over clusters (protocol section 7, "Uncertainty and tests").

"Sensitivity analyses. Per-cluster differences, leave-one-cluster-out, the macro mean of cluster
means, and the sign test over clusters." Section 7, "Point estimates": "The macro mean of
cluster means is reported as a sensitivity analysis where clusters differ in size". Section 2:
"With 15 families the interval rule stands alone; a sign test over the families is reported
next to it (at least 12 of 15 in one direction gives p = 0.035)" and, for 8 conversations, "the
two-sided sign test gives p ~ 0.008".

All take the units of the registered bootstrap routine: numerator and denominator per unit and
the cluster of each unit. They decide nothing.

- `per_cluster`: sums and ratio per cluster.
- `leave_one_cluster_out`: for each cluster, the ratio of sums and its registered interval
  (the same routine, seed and number of resamples) on the other clusters.
- `macro_mean`: the unweighted mean of the cluster ratios; a cluster without rows has no ratio
  and is left out and counted.
- `sign_test`: clusters above, below and exactly on the threshold, and the exact two-sided
  binomial p (probability one half). A cluster exactly on the threshold counts as not in the
  predicted direction; clusters without rows are left out and counted.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping
from typing import Any

from grace.eval.analysis.registered import bootstrap


def per_cluster(num: Mapping[str, float], den: Mapping[str, float], clusters: Mapping[str, str]
                ) -> dict[str, dict[str, Any]]:
    """cluster -> rows (sum of the denominators), sum of the numerators, and their ratio."""
    nums: dict[str, list[float]] = defaultdict(list)
    dens: dict[str, list[float]] = defaultdict(list)
    for unit, d in den.items():
        nums[clusters[unit]].append(num.get(unit, 0.0))
        dens[clusters[unit]].append(d)
    out = {}
    for name in sorted(dens):
        n, total = math.fsum(dens[name]), math.fsum(nums[name])
        out[name] = {"rows": int(n) if n == int(n) else n, "sum": total,
                     "mean": total / n if n else None}
    return out


def leave_one_cluster_out(num: Mapping[str, float], den: Mapping[str, float],
                          clusters: Mapping[str, str]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name in sorted(set(clusters.values())):
        keep = [u for u in den if clusters[u] != name]
        rest_den = {u: den[u] for u in keep}
        if not keep or not sum(rest_den.values()):
            out[name] = {"status": "no row is left"}
            continue
        got = bootstrap.ratio_interval({u: num.get(u, 0.0) for u in keep}, rest_den,
                                       {u: clusters[u] for u in keep})
        out[name] = {"value": got["value"], "ci95": got["ci95"], "clusters": got["clusters"]}
    return out


def macro_mean(clusters: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """`clusters`: a result of `per_cluster`."""
    means = [c["mean"] for c in clusters.values() if c["mean"] is not None]
    return {"value": math.fsum(means) / len(means) if means else None, "clusters": len(means),
            "clusters_without_rows": len(clusters) - len(means)}


def sign_test(clusters: Mapping[str, Mapping[str, Any]], threshold: float = 0.0,
              direction: int | None = None) -> dict[str, Any]:
    """`clusters`: a result of `per_cluster`. The sign of a cluster is that of its sum minus
    threshold times its rows (for a paired difference: of the sum of its differences).
    `direction` (+1 or -1): the predicted side. A cluster exactly on the threshold counts as
    not in the predicted direction; p is the exact two-sided binomial value (probability one
    half) of the larger of the two counts among all clusters with rows. Clusters without rows
    are left out of n and counted. Without a predicted direction a cluster on the threshold
    belongs to neither side and p is then not computed."""
    above = below = on = 0
    for c in clusters.values():
        if not c["rows"]:
            continue
        side = c["sum"] - threshold * c["rows"]
        above += side > 0
        below += side < 0
        on += side == 0
    n = above + below + on
    out: dict[str, Any] = {"clusters": n, "above": above, "below": below, "on_threshold": on,
                           "clusters_without_rows": len(clusters) - n,
                           "predicted_direction": direction}
    if not n or (on and direction is None):
        out["p_two_sided"] = None
        out["note"] = ("no cluster with rows" if not n else
                       "not computed: a cluster lies exactly on the threshold and no direction "
                       "is predicted")
        return out
    if direction is None:
        k = max(above, below)
    else:
        predicted = above if direction > 0 else below
        out["in_predicted_direction"] = predicted
        k = max(predicted, n - predicted)
    out["p_two_sided"] = min(1.0, 2 * sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n)
    return out
