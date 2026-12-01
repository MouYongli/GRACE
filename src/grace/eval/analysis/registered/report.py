"""The registered analysis of each hypothesis from run directories, and its table.

For every analysis: the paired rows (`rows`), the registered interval (`bootstrap`), the
mixed-model test (`mixed_model`), the verdict of the interval rule and the statement of
agreement between the two (`rules`), and the sensitivity analyses (`sensitivity`). What the
protocol fixes per hypothesis (sections 2, 6, 7, 10), quoted where the code applies it:

- H2a: `claim_pattern` minus `predicate_level`, on gold and on extracted graphs; "H2a holds only
  if it holds on gold and on extracted graphs". Alongside: "`claim_pattern_filters` minus
  `predicate_level` is reported alongside". "Results per density are reported as strata."
- H2b: `claim_pattern` minus each repaired citation-based strategy; "H2b only if it holds
  against both citation-based strategies". "Answer and citation staleness are also reported
  separately."
- Soundness (H2a, H2b): "The six strategies that cannot miss by construction [...] must show no
  miss against re-query. A miss is a bug; it is explained and reported before the hypothesis
  results." In registered scope a miss blocks the H2a and H2b results of that run.
- Controlled sequences, audit (section 6): "every registered test on the controlled sequences
  (H2a, H2b and H1b) is repeated without the union of the families that the agent audit flags
  and the families that the human review flags [...], and both versions are reported. The
  analysis on all 15 families remains the registered one." The flagged families are an input.
- H2c: the share of answer-stale events of types C2, C3, C4 against one half. LongMemEval-S:
  interval and test, on "exactly the 277 held-out histories of the three main-text strata. If
  E019 ingests histories of other strata, their share is reported separately and is never
  pooled into the tested share." LoCoMo: "with 8 clusters the LoCoMo interval is reported and
  not used as a test"; the point estimate decides. "The share over all six families decides
  H2c; the share without the count family is reported next to it". "As a sensitivity analysis,
  histories that share at least one session ID are joined into one cluster (transitively) and
  the bootstrap resamples these clusters."
- H1a: "it is evaluated in each of the two model settings and gets one verdict per setting and
  no overall verdict"; "supported, in a model setting, only when the 95% paired
  cluster-bootstrap interval lies entirely above 0 and every one of the 8 held-out
  conversations shows a positive difference. [...] A difference of exactly 0 is not positive."
  Alongside: "blind-judge accuracy is reported alongside", "the standalone slot table
  (`configs/engines/slot-table.yaml`) is reported alongside". Section 6: "results are reported
  on all 1,232 held-out questions and again without the audited ones" (the audited question IDs
  are an input).
- LoCoMo without conv-30 (section 10): "every LoCoMo held-out result that enters a registered
  analysis is reported twice: on all 8 held-out conversations, which is the registered version
  and the one that decides, and on the 7 conversations without conv-30 (1,151 questions of
  categories 1 to 4 [...]), as a sensitivity analysis fixed now. This covers H1a (interval, the
  all-conversations condition read as all 7, and the mixed-model test), the LoCoMo share of
  H2c".
- H1b: a verdict in setting (b); setting (a): "no direction is predicted; the difference and its
  interval are reported, and an interval that contains 0 is not read as evidence of
  equivalence".
- Not tested (section 7): "A hypothesis whose run cannot be completed on all clusters is
  reported as \"not tested\"; it is not analysed on the clusters that did complete." Applied
  per analysis: a run that is not completed, a registered cluster, history or read that is
  missing, or two completed runs whose reads do not pair. A run with a cluster that is not
  registered is an error.

`scope="registered"` checks every population by identity against the registered lists (the
caller passes them: the LoCoMo held-out conversations, the held-out scenario families, the list
of the 277 LongMemEval-S histories), requires the split `held-out`, the expected benchmark,
clean code in every input run, and upstream system runs that record the registered engine,
budget and model. `scope="development"` is for the development runs behind the table of
section 7: only the split `dev` is accepted, no registered population is applied, and the
result is labelled as development.

Only files of run directories are read here (structure.md): `run.json` and the record files of
each run, and `run.json` and `resolved-config.yaml` of the runs a score run names as upstream.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from functools import partial
from pathlib import Path
from typing import Any

import yaml

from grace.eval.analysis.metrics.ablation_a import read_jsonl
from grace.eval.analysis.registered import bootstrap, mixed_model, rules, sensitivity
from grace.eval.analysis.registered import rows as paired
from grace.eval.analysis.registered.rows import Rows

SCOPES = ("registered", "development")
SPLIT = {"registered": "held-out", "development": "dev"}
DIRECTION = {"H2a": -1, "H2b": -1, "H2c": 1, "H1a": 1, "H1b": 1}
H2A_STRATEGIES = ("claim_pattern", "predicate_level")
H2A_ALONGSIDE = ("claim_pattern_filters", "predicate_level")
H2B_STRATEGY = "claim_pattern"
H2B_COMPARATORS = {"used_claims": "used_claims@repaired",
                   "used_claims_patterns": "used_claims_patterns@repaired"}
H2C_BENCHMARKS = {"longmemeval-s": "LongMemEval-S", "locomo": "LoCoMo"}
H2C_WITHOUT_FAMILY = "count"
CHANGE_SEQ = "change-seq"
ENGINES = {"H1a": ("configs/engines/grace.yaml", "configs/engines/grace-slots.yaml"),
           "H1b": ("configs/engines/grace.yaml", "configs/engines/rrf.yaml")}
H1A_STANDALONE = "configs/engines/slot-table.yaml"
BENCHMARK = {"H1a": "locomo", "H1b": CHANGE_SEQ}
SETTINGS = {"a": "configs/models/qwen3-32b.yaml", "b": "configs/models/qwen3-8b.yaml"}
BUDGET_TOKENS = 1024
EXCLUDED_CONVERSATION = "conv-30"
# Registered sizes (protocol sections 2, 6 and 10).
H2_SEQUENCES = 525
H1A_READS = 1232
H1A_READS_WITHOUT_CONV_30 = 1151
H1B_DENSITY, H1B_SEQUENCES_PER_FAMILY = "10", 20
LONGMEMEVAL_HISTORIES = 277
SMALL_STRATUM = 100          # "A stratum with fewer than 100 reads is descriptive only"
ANALYSED = "analysed"
SENSITIVITY_NOTE = "sensitivity analysis: the registered version decides"


class PopulationError(ValueError):
    """An input is not the registered population, or not of the scope asked for."""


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
                        "upper_end_margin_log10": mixed_model.UPPER_END_MARGIN,
                        "alpha": mixed_model.ALPHA,
                        "numpy": mixed_model.NUMPY_VERSION, "scipy": mixed_model.SCIPY_VERSION},
        "direction": DIRECTION, "h2a_strategies": list(H2A_STRATEGIES),
        "h2a_alongside": list(H2A_ALONGSIDE), "sound_strategies": list(paired.SOUND_STRATEGIES),
        "h2b_strategy": H2B_STRATEGY, "h2b_comparators": H2B_COMPARATORS,
        "h2c": {"types": list(paired.H2C_TYPES), "threshold": paired.H2C_THRESHOLD,
                "without_family": H2C_WITHOUT_FAMILY,
                "longmemeval_histories": LONGMEMEVAL_HISTORIES},
        "h1a": {"metric": paired.H1A_METRIC, "engines": list(ENGINES["H1a"]),
                "standalone": H1A_STANDALONE, "reads": H1A_READS,
                "excluded_conversation_sensitivity": EXCLUDED_CONVERSATION,
                "reads_without_excluded_conversation": H1A_READS_WITHOUT_CONV_30},
        "h1b": {"metric": "set-match", "engines": list(ENGINES["H1b"]),
                "question_types": list(paired.H1B_QUESTION_TYPES), "density": H1B_DENSITY,
                "sequences_per_family": H1B_SEQUENCES_PER_FAMILY},
        "h2_sequences": H2_SEQUENCES, "budget_tokens": BUDGET_TOKENS,
        "model_settings": SETTINGS, "split": SPLIT,
    }


# ---------------------------------------------------------------------------------------------
# Run directories


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _run_json(run_dir: Path) -> dict[str, Any]:
    run_json = Path(run_dir) / "run.json"
    if not run_json.is_file():
        raise FileNotFoundError(f"{run_dir}: not a run directory (no run.json)")
    return json.loads(run_json.read_text(encoding="utf-8"))


def load_run(run_dir: Path, files: Sequence[str], scope: str, benchmark: str) -> dict[str, Any]:
    """`run.json` of a run directory and the checksums of the record files that will be read.
    Fails before any record is read unless every data entry of the run names the split of the
    scope (`held-out` or `dev`) and the benchmark of the input; in registered scope also when
    the run's code was dirty."""
    if scope not in SCOPES:
        raise ValueError(f"scope must be one of {SCOPES}")
    run_dir = Path(run_dir).resolve()
    data = _run_json(run_dir)
    entries = data.get("data") or []
    if not entries:
        raise PopulationError(f"{run_dir}: run.json names no data")
    for entry in entries:
        if "split" not in entry or "benchmark" not in entry:
            raise PopulationError(f"{run_dir}: a data entry of run.json has no split or no "
                                  "benchmark")
        if entry["split"] != SPLIT[scope]:
            raise PopulationError(f"{run_dir}: scope {scope} accepts only the split "
                                  f"{SPLIT[scope]!r}; this run names {entry['split']!r}")
        if entry["benchmark"] != benchmark:
            raise PopulationError(f"{run_dir}: this input takes a run on {benchmark!r}; this "
                                  f"run names {entry['benchmark']!r}")
    if scope == "registered" and data.get("code_dirty") is not False:
        raise PopulationError(f"{run_dir}: code_dirty is {data.get('code_dirty')!r}; a "
                              "registered analysis takes only runs of committed code")
    info = {"path": run_dir.as_posix(), "run_json_sha256": _sha256(run_dir / "run.json"),
            **{k: data.get(k) for k in ("run_id", "experiment", "stage", "status", "code_sha",
                                        "code_dirty", "config_path", "config_sha256")},
            "data": [{k: d.get(k) for k in ("benchmark", "version", "split", "manifest_sha256")}
                     for d in entries],
            "upstream": [{"run_id": u.get("run_id"), "path": u.get("path")}
                         for u in data.get("upstream") or []],
            "files": {}}
    if info["status"] == "completed":
        for name in files:
            if not (run_dir / name).is_file():
                raise FileNotFoundError(f"{run_dir}: completed run without {name}")
            info["files"][name] = _sha256(run_dir / name)
    return info


def load_score_run(run_dir: Path, scope: str, benchmark: str, engine: str, setting: str
                   ) -> dict[str, Any]:
    """A score run and what its upstream runs record about the system: engine config, memory
    budget and answering model (`engine_config`, `budget_tokens`, `model.model_config` of
    `resolved-config.yaml`). Every upstream is read. A recorded value that is not the registered
    one is an error. In registered scope every upstream must exist, be completed, be of
    committed code and have a `resolved-config.yaml`, and each of the three values must be
    recorded by at least one of them; in development scope what is missing is listed under
    `not_verified`."""
    info = load_run(run_dir, ("scores.jsonl",), scope, benchmark)
    strict = scope == "registered"
    expected = {"engine_config": engine, "budget_tokens": BUDGET_TOKENS,
                "model_config": SETTINGS[setting]}
    found: dict[str, Any] = {}
    if strict and not info["upstream"]:
        raise PopulationError(f"{info['path']}: the score run names no upstream run")
    for upstream in info["upstream"]:
        path = Path(upstream["path"]) if upstream.get("path") else None
        resolved = path / "resolved-config.yaml" if path else None
        if resolved is None or not resolved.is_file():
            if strict:
                raise PopulationError(f"{info['path']}: upstream {upstream.get('run_id')} has "
                                      "no resolved-config.yaml")
            continue
        if strict:
            up = _run_json(path)
            if up.get("status") != "completed" or up.get("code_dirty") is not False:
                raise PopulationError(f"{info['path']}: upstream {up.get('run_id')} is "
                                      f"{up.get('status')!r} with code_dirty "
                                      f"{up.get('code_dirty')!r}")
        config = yaml.safe_load(resolved.read_text(encoding="utf-8")) or {}
        model = config.get("model")
        recorded = {"engine_config": config.get("engine_config"),
                    "budget_tokens": config.get("budget_tokens"),
                    "model_config": model.get("model_config") if isinstance(model, dict) else None}
        for key, value in recorded.items():
            if value is None:
                continue
            if value != expected[key]:
                raise PopulationError(f"{info['path']}: upstream {upstream.get('run_id')} "
                                      f"records {key} = {value!r}; registered for this input: "
                                      f"{expected[key]!r}")
            found[key] = value
    missing = sorted(set(expected) - set(found))
    if strict and missing:
        raise PopulationError(f"{info['path']}: no upstream run records {missing}")
    info["system"] = {**{k: found.get(k) for k in expected}, "expected": expected,
                      "not_verified": missing}
    return info


def _incomplete(runs: Sequence[Mapping[str, Any]]) -> str | None:
    for run in runs:
        if run["status"] != "completed":
            return f"run {run['run_id']} is {run['status']!r}, not completed"
    return None


def _missing(observed: Iterable[str], expected: Iterable[str] | None, what: str) -> str | None:
    """Reason for "not tested" when a registered member is missing; an error when the run holds
    a member that is not registered. `expected` None: nothing is registered (development)."""
    if expected is None:
        return None
    seen, want = set(observed), set(expected)
    if seen - want:
        raise PopulationError(f"{len(seen - want)} {what} that are not registered, for example "
                              f"{sorted(seen - want)[:3]}")
    if want - seen:
        return (f"incomplete: {len(want - seen)} of {len(want)} registered {what} missing "
                f"({', '.join(sorted(want - seen)[:5])}{', ...' if len(want - seen) > 5 else ''})")
    return None


def _count(observed: int, expected: int | None, what: str) -> str | None:
    if expected is None or observed == expected:
        return None
    if observed > expected:
        raise PopulationError(f"{observed} {what} where {expected} are registered")
    return f"incomplete: {observed} of {expected} registered {what}"


# ---------------------------------------------------------------------------------------------
# One analysis


def _units(rows: Rows) -> tuple[dict[str, float], dict[str, float], dict[str, str]]:
    return bootstrap.row_units(rows.keys, rows.d, rows.cluster, rows.clusters)


def _measure(units: tuple[Mapping[str, float], Mapping[str, float], Mapping[str, str]],
             test_rows: Rows | None = None, *, threshold: float = 0.0, full: bool = True
             ) -> dict[str, Any]:
    """The registered interval of a ratio of sums over all clusters of the population (a
    cluster without rows is resampled and adds 0 to both sums), the mixed-model test on
    `test_rows`, and with `full` the per-cluster values and the sensitivity analyses."""
    num, den, clusters = units
    per_cluster = sensitivity.per_cluster(num, den, clusters)
    out: dict[str, Any] = {
        "status": ANALYSED, "rows": sum(c["rows"] for c in per_cluster.values()),
        "clusters": len(per_cluster),
        "clusters_without_rows": sorted(c for c, v in per_cluster.items() if not v["rows"])}
    if not out["rows"]:
        return {**out, "status": "no row"}
    out["bootstrap"] = bootstrap.ratio_interval(num, den, clusters)
    if test_rows is not None:
        out["mixed_model"] = mixed_model.mixed_model_test(test_rows.d, test_rows.cluster)
        out["mixed_model_clusters"] = out["mixed_model"]["clusters"]
    if full:
        out["per_cluster"] = per_cluster
        out["sensitivity"] = {
            "leave_one_cluster_out": sensitivity.leave_one_cluster_out(num, den, clusters),
            "macro_mean_of_cluster_means": sensitivity.macro_mean(per_cluster),
            "sign_test_over_clusters": sensitivity.sign_test(per_cluster, threshold)}
    return out


def _not_tested(reason: str) -> dict[str, Any]:
    return {"status": rules.NOT_TESTED, "verdict": rules.NOT_TESTED, "reason": reason}


def _guard(analysis: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """Two completed runs whose rows do not pair: "not tested", nothing dropped or imputed."""
    try:
        return analysis()
    except paired.UnpairedError as error:
        return _not_tested(error.summary)


def _decide(entry: dict[str, Any], hypothesis: str, threshold: float = 0.0) -> dict[str, Any]:
    entry["verdict"] = rules.interval_verdict(entry["bootstrap"]["ci95"], DIRECTION[hypothesis],
                                              threshold)
    entry["agreement"] = rules.agreement(entry["verdict"], entry["mixed_model"],
                                         DIRECTION[hypothesis])
    return entry


def _repeat(rows: Rows, hypothesis: str | None) -> dict[str, Any]:
    """A registered test repeated on a subset, as a sensitivity analysis: interval, test, and
    the outcome the interval rule would give (no verdict, no statement of agreement)."""
    entry = _measure(_units(rows), rows, full=False)
    if hypothesis is not None and entry["status"] == ANALYSED:
        entry["outcome_of_the_rule"] = rules.interval_verdict(entry["bootstrap"]["ci95"],
                                                              DIRECTION[hypothesis])
    entry["note"] = SENSITIVITY_NOTE
    return entry


def _strata(rows: Rows, label: str) -> dict[str, Any]:
    """Each value of a row label as a stratum: counts and an interval, no test and no claim."""
    values = rows.labels[label]
    out = {}
    for value in sorted({str(v) for v in values}):
        entry = _measure(_units(rows.subset(lambda i, v=value: str(values[i]) == v)), full=False)
        entry["descriptive_only"] = entry["rows"] < SMALL_STRATUM
        out[value] = entry
    return out


def _without_families(rows: Rows, excluded: Sequence[str] | None, hypothesis: str | None
                      ) -> dict[str, Any] | None:
    if excluded is None:
        return None
    unknown = sorted(set(excluded) - rows.clusters)
    if unknown:
        raise PopulationError(f"flagged families that are not in the run: {unknown}")
    return {"excluded_families": sorted(excluded),
            **_repeat(rows.without_clusters(excluded), hypothesis)}


def _hypothesis(components: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    verdicts = {name: c.get("verdict", c["status"]) for name, c in components.items()}
    return {**rules.combine(verdicts), "components": dict(components)}


# ---------------------------------------------------------------------------------------------
# H2a and H2b


def analyse_h2(gold: Path | None, extracted: Path | None, scope: str,
               families: Sequence[str] | None = None,
               excluded_families: Sequence[str] | None = None
               ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """H2a (gold and extracted graphs) and H2b (extracted graphs). Returns the two hypothesis
    entries and the run records. `families`: the registered scenario families (registered
    scope); `excluded_families`: the families flagged by the audit, for the repeated tests."""
    runs: dict[str, Any] = {}
    h2a: dict[str, dict[str, Any]] = {"gold": {"status": rules.NOT_PROVIDED},
                                      "extracted": {"status": rules.NOT_PROVIDED}}
    h2b: dict[str, dict[str, Any]] = {name: {"status": rules.NOT_PROVIDED}
                                      for name in H2B_COMPARATORS}
    for name, run_dir in (("gold", gold), ("extracted", extracted)):
        if run_dir is None:
            continue
        is_extracted = name == "extracted"
        run = runs[f"h2-{name}"] = load_run(run_dir, ("instances.jsonl",), scope, CHANGE_SEQ)
        targets = [("H2a", h2a, name, H2A_STRATEGIES)] + (
            [("H2b", h2b, c, (H2B_STRATEGY, arm)) for c, arm in H2B_COMPARATORS.items()]
            if is_extracted else [])
        reason = _incomplete([run])
        blocked = None
        if not reason:
            instances = read_jsonl(Path(run["path"]) / "instances.jsonl")
            paired.check_kind(instances, extracted=is_extracted)
            misses = paired.soundness(instances, extracted=is_extracted)
            run["soundness"] = {"misses_against_requery": misses,
                                "ok": not any(misses.values())}
            if scope == "registered" and any(misses.values()):
                blocked = {"status": rules.BLOCKED, "verdict": rules.BLOCKED,
                           "reason": "strategies that cannot miss by construction show misses "
                                     f"against re-query: {misses}; a miss is a bug, to be "
                                     "explained before any number is read"}
        for hypothesis, entries, key, (first, second) in targets:
            if reason or blocked:
                entries[key] = dict(blocked or _not_tested(reason))
            else:
                entries[key] = _guard(partial(
                    _h2_component, hypothesis, instances, first, second, is_extracted, scope,
                    families, excluded_families))
            entries[key]["run"] = run["run_id"]
    return _hypothesis(h2a), _hypothesis(h2b), runs


def _h2_component(hypothesis: str, instances: Sequence[Mapping[str, Any]], first: str,
                  second: str, extracted: bool, scope: str, families: Sequence[str] | None,
                  excluded: Sequence[str] | None) -> dict[str, Any]:
    if hypothesis == "H2a":
        rows = paired.h2a_rows(instances, first, second, extracted=extracted)
    else:
        rows = paired.h2b_rows(instances, first, second)
    registered = scope == "registered"
    short = (_missing(rows.clusters, families, "scenario families")
             or _count(len(rows.histories), H2_SEQUENCES if registered else None, "sequences"))
    if short:
        return _not_tested(short)
    if registered and None in rows.labels["density"]:
        raise PopulationError("a sequence ID is not of the generator's form "
                              "<family>-rho<density>-L<length>-<index>")
    entry = _decide({**_measure(_units(rows), rows), "contrast": f"{first} - {second}",
                     "population": rows.detail}, hypothesis)
    entry["strata"] = {"revision_density": _strata(rows, "density")}
    if hypothesis == "H2b":
        entry["strata"]["staleness_by_event_log"] = _strata(rows, "staleness")
    else:
        entry["alongside"] = {" - ".join(H2A_ALONGSIDE): _guard(
            lambda: _alongside(paired.h2a_rows(instances, *H2A_ALONGSIDE, extracted=extracted)))}
    repeated = _without_families(rows, excluded, hypothesis)
    if repeated is not None:
        entry["without_flagged_families"] = repeated
    return entry


def _alongside(rows: Rows) -> dict[str, Any]:
    return {**_measure(_units(rows), full=False), "population": rows.detail,
            "note": "reported alongside: an interval, no verdict"}


# ---------------------------------------------------------------------------------------------
# H2c


def _share_units(counts: Mapping[str, tuple[int, int]],
                 cluster_of: Mapping[str, str] | None = None
                 ) -> tuple[dict[str, float], dict[str, float], dict[str, str]]:
    """Pooled share of the C2, C3, C4 events: one unit per history, clusters = histories unless
    `cluster_of` joins them."""
    names = sorted(counts)
    return ({h: float(counts[h][0]) for h in names}, {h: float(counts[h][1]) for h in names},
            {h: (cluster_of[h] if cluster_of else h) for h in names})


def _share(events: Sequence[Mapping[str, Any]], histories: Iterable[str], benchmark: str, *,
           full: bool = False) -> dict[str, Any]:
    """Share and interval, and the share without the count family, with no test."""
    names = list(histories)
    rows, counts = paired.h2c_events(events, names, benchmark)
    _, without = paired.h2c_events(events, names, benchmark, without_family=H2C_WITHOUT_FAMILY)
    return {**_measure(_share_units(counts), threshold=paired.H2C_THRESHOLD, full=full),
            "population": rows.detail,
            "without_count_family": _measure(_share_units(without), full=False)}


def analyse_h2c(run_dirs: Mapping[str, Path | None], scope: str,
                conversations: Sequence[str] | None = None,
                longmemeval_histories: Sequence[str] | None = None
                ) -> tuple[dict[str, Any], dict[str, Any]]:
    """H2c per benchmark. `conversations`: the registered LoCoMo conversations (registered
    scope). `longmemeval_histories`: the histories of the tested share; required in registered
    scope, where it must list 277; without it (development) every history of the run is
    tested."""
    registered = scope == "registered"
    runs: dict[str, Any] = {}
    components: dict[str, dict[str, Any]] = {}
    for benchmark in H2C_BENCHMARKS:
        run_dir = run_dirs.get(benchmark)
        if run_dir is None:
            components[benchmark] = {"status": rules.NOT_PROVIDED}
            continue
        run = runs[f"h2c-{benchmark}"] = load_run(run_dir, ("events.jsonl", "histories.jsonl"),
                                                  scope, benchmark)
        reason = _incomplete([run])
        if reason:
            components[benchmark] = {**_not_tested(reason), "run": run["run_id"]}
            continue
        events = read_jsonl(Path(run["path"]) / "events.jsonl")
        records = paired.h2c_histories(read_jsonl(Path(run["path"]) / "histories.jsonl"),
                                       benchmark)
        if not records:
            raise PopulationError(f"{run['path']}: no history of {benchmark}")
        if benchmark == "longmemeval-s":
            entry = _h2c_longmemeval(events, records, registered, longmemeval_histories)
        else:
            entry = _h2c_locomo(events, records, conversations)
        components[benchmark] = {**entry, "run": run["run_id"]}
    return _hypothesis(components), runs


def _h2c_longmemeval(events: Sequence[Mapping[str, Any]],
                     records: Mapping[str, Mapping[str, Any]], registered: bool,
                     listed: Sequence[str] | None) -> dict[str, Any]:
    benchmark = "longmemeval-s"
    if listed is None:
        if registered:
            raise PopulationError("the registered H2c analysis needs the list of the 277 "
                                  "LongMemEval-S histories of the three main-text strata")
        tested = sorted(records)
    else:
        tested = sorted(set(listed))
        if len(tested) != len(listed):
            raise PopulationError("the list of LongMemEval-S histories repeats an ID")
        if registered and len(tested) != LONGMEMEVAL_HISTORIES:
            raise PopulationError(f"the list of LongMemEval-S histories has {len(tested)} IDs; "
                                  f"{LONGMEMEVAL_HISTORIES} are registered")
        absent = sorted(set(tested) - set(records))
        if absent:
            return _not_tested(f"incomplete: {len(absent)} of {len(tested)} listed histories "
                               f"missing ({', '.join(absent[:5])}"
                               f"{', ...' if len(absent) > 5 else ''})")
    rows, counts = paired.h2c_events(events, tested, benchmark)
    if not rows.keys:
        raise PopulationError("no answer-stale event in the tested LongMemEval-S histories")
    entry = _decide({**_measure(_share_units(counts), rows, threshold=paired.H2C_THRESHOLD),
                     "threshold": paired.H2C_THRESHOLD, "population": rows.detail,
                     "history_ids_sha256": hashlib.sha256(
                         "\n".join(tested).encode("utf-8")).hexdigest()},
                    "H2c", paired.H2C_THRESHOLD)
    if entry["mixed_model"]["available"]:
        entry["mixed_model"]["share"] = entry["mixed_model"]["mu"] + paired.H2C_THRESHOLD
    _, without = paired.h2c_events(events, tested, benchmark, without_family=H2C_WITHOUT_FAMILY)
    entry["without_count_family"] = _measure(_share_units(without), full=False)
    others = sorted(set(records) - set(tested))
    entry["other_strata"] = ({"histories": len(others), **_share(events, others, benchmark),
                              "note": "histories outside the tested list: reported separately, "
                                      "never pooled into the tested share"}
                             if others else {"histories": 0})
    joined = paired.session_clusters({h: records[h] for h in tested})
    if joined is None:
        entry["session_clusters"] = {
            "status": "not available: histories.jsonl carries no `session_ids` per history; "
                      "the clusters of histories that share a session cannot be formed from "
                      "the run files"}
    else:
        sizes = Counter(joined.values())
        entry["session_clusters"] = {
            **_measure(_share_units(counts, joined), full=False),
            "largest_cluster_histories": max(sizes.values()),
            "most_histories_in_one_cluster": max(sizes.values()) > len(tested) / 2,
            "note": SENSITIVITY_NOTE}
    return entry


def _h2c_locomo(events: Sequence[Mapping[str, Any]], records: Mapping[str, Mapping[str, Any]],
                conversations: Sequence[str] | None) -> dict[str, Any]:
    short = _missing(records, conversations, "conversations")
    if short:
        return _not_tested(short)
    names = sorted(records)
    entry = {**_share(events, names, "locomo", full=True), "threshold": paired.H2C_THRESHOLD}
    if entry["status"] != ANALYSED:
        raise PopulationError("no answer-stale event in the LoCoMo conversations")
    entry["verdict"] = rules.point_outcome(entry["bootstrap"]["value"], paired.H2C_THRESHOLD)
    entry["note"] = ("8 clusters: read from the point estimate; the interval is reported and "
                     "is not a test; no mixed-model test")
    if EXCLUDED_CONVERSATION in records:
        rest = _share(events, [h for h in names if h != EXCLUDED_CONVERSATION], "locomo")
        if rest["status"] == ANALYSED:
            rest["outcome_of_the_rule"] = rules.point_outcome(rest["bootstrap"]["value"],
                                                              paired.H2C_THRESHOLD)
        entry["without_conv_30"] = {**rest, "note": SENSITIVITY_NOTE}
    else:
        entry["without_conv_30"] = {"status": f"not applicable: {EXCLUDED_CONVERSATION} is not "
                                              "among the conversations of the run"}
    return entry


# ---------------------------------------------------------------------------------------------
# H1a and H1b


def analyse_h1(hypothesis: str, pairs: Mapping[str, Sequence[Path] | None], scope: str, *,
               clusters: Sequence[str] | None = None,
               excluded_families: Sequence[str] | None = None,
               standalone: Mapping[str, Path | None] | None = None,
               judge: Mapping[str, Sequence[Path] | None] | None = None,
               audited: Sequence[str] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """H1a or H1b per model setting; `pairs`: setting -> (score run of GRACE, score run of the
    comparator). No verdict over the settings. `clusters`: the registered conversations (H1a)
    or scenario families (H1b), in registered scope. H1b: `excluded_families` (audit). H1a:
    `standalone` (setting -> score run of the standalone slot table), `judge` (setting -> judge
    score runs of GRACE and of the comparator), `audited` (IDs of the audited questions: the
    part of a read ID before `@`)."""
    runs: dict[str, Any] = {}
    settings: dict[str, dict[str, Any]] = {}
    names = ENGINES[hypothesis]
    benchmark = BENCHMARK[hypothesis]
    for setting in sorted(SETTINGS):
        pair = pairs.get(setting)
        if pair is None:
            settings[setting] = {"status": rules.NOT_PROVIDED}
            continue
        loaded = [load_score_run(run_dir, scope, benchmark, engine, setting)
                  for run_dir, engine in zip(pair, names, strict=True)]
        for run, role in zip(loaded, ("grace", "comparator"), strict=True):
            runs[f"{hypothesis.lower()}-{setting}-{role}"] = run
        reason = _incomplete(loaded)
        if reason:
            settings[setting] = {**_not_tested(reason), "runs": [r["run_id"] for r in loaded]}
            continue
        extra: dict[str, dict[str, Any]] = {}
        if hypothesis == "H1a":
            for role, given, files in (("standalone", standalone, 1), ("judge", judge, 2)):
                more = (given or {}).get(setting)
                if more is None:
                    continue
                engines = (H1A_STANDALONE,) if files == 1 else names
                paths = (more,) if files == 1 else tuple(more)
                for i, (run_dir, engine) in enumerate(zip(paths, engines, strict=True)):
                    key = f"h1a-{setting}-{role}" + ("" if files == 1 else f"-{i + 1}")
                    extra[key] = runs[key] = load_score_run(run_dir, scope, benchmark, engine,
                                                            setting)
        settings[setting] = _guard(lambda s=setting, runs_=loaded, more=extra: _h1_setting(
            hypothesis, s, runs_, more, scope, clusters, excluded_families, audited))
        settings[setting]["runs"] = [r["run_id"] for r in loaded]
    out = {"settings": settings,
           "note": "one result per model setting; the settings are not combined"}
    if hypothesis == "H1a":
        out["label_note"] = rules.H1A_LABEL_NOTE
    return out, runs


def _scores(run: Mapping[str, Any]) -> list[dict[str, Any]]:
    return read_jsonl(Path(run["path"]) / "scores.jsonl")


def _h1_setting(hypothesis: str, setting: str, loaded: Sequence[Mapping[str, Any]],
                extra: Mapping[str, Mapping[str, Any]], scope: str,
                clusters: Sequence[str] | None, excluded: Sequence[str] | None,
                audited: Sequence[str] | None) -> dict[str, Any]:
    names = ENGINES[hypothesis]
    registered = scope == "registered"
    grace = paired.read_values(_scores(loaded[0]), hypothesis)
    rows = paired.read_rows(grace, paired.read_values(_scores(loaded[1]), hypothesis), names)
    if hypothesis == "H1a":
        short = (_missing(rows.histories, clusters, "conversations")
                 or _count(len(rows.keys), H1A_READS if registered else None, "reads"))
        if registered and not short:
            _check_end_of_history(rows)
    else:
        short = _missing(rows.clusters, clusters, "scenario families")
        if registered and not short:
            short = _check_h1b_sequences(rows)
    if short:
        return _not_tested(short)
    entry = {**_measure(_units(rows), rows), "contrast": " - ".join(names),
             "mean": rows.detail["mean"]}
    if hypothesis == "H1a":
        _h1a(entry, rows, registered, audited)
        for key, run in extra.items():
            role = key.split("-")[2]
            if role == "standalone":
                entry.setdefault("alongside", {})["standalone_slot_table"] = _guard(
                    lambda r=run: _alongside(paired.read_rows(
                        grace, paired.read_values(_scores(r), "H1a"),
                        (names[0], H1A_STANDALONE))))
        judges = [run for key, run in sorted(extra.items()) if "-judge-" in key]
        if judges:
            entry.setdefault("alongside", {})["blind_judge_accuracy"] = _guard(
                lambda: _judge(judges, names))
    elif setting == "b":
        _decide(entry, hypothesis)
    else:
        entry["note"] = ("descriptive: no direction is predicted in setting (a); no verdict "
                         "and no statement of agreement; an interval that contains 0 is not "
                         "read as evidence of equivalence")
    if hypothesis == "H1b":
        repeated = _without_families(rows, excluded, hypothesis if setting == "b" else None)
        if repeated is not None:
            entry["without_flagged_families"] = repeated
    return entry


def _check_end_of_history(rows: Rows) -> None:
    """Registered H1a reads are end-of-history reads of distinct questions: every read ID is
    `<question>@<version>`, each question occurs once, and all reads of a conversation are at
    one version."""
    versions: dict[str, set[str]] = defaultdict(set)
    questions = Counter()
    for key, conversation in zip(rows.keys, rows.cluster, strict=True):
        question, at, version = key.rpartition("@")
        if not at:
            raise PopulationError(f"read {key}: no read point (`@<version>`) in the read ID")
        versions[conversation].add(version)
        questions[question] += 1
    mixed = sorted(c for c, v in versions.items() if len(v) > 1)
    if mixed:
        raise PopulationError(f"reads at more than one version in {mixed}: not only "
                              "end-of-history reads")
    if any(n > 1 for n in questions.values()):
        raise PopulationError("a question is read more than once")


def _check_h1b_sequences(rows: Rows) -> str | None:
    """Registered H1b: per family exactly 20 sequences, all at revision density 10."""
    per_family: Counter = Counter()
    for history in rows.histories:
        match = paired.SEQUENCE_ID.match(history)
        if not match:
            raise PopulationError(f"sequence ID {history!r} is not of the generator's form")
        if match["density"] != H1B_DENSITY:
            raise PopulationError(f"sequence {history}: revision density {match['density']}; "
                                  f"H1b is registered on density {H1B_DENSITY}")
        per_family[match["family"]] += 1
    if set(per_family) != set(rows.clusters):
        raise PopulationError("the families of the sequence IDs are not the families of the "
                              "reads")
    for family in sorted(per_family):
        short = _count(per_family[family], H1B_SEQUENCES_PER_FAMILY,
                       f"sequences of {family}")
        if short:
            return short
    return None


def _pairs(rows: Rows) -> dict[str, list[tuple[float, float]]]:
    by: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for c, a, b in zip(rows.cluster, rows.labels["first"], rows.labels["second"], strict=True):
        by[c].append((a, b))
    return by


def _h1a_version(rows: Rows) -> dict[str, Any]:
    """Interval, co-requirement and test of H1a on a subset, with the outcome of the rule."""
    entry = _measure(_units(rows), rows, full=False)
    entry["co_requirement"] = rules.co_requirement(rules.conversation_differences(_pairs(rows)))
    if entry["status"] == ANALYSED:
        entry["outcome_of_the_rule"] = rules.h1a_verdict(entry["bootstrap"]["ci95"],
                                                         entry["co_requirement"])
    entry["note"] = SENSITIVITY_NOTE + "; no statement of agreement is made for this version"
    return entry


def _h1a(entry: dict[str, Any], rows: Rows, registered: bool, audited: Sequence[str] | None
         ) -> None:
    """The stricter rule of H1a, the version without conv-30 and the version without the
    audited questions."""
    differences = rules.conversation_differences(_pairs(rows))
    entry["conversation_differences"] = differences
    entry["co_requirement"] = rules.co_requirement(differences)
    entry["verdict"] = rules.h1a_verdict(entry["bootstrap"]["ci95"], entry["co_requirement"])
    entry["agreement"] = rules.agreement(entry["verdict"], entry["mixed_model"],
                                         DIRECTION["H1a"])
    if EXCLUDED_CONVERSATION in rows.clusters:
        rest = rows.without_clusters([EXCLUDED_CONVERSATION])
        if registered and len(rest.keys) != H1A_READS_WITHOUT_CONV_30:
            raise PopulationError(f"{len(rest.keys)} reads without {EXCLUDED_CONVERSATION}; "
                                  f"{H1A_READS_WITHOUT_CONV_30} are registered")
        entry["without_conv_30"] = _h1a_version(rest)
    else:
        entry["without_conv_30"] = {
            "status": f"not applicable: {EXCLUDED_CONVERSATION} is not among the "
                      "conversations of the runs"}
    if audited is not None:
        listed = set(audited)
        hit = [k.rpartition("@")[0] in listed for k in rows.keys]
        entry["without_audited_questions"] = {
            "audited_questions_listed": len(listed), "audited_questions_in_the_runs": sum(hit),
            **_h1a_version(rows.subset(lambda i: not hit[i]))}


def _judge(judges: Sequence[Mapping[str, Any]], names: Sequence[str]) -> dict[str, Any]:
    """Blind-judge accuracy, GRACE minus the comparator. A read whose judgement could not be
    parsed leaves the denominator and is counted. When such a read is left out for one system
    only, the protocol's two rules collide (it leaves the denominator; a paired analysis must
    not drop an unpaired row): the difference is then not computed."""
    first, second = (paired.judge_values(_scores(run)) for run in judges)
    if first.left_out != second.left_out:
        one_sided = first.left_out ^ second.left_out
        return {"status": f"not computed: {len(one_sided)} reads have an unparsable judgement "
                          "for one system only; the protocol does not say how a paired "
                          "difference treats them",
                "judgements_left_out": {names[0]: len(first.left_out),
                                        names[1]: len(second.left_out)}}
    return {**_alongside(paired.read_rows(first, second, names)),
            "judgements_left_out": len(first.left_out)}


# ---------------------------------------------------------------------------------------------
# Everything, and the table


def analyse(inputs: Mapping[str, Any], scope: str,
            registered: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """All hypotheses.

    `inputs`: `h2a_gold`, `h2_extracted`, `h2c_longmemeval`, `h2c_locomo` (a run directory or
    None each); `h1a`, `h1b` (setting -> two score run directories); `h1a_standalone` (setting
    -> one score run), `h1a_judge` (setting -> two judge score runs); and the lists
    `longmemeval_histories`, `excluded_families`, `locomo_audited` (or None).
    `registered` (required in registered scope): `locomo_conversations` and `families`, the
    registered populations."""
    software = mixed_model.check_software()
    if scope == "registered" and registered is None:
        raise PopulationError("the registered scope needs the registered populations")
    population = registered if scope == "registered" else None
    conversations = population["locomo_conversations"] if population else None
    families = population["families"] if population else None
    excluded = inputs.get("excluded_families")
    h2a, h2b, runs = analyse_h2(inputs.get("h2a_gold"), inputs.get("h2_extracted"), scope,
                                families, excluded)
    h2c, more = analyse_h2c({"longmemeval-s": inputs.get("h2c_longmemeval"),
                             "locomo": inputs.get("h2c_locomo")}, scope, conversations,
                            inputs.get("longmemeval_histories"))
    runs.update(more)
    h1a, more = analyse_h1("H1a", inputs.get("h1a") or {}, scope, clusters=conversations,
                           standalone=inputs.get("h1a_standalone"),
                           judge=inputs.get("h1a_judge"), audited=inputs.get("locomo_audited"))
    runs.update(more)
    h1b, more = analyse_h1("H1b", inputs.get("h1b") or {}, scope, clusters=families,
                           excluded_families=excluded)
    runs.update(more)
    hypotheses = {"H2a": h2a, "H2b": h2b, "H2c": h2c, "H1a": h1a, "H1b": h1b}
    return {"protocol": "docs/research/preregistration.md, sections 2, 6, 7 and 10",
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
                "clusters_without_rows": len(entry["clusters_without_rows"]),
                "value": entry["bootstrap"]["value"], "ci95": entry["bootstrap"]["ci95"],
                "agreement": (entry.get("agreement") or {}).get("status")})
    if test is None:
        row["test"] = "none"
    elif not test["available"]:
        row["test"] = f"not available: {test['reason']}"
        row["mixed_model_clusters"] = test["clusters"]
    else:
        row["test"] = "available"
        row.update({"mu": test["mu"] + offset, "se": test["se"], "tau2": test["tau2"],
                    "z": test["z"], "p": test["p"], "mixed_model_clusters": test["clusters"],
                    "at_upper_bound": test["at_upper_bound"],
                    "optimizer_success": test["optimizer"]["success"]})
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
        if entry.get("without_conv_30", {}).get("status") == ANALYSED:
            out.append(_row(f"H2c, {H2C_BENCHMARKS[key]}, share, without conv-30 (sensitivity)",
                            entry["without_conv_30"]))
    for setting in ("a", "b"):
        entry = hypotheses["H1a"]["settings"][setting]
        out.append(_row(f"H1a, setting ({setting})", entry))
        if entry.get("without_conv_30", {}).get("status") == ANALYSED:
            out.append(_row(f"H1a, setting ({setting}), without conv-30 (sensitivity)",
                            entry["without_conv_30"]))
    return [row for row in out if row["status"] != rules.NOT_PROVIDED]


def render_table(result: Mapping[str, Any]) -> str:
    """The table as Markdown. Numbers are printed with more digits than the protocol's
    development table; the JSON result holds them in full, with the sensitivity analyses, the
    strata and what is reported alongside."""
    lines = [f"Registered hypothesis analysis ({result['label']}).", "",
             "| Analysis | Rows | Clusters: bootstrap (without rows); model | "
             "Bootstrap: ratio of sums [95%] | Estimate of mu | Standard error | tau2 | z | p | "
             "Optimiser | Interval rule | Test |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for row in result["table"]:
        if row["status"] != ANALYSED:
            lines.append(f"| {row['analysis']} | | | | | | | | | | {row['status']}: "
                         f"{row['reason']} | |")
            continue
        low, high = row["ci95"]
        model_k = row.get("mixed_model_clusters")
        cells = [row["analysis"], f"{row['rows']:,}",
                 f"{row['clusters']} ({row['clusters_without_rows']}); "
                 f"{model_k if model_k is not None else 'no test'}",
                 f"{row['value']:+.4f} [{low:+.4f}, {high:+.4f}]"]
        if row["test"] == "available":
            optimiser = ("converged" if row["optimizer_success"] else "NOT converged") + (
                "; at the upper end lambda = 100" if row["at_upper_bound"] else "")
            cells += [f"{row['mu']:+.4f}", f"{row['se']:.5f}", f"{row['tau2']:.6f}",
                      f"{row['z']:.2f}", f"{row['p']:.3g}", optimiser]
        else:
            cells += [row["test"], "", "", "", "", ""]
        cells += [row["verdict"] or "no verdict (descriptive)", row["agreement"] or ""]
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "Verdicts of the hypotheses (the component verdicts are in the table):"]
    for name in ("H2a", "H2b", "H2c"):
        entry = result["hypotheses"][name]
        note = entry.get("description") or entry.get("note")
        lines.append(f"- {name}: {entry['verdict']}" + (f" ({note})" if note else ""))
    for name in ("H1a", "H1b"):
        for setting, entry in sorted(result["hypotheses"][name]["settings"].items()):
            verdict = entry.get("verdict") or ("no verdict (descriptive)"
                                               if entry["status"] == ANALYSED
                                               else entry["status"])
            lines.append(f"- {name}, setting ({setting}): {verdict}")
    lines += ["", "H2c: mu is printed as the share (estimate + 0.5). The interval rule decides; "
                  "the test decides nothing.", rules.H1A_LABEL_NOTE]
    for key, run in sorted(result["runs"].items()):
        if "soundness" in run:
            lines.append(f"Soundness check, {key}: misses against re-query "
                         f"{run['soundness']['misses_against_requery']}.")
    return "\n".join(lines) + "\n"
