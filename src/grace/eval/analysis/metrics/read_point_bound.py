"""E009 read-point bound: totals over the per-read records of
`grace.eval.runner.probes.read_point_staleness` (`reads.jsonl`, `histories.jsonl`).

Pure functions; nothing here imports the engine (structure.md, analysis rules). For a read that
hits no answer-stale view under an arm, the arm presents the same view content as read-time
re-query, so the share of reads that hit at least one answer-stale view bounds the difference in
accuracy between that arm and read-time re-query (in points of a per-read score in [0, 1]).

Per benchmark: reads, reads with a view hit; per arm, reads hitting an answer-stale view,
reads hitting only citation-stale views, the change types and families of the answer-stale hits
(a read counts once per type present), and the stale resident views at the read. `intervals`
adds percentile bootstrap intervals over histories for the read shares (benchmarks with at least
`min_histories` histories).
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from grace.eval.analysis.metrics.natural_staleness import _percentile, share


def _read_flags(read: Mapping[str, Any], arms: Sequence[str]) -> dict[str, Any]:
    hits = read["hits"]
    out: dict[str, Any] = {"hit": bool(hits)}
    for arm in arms:
        levels = [h["arms"][arm] for h in hits]
        out[arm] = ("answer" if "answer" in levels
                    else "citation" if "citation" in levels else "none")
    return out


def summarise(reads: Iterable[Mapping[str, Any]], histories: Iterable[Mapping[str, Any]],
              arms: Sequence[str]) -> dict[str, Any]:
    reads, histories = list(reads), list(histories)
    out: dict[str, Any] = {}
    for benchmark in sorted({r["benchmark"] for r in reads}):
        rs = [r for r in reads if r["benchmark"] == benchmark]
        hs = [h for h in histories if h["benchmark"] == benchmark]
        n = len(rs)
        flags = [_read_flags(r, arms) for r in rs]
        with_hit = sum(f["hit"] for f in flags)
        families = Counter(h["family"] for r in rs for h in r["hits"])
        per_arm = {}
        for arm in arms:
            answer = [r for r, f in zip(rs, flags, strict=True) if f[arm] == "answer"]
            citation = sum(f[arm] == "citation" for f in flags)
            types, fams = Counter(), Counter()
            for r in answer:
                stale = [h for h in r["hits"] if h["arms"][arm] == "answer"]
                types.update({t for h in stale for t in h["types_answer"]} or {"untyped"})
                fams.update({h["family"] for h in stale})
            resident = Counter()
            for h in hs:
                resident.update(h["resident"][arm])
            per_arm[arm] = {
                "reads_answer_stale_hit": len(answer),
                "share_of_reads": share(len(answer), n),
                "bound_points": round(100.0 * len(answer) / n, 2) if n else None,
                "share_of_hit_reads": share(len(answer), with_hit),
                "reads_citation_stale_hit_only": citation,
                "answer_stale_hits_by_type": dict(sorted(types.items())),
                "answer_stale_hits_by_family": dict(sorted(fams.items())),
                "resident_views_stale_at_read": dict(sorted(resident.items())),
            }
        out[benchmark] = {
            "reads": n, "histories": len({r["history_id"] for r in rs}),
            "reads_with_hit": with_hit, "share_with_hit": share(with_hit, n),
            "hits": sum(len(r["hits"]) for r in rs),
            "hits_by_family": dict(sorted(families.items())),
            "resident_views_at_read": sum(h["resident"]["views"] for h in hs),
            "unrefreshed_hit_levels": dict(sorted(Counter(
                h["unrefreshed_level"] for r in rs for h in r["hits"]).items())),
            "arms": per_arm,
        }
    return out


def intervals(reads: Iterable[Mapping[str, Any]], arms: Sequence[str], *, resamples: int,
              seed: int, level: float = 0.95, min_histories: int = 10) -> dict[str, Any]:
    """Percentile bootstrap over histories of the share of reads with a hit and, per arm, of
    reads hitting an answer-stale view (ratio of resampled sums)."""
    by: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for r in reads:
        by[r["benchmark"]][r["history_id"]].append(_read_flags(r, arms))
    out: dict[str, Any] = {}
    for benchmark in sorted(by):
        units = []
        for h in sorted(by[benchmark]):
            fl = by[benchmark][h]
            units.append((len(fl), sum(f["hit"] for f in fl),
                          {a: sum(f[a] == "answer" for f in fl) for a in arms}))
        if len(units) < min_histories:
            out[benchmark] = {"histories": len(units),
                              "skipped": f"fewer than {min_histories} histories"}
            continue
        rng = random.Random(seed)
        draws: dict[str, list[float]] = {"share_with_hit": [], **{a: [] for a in arms}}
        for _ in range(resamples):
            n, hit, c = 0, 0, Counter()
            for i in (rng.randrange(len(units)) for _ in units):
                n += units[i][0]
                hit += units[i][1]
                c.update(units[i][2])
            draws["share_with_hit"].append(hit / n)
            for a in arms:
                draws[a].append(c[a] / n)
        lo, hi = (1 - level) / 2, 1 - (1 - level) / 2
        out[benchmark] = {"histories": len(units), "resamples": resamples, "seed": seed,
                          "level": level, "unit": "history", "method": "percentile bootstrap",
                          "intervals": {k: [round(_percentile(sorted(v), lo), 4),
                                            round(_percentile(sorted(v), hi), 4)]
                                        for k, v in draws.items()}}
    return out
