"""The registered analysis of each hypothesis from run directories, and its table.

For every analysis: the paired rows (`rows`), the registered interval (`bootstrap`), the
mixed-model test (`mixed_model`), the verdict of the interval rule and the statement of
agreement between the two (`rules`). What the protocol fixes per hypothesis (sections 2, 7):

- H2a: `claim_pattern` minus `predicate_level`, on gold and on extracted graphs; holds only if
  it holds on both.
- H2b: `claim_pattern` minus each repaired citation-based strategy; holds only against both.
- H2c: the share of answer-stale events of types C2, C3, C4 against one half. LongMemEval-S:
  interval and test. LoCoMo: the point estimate decides, the interval is reported, no test. The
  share without the count family is reported next to each.
- H1a: one verdict per model setting and no overall verdict; supported only when the interval
  lies above 0 and every conversation shows a positive difference; the version without
  conversation conv-30 is a sensitivity analysis.
- H1b: a verdict in setting (b); setting (a) is descriptive (no verdict, no statement of
  agreement).

A run that is not completed, or that covers fewer clusters, histories or reads than registered,
leaves its analysis "not tested": nothing is computed on what did complete. A run that covers
more than registered is an error. `scope="development"` is for the development runs behind the
table of section 7: the registered counts are not applied, only development splits are
accepted, and the result is labelled as development.

Only files of run directories are read (structure.md): `run.json` and the record files of each
run, and `resolved-config.yaml` of the system run a score run names as its upstream.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml

from grace.eval.analysis.metrics.ablation_a import read_jsonl
from grace.eval.analysis.registered import bootstrap, mixed_model, rules
from grace.eval.analysis.registered import rows as paired
from grace.eval.analysis.registered.rows import Rows

SCOPES = ("registered", "development")
DEVELOPMENT_SPLIT = "dev"
DIRECTION = {"H2a": -1, "H2b": -1, "H2c": 1, "H1a": 1, "H1b": 1}
H2A_STRATEGIES = ("claim_pattern", "predicate_level")
H2B_STRATEGY = "claim_pattern"
H2B_COMPARATORS = {"used_claims": "used_claims@repaired",
                   "used_claims_patterns": "used_claims_patterns@repaired"}
H2C_BENCHMARKS = {"longmemeval-s": "LongMemEval-S", "locomo": "LoCoMo"}
H2C_WITHOUT_FAMILY = "count"
ENGINES = {"H1a": ("configs/engines/grace.yaml", "configs/engines/grace-slots.yaml"),
           "H1b": ("configs/engines/grace.yaml", "configs/engines/rrf.yaml")}
SETTINGS = {"a": "configs/models/qwen3-32b.yaml", "b": "configs/models/qwen3-8b.yaml"}
BUDGET_TOKENS = 1024
H1A_EXCLUDED_CONVERSATION = "conv-30"
# Registered sizes (protocol section 2): clusters, histories behind them, reads.
REGISTERED_COUNTS: dict[str, dict[str, int]] = {
    "H2a": {"clusters": 15, "histories": 525},
    "H2b": {"clusters": 15, "histories": 525},
    "H2c/longmemeval-s": {"clusters": 277},
    "H2c/locomo": {"clusters": 8},
    "H1a": {"clusters": 8, "rows": 1232},
    "H1b": {"clusters": 15, "histories": 300},
}
NOT_PROVIDED = "not provided"
ANALYSED = "analysed"


class PopulationError(ValueError):
    """A run is not the registered population (or not of the scope asked for)."""


def constants() -> dict[str, Any]:
    """The registered constants this code applies, recorded with every result."""
    return {
        "bootstrap": {"routine": "grace.eval.analysis.metrics.ablation_a:ratio_bootstrap",
                      "seed": bootstrap.SEED, "resamples": bootstrap.RESAMPLES,
                      "interval": "95% percentile"},
        "mixed_model": {"grid_log10_lambda": [mixed_model.GRID_LOG10[0],
                                              mixed_model.GRID_LOG10[-1], mixed_model.GRID_STEP],
                        "grid_points": len(mixed_model.GRID_LOG10),
                        "xatol": mixed_model.XATOL, "maxiter": mixed_model.MAXITER,
                        "boundary_tolerance": mixed_model.BOUNDARY_TOLERANCE,
                        "alpha": mixed_model.ALPHA,
                        "numpy": mixed_model.NUMPY_VERSION, "scipy": mixed_model.SCIPY_VERSION},
        "direction": DIRECTION, "h2a_strategies": list(H2A_STRATEGIES),
        "h2b_strategy": H2B_STRATEGY, "h2b_comparators": H2B_COMPARATORS,
        "h2c": {"types": list(paired.H2C_TYPES), "threshold": paired.H2C_THRESHOLD,
                "without_family": H2C_WITHOUT_FAMILY},
        "h1a": {"metric": paired.H1A_METRIC, "engines": list(ENGINES["H1a"]),
                "excluded_conversation_sensitivity": H1A_EXCLUDED_CONVERSATION},
        "h1b": {"metric": "set-match", "engines": list(ENGINES["H1b"]),
                "question_types": list(paired.H1B_QUESTION_TYPES)},
        "budget_tokens": BUDGET_TOKENS, "model_settings": SETTINGS,
        "registered_counts": REGISTERED_COUNTS,
    }


# ---------------------------------------------------------------------------------------------
# Run directories


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load_run(run_dir: Path, files: Sequence[str], scope: str) -> dict[str, Any]:
    """`run.json` of a run directory and the checksums of the record files that will be read.
    Fails before any record is read when the run's split does not fit the scope."""
    if scope not in SCOPES:
        raise ValueError(f"scope must be one of {SCOPES}")
    run_dir = Path(run_dir).resolve()
    run_json = run_dir / "run.json"
    if not run_json.is_file():
        raise FileNotFoundError(f"{run_dir}: not a run directory (no run.json)")
    data = json.loads(run_json.read_text(encoding="utf-8"))
    splits = sorted({str(d.get("split")) for d in data.get("data") or []})
    if scope == "development" and splits != [DEVELOPMENT_SPLIT]:
        raise PopulationError(f"{run_dir}: scope development accepts only runs on the split "
                              f"{DEVELOPMENT_SPLIT!r}; this run names {splits}")
    if scope == "registered" and (not splits or DEVELOPMENT_SPLIT in splits):
        raise PopulationError(f"{run_dir}: scope registered does not accept a run on {splits}")
    info = {"path": run_dir.as_posix(), "run_json_sha256": _sha256(run_json),
            **{k: data.get(k) for k in ("run_id", "experiment", "stage", "status", "code_sha",
                                        "code_dirty", "config_path", "config_sha256")},
            "data": [{k: d.get(k) for k in ("benchmark", "version", "split", "manifest_sha256")}
                     for d in data.get("data") or []],
            "upstream": [{"run_id": u.get("run_id"), "path": u.get("path")}
                         for u in data.get("upstream") or []],
            "files": {}}
    if info["status"] == "completed":
        for name in files:
            if not (run_dir / name).is_file():
                raise FileNotFoundError(f"{run_dir}: completed run without {name}")
            info["files"][name] = _sha256(run_dir / name)
    return info


def load_score_run(run_dir: Path, scope: str, engine: str, setting: str) -> dict[str, Any]:
    """A score run and what its upstream system run records about the system: engine config,
    memory budget and answering model. A recorded value that is not the registered one is an
    error; a value the upstream run does not record is listed under `not_verified`."""
    info = load_run(run_dir, ("scores.jsonl",), scope)
    system: dict[str, Any] = {"engine_config": None, "budget_tokens": None, "model_config": None}
    upstream = info["upstream"][0]["path"] if info["upstream"] else None
    resolved = Path(upstream) / "resolved-config.yaml" if upstream else None
    if resolved is not None and resolved.is_file():
        config = yaml.safe_load(resolved.read_text(encoding="utf-8")) or {}
        model = config.get("model")
        system = {"engine_config": config.get("engine_config"),
                  "budget_tokens": config.get("budget_tokens"),
                  "model_config": model.get("model_config") if isinstance(model, dict) else None}
    expected = {"engine_config": engine, "budget_tokens": BUDGET_TOKENS,
                "model_config": SETTINGS[setting]}
    for key, value in expected.items():
        if system[key] is not None and system[key] != value:
            raise PopulationError(f"{info['path']}: upstream {key} is {system[key]!r}, "
                                  f"registered for this input: {value!r}")
    info["system"] = {**system, "expected": expected,
                      "not_verified": sorted(k for k, v in system.items() if v is None)}
    return info


def _incomplete(runs: Sequence[Mapping[str, Any]]) -> str | None:
    for run in runs:
        if run["status"] != "completed":
            return f"run {run['run_id']} is {run['status']!r}, not completed"
    return None


def _short(observed: Mapping[str, int], expected: Mapping[str, int] | None) -> str | None:
    """Reason for "not tested" when the run covers less than registered; an error when it
    covers more (it is then not the registered population)."""
    for key, want in (expected or {}).items():
        if observed[key] > want:
            raise PopulationError(f"{observed[key]} {key} where {want} are registered: not the "
                                  "registered population")
    for key, want in (expected or {}).items():
        if observed[key] < want:
            return f"incomplete: {observed[key]} of {want} registered {key}"
    return None


def _expected(name: str, scope: str) -> dict[str, int] | None:
    return REGISTERED_COUNTS[name] if scope == "registered" else None


# ---------------------------------------------------------------------------------------------
# One analysis


def _per_cluster(rows: Rows) -> dict[str, dict[str, Any]]:
    values: dict[str, list[float]] = defaultdict(list)
    for d, c in zip(rows.d, rows.cluster, strict=True):
        values[c].append(d)
    return {c: {"rows": len(v), "sum": math.fsum(v), "mean": math.fsum(v) / len(v)}
            for c, v in sorted(values.items())}


def _observed(rows: Rows) -> dict[str, int]:
    return {"clusters": len(rows.clusters), "histories": len(rows.histories),
            "rows": len(rows.keys)}


def _estimates(rows: Rows) -> dict[str, Any]:
    """Interval and test of the mean of the paired differences."""
    per_cluster = _per_cluster(rows)
    return {"status": ANALYSED, **_observed(rows),
            "clusters_without_rows": sorted(rows.clusters - set(per_cluster)),
            "bootstrap": bootstrap.mean_interval(rows.keys, rows.d, rows.cluster, rows.clusters),
            "mixed_model": mixed_model.mixed_model_test(rows.d, rows.cluster),
            "per_cluster": per_cluster}


def _not_tested(reason: str) -> dict[str, Any]:
    return {"status": rules.NOT_TESTED, "verdict": rules.NOT_TESTED, "reason": reason}


def _decide(entry: dict[str, Any], hypothesis: str, threshold: float = 0.0) -> dict[str, Any]:
    entry["verdict"] = rules.interval_verdict(entry["bootstrap"]["ci95"], DIRECTION[hypothesis],
                                              threshold)
    entry["agreement"] = rules.agreement(entry["verdict"], entry["mixed_model"],
                                         DIRECTION[hypothesis])
    return entry


def _hypothesis(components: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    states = [c.get("verdict", c["status"]) for c in components.values()]
    if NOT_PROVIDED in states:
        verdict = (rules.NOT_TESTED if rules.NOT_TESTED in states
                   else "not evaluated: an input is not provided")
    else:
        verdict = rules.combine(states)
    return {"verdict": verdict, "components": dict(components)}


def analyse_h2(gold: Path | None, extracted: Path | None, scope: str
               ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """H2a (gold and extracted graphs) and H2b (extracted graphs). Returns the two hypothesis
    entries and the run records."""
    runs: dict[str, Any] = {}
    h2a: dict[str, dict[str, Any]] = {"gold": {"status": NOT_PROVIDED},
                                      "extracted": {"status": NOT_PROVIDED}}
    h2b: dict[str, dict[str, Any]] = {name: {"status": NOT_PROVIDED} for name in H2B_COMPARATORS}
    for name, run_dir in (("gold", gold), ("extracted", extracted)):
        if run_dir is None:
            continue
        run = runs[f"h2-{name}"] = load_run(run_dir, ("instances.jsonl",), scope)
        targets = [("H2a", h2a, name)] + ([("H2b", h2b, c) for c in H2B_COMPARATORS]
                                           if name == "extracted" else [])
        reason = _incomplete([run])
        instances = [] if reason else read_jsonl(Path(run["path"]) / "instances.jsonl")
        for hypothesis, entries, key in targets:
            if reason:
                entries[key] = _not_tested(reason)
                continue
            if hypothesis == "H2a":
                rows = paired.h2a_rows(instances, *H2A_STRATEGIES, extracted=name == "extracted")
                contrast = " - ".join(H2A_STRATEGIES)
            else:
                rows = paired.h2b_rows(instances, H2B_STRATEGY, H2B_COMPARATORS[key])
                contrast = f"{H2B_STRATEGY} - {H2B_COMPARATORS[key]}"
            short = _short(_observed(rows), _expected(hypothesis, scope))
            entries[key] = (_not_tested(short) if short else
                            _decide({**_estimates(rows), "contrast": contrast,
                                     "population": rows.detail}, hypothesis))
            entries[key]["run"] = run["run_id"]
    return _hypothesis(h2a), _hypothesis(h2b), runs


def analyse_h2c(run_dirs: Mapping[str, Path | None], scope: str
                ) -> tuple[dict[str, Any], dict[str, Any]]:
    """H2c per benchmark. LongMemEval-S: interval against one half and the test. LoCoMo: the
    point estimate against one half; its interval is reported and decides nothing."""
    runs: dict[str, Any] = {}
    components: dict[str, dict[str, Any]] = {}
    for benchmark in H2C_BENCHMARKS:
        run_dir = run_dirs.get(benchmark)
        if run_dir is None:
            components[benchmark] = {"status": NOT_PROVIDED}
            continue
        run = runs[f"h2c-{benchmark}"] = load_run(run_dir, ("events.jsonl", "histories.jsonl"),
                                                  scope)
        reason = _incomplete([run])
        if reason:
            components[benchmark] = {**_not_tested(reason), "run": run["run_id"]}
            continue
        events = read_jsonl(Path(run["path"]) / "events.jsonl")
        histories = read_jsonl(Path(run["path"]) / "histories.jsonl")
        rows, counts = paired.h2c_events(events, histories, benchmark)
        if not counts:
            raise PopulationError(f"{run['path']}: no history of {benchmark}")
        short = _short(_observed(rows), _expected(f"H2c/{benchmark}", scope))
        if short:
            components[benchmark] = {**_not_tested(short), "run": run["run_id"]}
            continue
        entry: dict[str, Any] = {
            "status": ANALYSED, **_observed(rows), "run": run["run_id"],
            "threshold": paired.H2C_THRESHOLD, "population": rows.detail,
            "history_ids_sha256": hashlib.sha256(
                "\n".join(sorted(counts)).encode("utf-8")).hexdigest(),
            "bootstrap": _share(counts)}
        _, without = paired.h2c_events(events, histories, benchmark,
                                       without_family=H2C_WITHOUT_FAMILY)
        entry["without_count_family"] = {"bootstrap": _share(without),
                                         "answer_stale_events": sum(c[1] for c in
                                                                    without.values())}
        if benchmark == "longmemeval-s":
            entry["mixed_model"] = mixed_model.mixed_model_test(rows.d, rows.cluster)
            if entry["mixed_model"]["available"]:
                entry["mixed_model"]["share"] = entry["mixed_model"]["mu"] + paired.H2C_THRESHOLD
            _decide(entry, "H2c", paired.H2C_THRESHOLD)
        else:
            entry["verdict"] = rules.point_outcome(entry["bootstrap"]["value"],
                                                   paired.H2C_THRESHOLD)
            entry["note"] = ("8 clusters: read from the point estimate; the interval is "
                             "reported and is not a test; no mixed-model test")
        components[benchmark] = entry
    return _hypothesis(components), runs


def _share(counts: Mapping[str, tuple[int, int]]) -> dict[str, Any]:
    """Pooled share of the C2, C3, C4 events with its interval over histories."""
    return bootstrap.ratio_interval({h: float(c[0]) for h, c in counts.items()},
                                    {h: float(c[1]) for h, c in counts.items()},
                                    {h: h for h in counts})


def analyse_h1(hypothesis: str, pairs: Mapping[str, Sequence[Path] | None], scope: str
               ) -> tuple[dict[str, Any], dict[str, Any]]:
    """H1a or H1b per model setting; `pairs`: setting -> (score run of GRACE, score run of the
    comparator). No verdict over the settings."""
    runs: dict[str, Any] = {}
    settings: dict[str, dict[str, Any]] = {}
    names = ENGINES[hypothesis]
    for setting in sorted(SETTINGS):
        pair = pairs.get(setting)
        if pair is None:
            settings[setting] = {"status": NOT_PROVIDED}
            continue
        loaded = [load_score_run(run_dir, scope, engine, setting)
                  for run_dir, engine in zip(pair, names, strict=True)]
        for run, role in zip(loaded, ("grace", "comparator"), strict=True):
            runs[f"{hypothesis.lower()}-{setting}-{role}"] = run
        ids = [run["run_id"] for run in loaded]
        reason = _incomplete(loaded)
        if reason:
            settings[setting] = {**_not_tested(reason), "runs": ids}
            continue
        values = [paired.read_values(read_jsonl(Path(run["path"]) / "scores.jsonl"), hypothesis)
                  for run in loaded]
        rows = paired.read_rows(values[0], values[1], names)
        short = _short(_observed(rows), _expected(hypothesis, scope))
        if short:
            settings[setting] = {**_not_tested(short), "runs": ids}
            continue
        entry = {**_estimates(rows), "runs": ids, "contrast": " - ".join(names),
                 "mean": rows.detail["mean"]}
        if hypothesis == "H1a":
            _h1a(entry, rows)
        elif setting == "b":
            _decide(entry, hypothesis)
        else:
            entry["note"] = ("descriptive: no direction is predicted in setting (a); no verdict "
                             "and no statement of agreement; an interval that contains 0 is not "
                             "read as evidence of equivalence")
        settings[setting] = entry
    return {"settings": settings,
            "note": "one result per model setting; the settings are not combined"}, runs


def _conversations(rows: Rows) -> dict[str, list[tuple[float, float]]]:
    by: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for c, pair in zip(rows.cluster, rows.detail["values"], strict=True):
        by[c].append(pair)
    return by


def _h1a(entry: dict[str, Any], rows: Rows) -> None:
    """The stricter rule of H1a, and the sensitivity version without conv-30."""
    differences = rules.conversation_differences(_conversations(rows))
    entry["conversation_differences"] = differences
    entry["co_requirement"] = rules.co_requirement(differences)
    entry["verdict"] = rules.h1a_verdict(entry["bootstrap"]["ci95"], entry["co_requirement"])
    entry["agreement"] = rules.agreement(entry["verdict"], entry["mixed_model"],
                                         DIRECTION["H1a"])
    if H1A_EXCLUDED_CONVERSATION not in rows.clusters:
        entry["without_conv_30"] = {
            "status": f"not applicable: {H1A_EXCLUDED_CONVERSATION} is not among the "
                      "conversations of the runs"}
        return
    rest = paired.without_cluster(rows, H1A_EXCLUDED_CONVERSATION)
    sensitivity = _estimates(rest)
    kept = {c: v for c, v in differences.items() if c != H1A_EXCLUDED_CONVERSATION}
    sensitivity["co_requirement"] = rules.co_requirement(kept)
    sensitivity["outcome_of_the_rule"] = rules.h1a_verdict(sensitivity["bootstrap"]["ci95"],
                                                           sensitivity["co_requirement"])
    sensitivity["note"] = ("sensitivity analysis: the version on all conversations decides; "
                           "no statement of agreement is made for this version")
    entry["without_conv_30"] = sensitivity


# ---------------------------------------------------------------------------------------------
# Everything, and the table


def analyse(inputs: Mapping[str, Any], scope: str) -> dict[str, Any]:
    """All hypotheses. `inputs`: `h2a_gold`, `h2_extracted`, `h2c_longmemeval`, `h2c_locomo`
    (a run directory or None each), `h1a` and `h1b` (setting -> two score run directories)."""
    software = mixed_model.check_software()
    h2a, h2b, runs = analyse_h2(inputs.get("h2a_gold"), inputs.get("h2_extracted"), scope)
    h2c, more = analyse_h2c({"longmemeval-s": inputs.get("h2c_longmemeval"),
                             "locomo": inputs.get("h2c_locomo")}, scope)
    runs.update(more)
    hypotheses = {"H2a": h2a, "H2b": h2b, "H2c": h2c}
    for name in ("H1a", "H1b"):
        hypotheses[name], more = analyse_h1(name, inputs.get(name.lower()) or {}, scope)
        runs.update(more)
    return {"protocol": "docs/research/preregistration.md, sections 2 and 7",
            "scope": scope,
            "label": ("registered analysis of the formal runs" if scope == "registered" else
                      "development runs: reproduces the development table of section 7; "
                      "not a registered result"),
            "constants": constants(), "software": software, "runs": runs,
            "hypotheses": hypotheses, "table": table_rows(hypotheses)}


def _row(label: str, entry: Mapping[str, Any], *, offset: float = 0.0) -> dict[str, Any]:
    row: dict[str, Any] = {"analysis": label, "status": entry["status"],
                           "verdict": entry.get("verdict") or entry.get("outcome_of_the_rule"),
                           "reason": entry.get("reason")}
    if entry["status"] != ANALYSED:
        return row
    test = entry.get("mixed_model")
    row.update({"rows": entry["rows"], "clusters": entry["clusters"],
                "value": entry["bootstrap"]["value"], "ci95": entry["bootstrap"]["ci95"],
                "agreement": (entry.get("agreement") or {}).get("status")})
    if test is None:
        row["test"] = "none"
    elif not test["available"]:
        row["test"] = f"not available: {test['reason']}"
    else:
        row["test"] = "available"
        row.update({"mu": test["mu"] + offset, "se": test["se"], "tau2": test["tau2"],
                    "z": test["z"], "p": test["p"], "at_upper_bound": test["at_upper_bound"]})
    return row


def table_rows(hypotheses: Mapping[str, Any]) -> list[dict[str, Any]]:
    out = []
    labels = {"gold": "H2a, gold graphs", "extracted": "H2a, extracted graphs"}
    for key, entry in hypotheses["H2a"]["components"].items():
        out.append(_row(labels[key], entry))
    for key, entry in hypotheses["H2b"]["components"].items():
        out.append(_row(f"H2b, against {key}", entry))
    for setting in ("b", "a"):
        out.append(_row(f"H1b, setting ({setting})", hypotheses["H1b"]["settings"][setting]))
    for key, entry in hypotheses["H2c"]["components"].items():
        out.append(_row(f"H2c, {H2C_BENCHMARKS[key]}, share", entry,
                        offset=paired.H2C_THRESHOLD))
    for setting in ("a", "b"):
        entry = hypotheses["H1a"]["settings"][setting]
        out.append(_row(f"H1a, setting ({setting})", entry))
        if entry.get("without_conv_30", {}).get("status") == ANALYSED:
            out.append(_row(f"H1a, setting ({setting}), without conv-30 (sensitivity)",
                            entry["without_conv_30"]))
    return [row for row in out if row["status"] != NOT_PROVIDED]


def render_table(result: Mapping[str, Any]) -> str:
    """The table as Markdown. Numbers are printed with more digits than the protocol's
    development table; the JSON result holds them in full."""
    lines = [f"Registered hypothesis analysis ({result['label']}).", "",
             "| Analysis | Rows; clusters | Bootstrap: ratio of sums [95%] | Estimate of mu | "
             "Standard error | tau2 | z | p | Interval rule | Test |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for row in result["table"]:
        if row["status"] != ANALYSED:
            lines.append(f"| {row['analysis']} | | | | | | | | {row['status']}: "
                         f"{row['reason']} | |")
            continue
        low, high = row["ci95"]
        cells = [row["analysis"], f"{row['rows']:,}; {row['clusters']}",
                 f"{row['value']:+.4f} [{low:+.4f}, {high:+.4f}]"]
        if row["test"] == "available":
            cells += [f"{row['mu']:+.4f}", f"{row['se']:.5f}", f"{row['tau2']:.6f}",
                      f"{row['z']:.2f}", f"{row['p']:.3g}"]
        else:
            cells += [row["test"], "", "", "", ""]
        cells += [row["verdict"] or "no verdict (descriptive)", row["agreement"] or ""]
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "Verdicts of the hypotheses:"]
    for name in ("H2a", "H2b", "H2c"):
        lines.append(f"- {name}: {result['hypotheses'][name]['verdict']}")
    for name in ("H1a", "H1b"):
        for setting, entry in sorted(result["hypotheses"][name]["settings"].items()):
            verdict = entry.get("verdict") or ("no verdict (descriptive)"
                                               if entry["status"] == ANALYSED
                                               else entry["status"])
            lines.append(f"- {name}, setting ({setting}): {verdict}")
    lines.append("")
    lines.append("H2c: mu is printed as the share (estimate + 0.5). The interval rule decides; "
                 "the test decides nothing.")
    return "\n".join(lines) + "\n"
