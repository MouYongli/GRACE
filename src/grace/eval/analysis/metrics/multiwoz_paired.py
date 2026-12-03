"""E017: paired differences between MultiWOZ cells, the share of the guard gain obtained by the
tag, and stale-value use (experiment file "Coverage of the reporting code"; decisions of the user
of 2026-12-02, D012 Log (33)).

Pure functions over item values; nothing here reads data or imports engine code (structure.md,
analysis rules). The item values come from the predictions of each cell, scored by the T028
definitions (`grace.cli.multiwoz.score_values`), and are handed in by `grace.cli.
formal_multiwoz_report`.

MultiWOZ has no hypothesis (protocol section 2, "Comparisons without a hypothesis"): every
comparison is a paired difference with a 95% interval, no test decides anything and no
equivalence is claimed. The interval is the registered routine of protocol section 7
(`ratio_bootstrap` and its interpolated `_quantile` of `grace.eval.analysis.metrics.ablation_a`;
open point 7): one unit per item (numerator the item's difference, denominator 1), clusters =
dialogues, 10,000 resamples, seed 20261129. The micro mean over the items of the population is
the reported value (D002); the macro mean of dialogue means, the per-dialogue differences and the
range of leave-one-dialogue-out estimates are sensitivity analyses. Strata with fewer than 100
items are descriptive (`small: true`).

An item that one cell has and the other has not is an error (`UnpairedError`), as is an item that
the two cells place in different dialogues.
"""

from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

from grace.eval.analysis.metrics.ablation_a import ratio_bootstrap

SMALL = 100                          # strata with fewer items are descriptive (experiment file)


class UnpairedError(ValueError):
    """The two (or four) cells of a comparison do not score the same items."""


def _check_paired(arms: Sequence[Mapping[str, float]], clusters: Sequence[Mapping[str, str]],
                  names: Sequence[str]) -> list[str]:
    keys = set(arms[0])
    for name, arm in zip(names[1:], arms[1:], strict=True):
        if set(arm) != keys:
            only_a, only_b = sorted(keys - set(arm)), sorted(set(arm) - keys)
            raise UnpairedError(f"{names[0]} and {name} do not score the same items: "
                                f"{len(only_a)} only in {names[0]} (e.g. {only_a[:3]}), "
                                f"{len(only_b)} only in {name} (e.g. {only_b[:3]})")
    for name, cl in zip(names, clusters, strict=True):
        if set(cl) != keys:
            raise UnpairedError(f"{name}: clusters do not cover the items")
    for name, cl in zip(names[1:], clusters[1:], strict=True):
        moved = sorted(k for k in keys if cl[k] != clusters[0][k])
        if moved:
            raise UnpairedError(f"{names[0]} and {name} place items in different dialogues, "
                                f"e.g. {moved[:3]}")
    if not keys:
        raise UnpairedError(f"{', '.join(names)}: no items")
    return sorted(keys)


def _check_values(values: Mapping[str, float], name: str) -> None:
    for key, value in values.items():
        if value is None or not 0.0 <= float(value) <= 1.0:
            raise ValueError(f"{name}: item {key} has value {value!r}, not in [0, 1]")


def _interval(num: Mapping[str, float], clusters: Mapping[str, str], *, resamples: int,
              seed: int) -> dict[str, Any]:
    """The registered routine on one unit per item (denominator 1), units in sorted order."""
    keys = sorted(num)
    boot = ratio_bootstrap({k: float(num[k]) for k in keys}, dict.fromkeys(keys, 1.0),
                           {k: clusters[k] for k in keys}, resamples=resamples, seed=seed)
    if boot is None:                                        # no item: excluded by the callers
        raise ValueError("no item")
    return {"value": boot["value"], "ci95": list(boot["ci95"]), "clusters": boot["n_clusters"]}


def _by_dialogue(values: Mapping[str, float], clusters: Mapping[str, str]
                 ) -> dict[str, tuple[float, int]]:
    sums: dict[str, list[float]] = defaultdict(lambda: [0.0, 0])
    for key, value in values.items():
        entry = sums[clusters[key]]
        entry[0] += float(value)
        entry[1] += 1
    return {c: (s, int(n)) for c, (s, n) in sums.items()}


def cell_summary(values: Mapping[str, float], clusters: Mapping[str, str],
                 outputs: Mapping[str, str], *, interval: bool = False, resamples: int = 0,
                 seed: int = 0) -> dict[str, Any]:
    """Micro mean over the items (invalid outputs already 0), macro mean of dialogue means, the
    number of items, of invalid outputs and of dialogues; with `interval`, the registered 95%
    interval of the micro mean."""
    _check_values(values, "cell")
    if not values:
        return {"value": None, "macro": None, "n": 0, "n_invalid": 0, "dialogues": 0}
    per = _by_dialogue(values, clusters)
    out = {"value": sum(float(v) for v in values.values()) / len(values),
           "macro": sum(s / n for s, n in per.values()) / len(per), "n": len(values),
           "n_invalid": sum(outputs[k] == "invalid" for k in values), "dialogues": len(per),
           "small": len(values) < SMALL}
    if interval:
        out["ci95"] = _interval(values, clusters, resamples=resamples, seed=seed)["ci95"]
    return out


def paired_difference(a: Mapping[str, float], b: Mapping[str, float],
                      clusters_a: Mapping[str, str], clusters_b: Mapping[str, str], *,
                      resamples: int, seed: int, outputs_a: Mapping[str, str] | None = None,
                      outputs_b: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Mean of a - b over the same items, with the registered 95% dialogue-cluster interval and
    the sensitivity analyses: macro mean of dialogue mean differences, dialogues in which a is
    higher, lower or equal, and the range of the micro difference with one dialogue left out.
    With `outputs_a` and `outputs_b`, the number of items with invalid output in each cell."""
    keys = _check_paired([a, b], [clusters_a, clusters_b], ["a", "b"])
    _check_values(a, "a")
    _check_values(b, "b")
    diff = {k: float(a[k]) - float(b[k]) for k in keys}
    boot = _interval(diff, clusters_a, resamples=resamples, seed=seed)
    per = _by_dialogue(diff, clusters_a)
    total, n = sum(diff.values()), len(keys)
    loo = [(total - s) / (n - c) for s, c in per.values() if n - c > 0]
    dialogue_means = [s / c for s, c in per.values()]
    return {"difference": boot["value"], "ci95": boot["ci95"],
            "a": sum(float(a[k]) for k in keys) / n, "b": sum(float(b[k]) for k in keys) / n,
            "n": n, "dialogues": boot["clusters"], "small": n < SMALL,
            "macro_difference": sum(dialogue_means) / len(dialogue_means),
            "dialogues_a_higher": sum(m > 0 for m in dialogue_means),
            "dialogues_b_higher": sum(m < 0 for m in dialogue_means),
            "dialogues_equal": sum(m == 0 for m in dialogue_means),
            "leave_one_dialogue_out": [min(loo), max(loo)] if loo else None,
            "n_invalid_a": (sum(outputs_a[k] == "invalid" for k in keys)
                            if outputs_a is not None else None),
            "n_invalid_b": (sum(outputs_b[k] == "invalid" for k in keys)
                            if outputs_b is not None else None),
            "resamples": resamples, "seed": seed}


def undefined_resamples(den: Mapping[str, float], clusters: Mapping[str, str], *,
                        resamples: int, seed: int) -> int:
    """The resamples of `ratio_bootstrap` whose denominator is 0 (the routine drops them): the
    same draws, from the same per-cluster sums of the sorted cluster names and one
    `random.Random(seed)`, counted without computing a ratio."""
    cd: dict[str, float] = defaultdict(float)
    for unit, d in den.items():
        cd[clusters[unit]] += d
    names = sorted(cd)
    rng = random.Random(seed)
    return sum(1 for _ in range(resamples)
               if not sum(cd[c] for c in [rng.choice(names) for _ in names]))


def guard_share(tag_on: Mapping[str, float], tag_off: Mapping[str, float],
                guard_on: Mapping[str, float], guard_off: Mapping[str, float],
                clusters: Sequence[Mapping[str, str]], *, resamples: int, seed: int
                ) -> dict[str, Any]:
    """Share of the guard gain obtained by the tag (plan 4.2 narrowing rule; E011's
    `ablation_b.guard_share`): (tag_on - tag_off) / (guard_on - guard_off), summed over the same
    items, with the 95% interval of the registered routine (numerator the tag difference,
    denominator the guard difference per item; the routine drops a resample whose guard gain is
    0; `undefined_resamples` counts them, as E011's `guard_share` does). `clusters`: the
    clusters of the four cells in the order of the arguments. Descriptive; `share` is None when
    the guard gain over all items is 0, `ci95` None when every resample is undefined."""
    arms = [tag_on, tag_off, guard_on, guard_off]
    keys = _check_paired(arms, clusters, ["tag_on", "tag_off", "guard_on", "guard_off"])
    for name, arm in zip(("tag_on", "tag_off", "guard_on", "guard_off"), arms, strict=True):
        _check_values(arm, name)
    num = {k: float(tag_on[k]) - float(tag_off[k]) for k in keys}
    den = {k: float(guard_on[k]) - float(guard_off[k]) for k in keys}
    n = len(keys)
    out: dict[str, Any] = {"n": n, "tag_gain": sum(num.values()) / n,
                           "guard_gain": sum(den.values()) / n, "resamples": resamples,
                           "seed": seed}
    cl = {k: clusters[0][k] for k in keys}
    dialogues = len(set(cl.values()))
    if not sum(den.values()):
        return {**out, "share": None, "ci95": None, "dialogues": dialogues,
                "undefined_resamples": None,
                "note": "the guard gain over all items is 0; the share is undefined"}
    undefined = undefined_resamples(den, cl, resamples=resamples, seed=seed)
    out["undefined_resamples"] = undefined
    if undefined == resamples:
        return {**out, "share": sum(num.values()) / sum(den.values()), "ci95": None,
                "dialogues": dialogues,
                "note": "every resample has a guard gain of 0; no interval"}
    boot = ratio_bootstrap(num, den, cl, resamples=resamples, seed=seed)
    return {**out, "share": boot["value"], "ci95": list(boot["ci95"]),
            "dialogues": boot["n_clusters"]}


# ---------------------------------------------------------------------------------------------
# Table


def _f(x: float | None, digits: int = 4) -> str:
    return "-" if x is None else f"{x:.{digits}f}"


def _n(x: int | None) -> str:
    return "-" if x is None else str(x)


def _ci(ci: Sequence[float] | None) -> str:
    return "-" if not ci else f"[{_f(ci[0])}, {_f(ci[1])}]"


def render_table(result: Mapping[str, Any]) -> str:
    """Markdown tables of a result of `grace.cli.formal_multiwoz_report`."""
    lines = [f"# E017 · MultiWOZ: paired differences ({result['kind']})", ""]
    if result["kind"] == "formal-partial":
        lines += ["**Partial formal analysis: cells are missing (listed below); this is not the "
                  "final E017 result and its numbers are not reported as such.**", ""]
    elif result["kind"] != "formal":
        lines += ["**Not a formal analysis: development or smoke runs; no result of it is "
                  "reported.**", ""]
    b = result["bootstrap"]
    lines += [
        "No hypothesis (protocol section 2): every comparison is a paired difference with a 95% "
        "percentile interval from a cluster bootstrap over dialogues; no test decides anything "
        "and no equivalence is claimed. Micro mean over the items of the population (D002); "
        "macro mean of dialogue means and leave-one-dialogue-out as sensitivity. Invalid output "
        "counts as wrong. Strata with fewer than 100 items are descriptive (marked *).",
        "",
        f"Bootstrap: `{b['routine']}`, {b['resamples']} resamples, seed {b['seed']}, clusters = "
        f"{b['cluster']}. Code `{result['code_sha']}`"
        + (" (dirty worktree)" if result["code_dirty"] else "") + f"; split `{result['split']}`"
        f", {result['n_dialogues']} dialogues, {result['n_reads']} reads.", ""]
    lines += ["## Not run or not reported here", ""]
    lines += [f"- {item['what']}: {item['status']} ({item['record']})" for item in
              result["not_run"]]
    if result.get("missing_cells"):
        lines += [f"- cell `{c}`: no registered score run found; its comparisons are not "
                  "available" for c in result["missing_cells"]]
    lines += [f"- Supplement, no verdict: {s}" for s in result["supplement"]]
    lines += [""]
    main = result["metrics"]["table"]
    for setting in sorted(result["cells"]):
        cells = result["cells"][setting]
        lines += [f"## Setting ({setting}): per cell", "",
                  "| System | " + " | ".join(f"`{m}`" for m in main) + " |",
                  "| --- | " + " | ".join("---" for _ in main) + " |"]
        for system in result["systems_order"]:
            if system not in cells:
                continue
            row = [f"{system}{' (supplement)' if system in result['supplement_systems'] else ''}"]
            for m in main:
                s = cells[system]["metrics"].get(m)
                row.append("-" if s is None else f"{_f(s['value'])} (n={s['n']}, "
                           f"inv={s['n_invalid']})")
            lines.append("| " + " | ".join(row) + " |")
        lines += ["", f"Stale-value use (`{result['stale_value']['metric']}`, "
                  f"{result['stale_value']['definition']}; lower is better; descriptive; an "
                  "invalid output holds no value and counts as no stale use, so the invalid "
                  "items are shown):", "",
                  "| System | value | 95% interval | n | invalid |",
                  "| --- | --- | --- | --- | --- |"]
        for system in result["systems_order"]:
            s = cells.get(system, {}).get("metrics", {}).get(result["stale_value"]["metric"])
            if s is not None:
                lines.append(f"| {system} | {_f(s['value'])} | {_ci(s.get('ci95'))} | {s['n']} "
                             f"| {s['n_invalid']} |")
        primary = result["metrics"]["primary"] + result["metrics"]["primary_exact"]
        lines += ["", f"## Setting ({setting}): paired differences, primary metrics", "",
                  "Difference a - b with its 95% interval; `-exact`: exact match (sensitivity).",
                  "", "| Contrast (a - b) | Families | " + " | ".join(f"`{m}`" for m in primary)
                  + " |", "| --- | --- | " + " | ".join("---" for _ in primary) + " |"]
        for label, c in result["contrasts"].get(setting, {}).items():
            row = [label + (" (supplement)" if c["supplement"] else ""), ", ".join(c["families"])]
            for m in primary:
                d = c["metrics"].get(m)
                row.append(c.get("status", "-") if d is None else
                           f"{_f(d['difference'])} {_ci(d['ci95'])}")
            lines.append("| " + " | ".join(row) + " |")
        share = result["guard_share"].get(setting) or {}
        if share.get("metrics"):
            lines += ["", f"## Setting ({setting}): share of the guard gain obtained by the tag",
                      "", f"({share['tag']}) / ({share['guard']}), descriptive.", "",
                      "| Metric | share | 95% interval | tag gain | guard gain | n | "
                      "undefined resamples |", "| --- | --- | --- | --- | --- | --- | --- |"]
            for m, s in share["metrics"].items():
                undefined = s.get("undefined_resamples")
                lines.append(f"| `{m}` | {_f(s['share'])} | {_ci(s['ci95'])} | "
                             f"{_f(s['tag_gain'])} | {_f(s['guard_gain'])} | {s['n']} | "
                             f"{'-' if undefined is None else undefined} |")
        elif share.get("status"):
            lines += ["", f"Share of the guard gain obtained by the tag: {share['status']}."]
        lines += ["", f"## Setting ({setting}): every paired difference", "",
                  f"Invalid outputs count as wrong; for `{result['stale_value']['metric']}` "
                  "(lower is better) an invalid output counts as no stale use (E011's "
                  "definition), so the last column gives the invalid items of each cell.", "",
                  "| Contrast (a - b) | Metric | n | dialogues | a | b | a - b | 95% interval | "
                  "macro | leave-one-out range | dialogues a>b / a<b / = | invalid a / b |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for label, c in result["contrasts"].get(setting, {}).items():
            for m, d in c["metrics"].items():
                loo = d["leave_one_dialogue_out"]
                lines.append(
                    f"| {label} | `{m}`{'*' if d['small'] else ''} | {d['n']} | {d['dialogues']} "
                    f"| {_f(d['a'])} | {_f(d['b'])} | {_f(d['difference'])} | {_ci(d['ci95'])} "
                    f"| {_f(d['macro_difference'])} | {_ci(loo)} | {d['dialogues_a_higher']} / "
                    f"{d['dialogues_b_higher']} / {d['dialogues_equal']} | "
                    f"{_n(d.get('n_invalid_a'))} / {_n(d.get('n_invalid_b'))} |")
        lines.append("")
    return "\n".join(lines) + "\n"
