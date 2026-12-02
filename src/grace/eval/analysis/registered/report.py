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
  the bootstrap resamples these clusters." "If this joins most histories into one cluster, the
  paper says so and labels the interval by instance as a lower bound on the uncertainty" (the
  label `interval_label`); a single cluster has no bootstrap (D012 reading (27)).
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

- H1b population (section 2): "The sequences and the read schedule are those of the development
  comparison: the primary read schedule (`A20d1`: 20 read points, half of them one message
  after a change) of the sequences at revision density 10, all 20 sequences per held-out
  family". In registered scope every read of the score runs must be of the schedule `A20d1`
  and every sequence of density 10.

`scope="registered"` checks every population by identity against the registered lists (the
caller passes them in `registered`: the LoCoMo held-out conversations, the held-out scenario
families with their composition by revision density, the LongMemEval-S held-out histories),
requires the split `held-out`, the expected benchmark, clean code in every run, and verifies
the whole upstream graph of every run (`provenance`) against the frozen files the caller passes
in `frozen`. `scope="development"` is for the development runs behind the table of section 7:
only the split `dev` is accepted, no registered population is applied, what cannot be verified
is listed, and the result is labelled as development.

Only files of run directories are read here (structure.md): the record files of each run, and
`run.json` and `resolved-config.yaml` of each run and of the runs upstream of it.
"""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from functools import partial
from pathlib import Path
from typing import Any

from grace.eval.analysis.metrics.ablation_a import read_jsonl
from grace.eval.analysis.registered import (
    bootstrap,
    mixed_model,
    provenance,
    rules,
    sensitivity,
)
from grace.eval.analysis.registered import rows as paired
from grace.eval.analysis.registered.provenance import (
    BUDGET_TOKENS,
    SETTINGS,
    SPLIT,
    PopulationError,
    load_run,
)
from grace.eval.analysis.registered.rows import Rows

SCOPES = provenance.SCOPES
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
EXCLUDED_CONVERSATION = "conv-30"
# Registered sizes (protocol sections 2, 6 and 10).
H1A_READS = 1232
H1A_READS_WITHOUT_CONV_30 = 1151
H1B_DENSITY, H1B_SCHEDULE = "10", "A20d1"
LONGMEMEVAL_HISTORIES = 277
SMALL_STRATUM = 100          # "A stratum with fewer than 100 reads is descriptive only"
ANALYSED = "analysed"
WITHHELD = rules.BLOCKED
WITHHELD_OTHER = "withheld: soundness of the other run not checked"
SENSITIVITY_NOTE = "sensitivity analysis: the registered version decides"
SIGN_NOTE = ("The sign test over conversations and the co-requirement of H1a can differ on a "
             "conversation whose difference is close to 0: the co-requirement takes the sign of "
             "the correctly rounded sum of the stored values of the two systems, the sign test "
             "the sign of the sum of the row differences, each of which is rounded first.")
ERROR = rules.ERROR
INPUT_ERRORS = (ValueError, FileNotFoundError)     # PopulationError, InputShapeError, ...
LIMITS = ["Nothing ties a run directory to the runs root of the project: the paths are those "
          "given on the command line and those the upstream entries of the runs name "
          "(resolved and recorded); what is verified is what the files at these paths record."]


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
        "probe": {"arms_config": provenance.ARMS_CONFIG, "schedule": provenance.PROBE_SCHEDULE,
                  "state_speaker": provenance.STATE_SPEAKER,
                  "writer_model": provenance.WRITER_MODEL},
        "h2c": {"types": list(paired.H2C_TYPES), "threshold": paired.H2C_THRESHOLD,
                "without_family": H2C_WITHOUT_FAMILY,
                "longmemeval_histories": LONGMEMEVAL_HISTORIES},
        "h1a": {"metric": paired.H1A_METRIC, "engines": list(ENGINES["H1a"]),
                "standalone": H1A_STANDALONE, "reads": H1A_READS,
                "judge_config": provenance.JUDGE_CONFIG,
                "excluded_conversation_sensitivity": EXCLUDED_CONVERSATION,
                "reads_without_excluded_conversation": H1A_READS_WITHOUT_CONV_30},
        "h1b": {"metric": "set-match", "engines": list(ENGINES["H1b"]),
                "question_types": list(paired.H1B_QUESTION_TYPES), "density": H1B_DENSITY,
                "schedule": H1B_SCHEDULE},
        "budget_tokens": BUDGET_TOKENS,
        "model_settings": SETTINGS, "split": SPLIT,
        "session_cluster_name": "the smallest history ID of the cluster",
    }


# ---------------------------------------------------------------------------------------------
# Run directories


def load_score_run(run_dir: Path, scope: str, benchmark: str, engine: str, setting: str,
                   frozen: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """A score run with its upstream graph verified (`provenance.verify_upstream`): on every
    system or read run the engine config `engine`, the registered memory budget and the
    answering model of the model setting."""
    info = load_run(run_dir, ("scores.jsonl",), scope, benchmark, "score")
    provenance.verify_upstream(info, scope, benchmark, frozen=frozen, system={
        "engine_config": engine, "budget_tokens": BUDGET_TOKENS,
        "model_config": SETTINGS[setting]})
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


def _is_analysed(entry: Mapping[str, Any]) -> bool:
    return str(entry.get("status", "")).startswith(ANALYSED)


def _measure(units: tuple[Mapping[str, float], Mapping[str, float], Mapping[str, str]],
             test_rows: Rows | None = None, *, threshold: float = 0.0, full: bool = True,
             direction: int | None = None) -> dict[str, Any]:
    """The registered interval of a ratio of sums over all clusters of the population (a
    cluster without rows is resampled and adds 0 to both sums), the mixed-model test on
    `test_rows`, and with `full` the per-cluster values and the sensitivity analyses
    (leave-one-cluster-out: value and interval only; macro mean: a point value; the sign test
    with the predicted `direction`)."""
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
            "sign_test_over_clusters": sensitivity.sign_test(per_cluster, threshold, direction)}
    return out


def _not_tested(reason: str) -> dict[str, Any]:
    return {"status": rules.NOT_TESTED, "verdict": rules.NOT_TESTED, "reason": reason}


def _error(error: Exception) -> dict[str, Any]:
    """An input error ends the analysis concerned; it is never "not tested", which has a
    registered meaning."""
    return {"status": ERROR, "verdict": ERROR, "reason": f"{type(error).__name__}: {error}"}


def _guard(analysis: Callable[[], dict[str, Any]], catch: bool = False) -> dict[str, Any]:
    """Two completed runs whose rows do not pair: "not tested", nothing dropped or imputed.
    With `catch`, any other error of the inputs marks this analysis as an error and lets the
    others be written."""
    try:
        return analysis()
    except paired.UnpairedError as error:
        return _not_tested(error.summary)
    except INPUT_ERRORS as error:
        if not catch:
            raise
        return _error(error)


def _item(build: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """Something reported alongside: an error in its inputs leaves the item "not available" and
    does not stop the registered analysis."""
    try:
        return build()
    except INPUT_ERRORS as error:
        return {"status": f"not available: {type(error).__name__}: {error}"}


def _with_rows(entry: dict[str, Any], what: str) -> dict[str, Any]:
    if not _is_analysed(entry):
        raise PopulationError(f"{what}: no row to analyse")
    return entry


def _decide(entry: dict[str, Any], hypothesis: str, threshold: float = 0.0) -> dict[str, Any]:
    entry["verdict"] = rules.interval_verdict(entry["bootstrap"]["ci95"], DIRECTION[hypothesis],
                                              threshold)
    entry["agreement"] = rules.agreement(entry["verdict"], entry["mixed_model"],
                                         DIRECTION[hypothesis])
    return entry


def _repeat(rows: Rows, hypothesis: str | None) -> dict[str, Any]:
    """A registered test repeated on a subset, as a sensitivity analysis: interval, test, and
    the outcome the interval rule would give (never a verdict, no statement of agreement)."""
    entry = _measure(_units(rows), rows, full=False)
    if hypothesis is not None and _is_analysed(entry):
        entry["outcome_of_the_rule"] = rules.interval_verdict(entry["bootstrap"]["ci95"],
                                                              DIRECTION[hypothesis])
    entry["note"] = SENSITIVITY_NOTE
    return entry


def _strata(rows: Rows, label: str) -> dict[str, Any]:
    """Each value of a row label as a stratum: counts and an interval; no test, no outcome."""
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


def _composition(histories: Iterable[str], families: Sequence[str] | None,
                 composition: Mapping[str, int] | None) -> str | None:
    """Registered composition of the controlled sequences: per family exactly the registered
    number of sequences at each registered revision density (from the generation config).
    A sequence of a density that is not registered, or more sequences than registered, is an
    error; fewer is "not tested"."""
    if families is None or composition is None:
        return None
    seen: Counter = Counter()
    for history in sorted(histories):          # the first error does not depend on set order
        match = paired.SEQUENCE_ID.match(history)
        if not match:
            raise PopulationError(f"sequence ID {history!r} is not of the generator's form "
                                  "<family>-rho<density>-L<length>-<index>")
        if match["family"] not in families:
            raise PopulationError(f"sequence {history}: {match['family']!r} is not a registered "
                                  "scenario family")
        if match["density"] not in composition:
            raise PopulationError(
                f"sequence {history}: revision density {match['density']}; registered for this "
                f"analysis: only {', '.join(sorted(composition, key=float))}")
        seen[(match["family"], match["density"])] += 1
    for family in sorted(families):
        for density in sorted(composition, key=float):
            short = _count(seen[(family, density)], composition[density],
                           f"sequences of {family} at density {density}")
            if short:
                return short
    return None


# ---------------------------------------------------------------------------------------------
# H2a and H2b


def analyse_h2(gold: Path | None, extracted: Path | None, scope: str,
               registered: Mapping[str, Any] | None = None,
               frozen: Mapping[str, Any] | None = None,
               excluded_families: Sequence[str] | None = None,
               soundness_explanation: Mapping[str, Any] | None = None, *, catch: bool = False
               ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """H2a (gold and extracted graphs) and H2b (extracted graphs). Returns the two hypothesis
    entries and the run records. `registered`: the registered populations (registered scope);
    `excluded_families`: the families flagged by the audit, for the repeated tests;
    `soundness_explanation`: the file (`path`, `sha256`) that explains a soundness miss. In
    registered scope a miss in either run withholds every H2a and H2b entry until it is
    explained, and so does a run that is absent, incomplete or in error: the check covers both
    probe runs. `catch`: an input error marks the entries of that run as errors instead of
    being raised."""
    strict = scope == "registered"
    runs: dict[str, Any] = {}
    h2a: dict[str, dict[str, Any]] = {"gold": {"status": rules.NOT_PROVIDED},
                                      "extracted": {"status": rules.NOT_PROVIDED}}
    h2b: dict[str, dict[str, Any]] = {name: {"status": rules.NOT_PROVIDED}
                                      for name in H2B_COMPARATORS}
    targets = {"gold": [("H2a", h2a, "gold", H2A_STRATEGIES)],
               "extracted": [("H2a", h2a, "extracted", H2A_STRATEGIES)] + [
                   ("H2b", h2b, c, (H2B_STRATEGY, arm)) for c, arm in H2B_COMPARATORS.items()]}
    loaded: dict[str, Any] = {}
    for name, run_dir in (("gold", gold), ("extracted", extracted)):
        if run_dir is None:
            continue
        try:
            loaded[name] = _h2_run(run_dir, name == "extracted", scope, frozen, runs)
        except INPUT_ERRORS as error:
            if not catch:
                raise
            for _, entries, key, _ in targets[name]:
                entries[key] = _error(error)
    missed = {name: run["soundness"]["misses_against_requery"]
              for name, (run, _, reason) in loaded.items()
              if not reason and not run["soundness"]["ok"]}
    checked = {name for name, (_, _, reason) in loaded.items() if not reason}
    withheld = status = None
    if strict and missed:
        if soundness_explanation is None:
            withheld = {"status": WITHHELD, "verdict": WITHHELD,
                        "reason": "strategies that cannot miss by construction show misses "
                                  f"against re-query: {missed}; a miss is a bug, to be "
                                  "explained before any number is read"}
        else:
            status = (f"{ANALYSED}; soundness check failed in the {' and the '.join(missed)} "
                      f"run, explained in {Path(soundness_explanation['path']).name}")
            for name in missed:
                loaded[name][0]["soundness"]["explanation"] = dict(soundness_explanation)
    elif strict and checked != {"gold", "extracted"}:
        # the soundness check is one gate for H2a and H2b: both probe runs must have passed it
        absent = sorted({"gold", "extracted"} - checked)
        withheld = {"status": WITHHELD_OTHER, "verdict": rules.BLOCKED,
                    "reason": f"the {' and the '.join(absent)} run is absent, incomplete or "
                              "ended in an error; the soundness check covers both runs"}
    if soundness_explanation is not None and not missed:
        for run, _, reason in loaded.values():
            if not reason:
                run["soundness"]["explanation_note"] = "supplied, not needed"
    for name, (run, instances, reason) in loaded.items():
        for hypothesis, entries, key, (first, second) in targets[name]:
            if reason or withheld:
                entries[key] = dict(_not_tested(reason) if reason else withheld)
            else:
                entries[key] = _guard(partial(
                    _h2_component, hypothesis, instances, first, second, name == "extracted",
                    scope, registered, excluded_families), catch)
                if status and _is_analysed(entries[key]):
                    entries[key]["status"] = status
            entries[key]["run"] = run["run_id"]
    return _hypothesis(h2a), _hypothesis(h2b), runs


def _h2_run(run_dir: Path, is_extracted: bool, scope: str, frozen: Mapping[str, Any] | None,
            runs: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]], str | None]:
    """A replay probe run, verified, with its instances and its soundness check. Returns the
    run record, the instances and the reason why the run is incomplete (or None)."""
    name = "extracted" if is_extracted else "gold"
    run = runs[f"h2-{name}"] = load_run(run_dir, ("instances.jsonl",), scope, CHANGE_SEQ,
                                        "probe")
    provenance.verify_upstream(run, scope, CHANGE_SEQ, frozen=frozen,
                               needs_upstream=is_extracted)
    provenance.verify_probe(run, scope, "replay", frozen)
    provenance.verify_manifest([run], scope, CHANGE_SEQ, frozen)
    reason = _incomplete([run])
    if reason:
        return run, [], reason
    instances = read_jsonl(Path(run["path"]) / "instances.jsonl")
    paired.check_kind(instances, extracted=is_extracted)
    found = paired.schedules(instances)
    if found != [provenance.PROBE_SCHEDULE]:
        message = (f"the instances are of the read schedules {found}; registered: "
                   f"{provenance.PROBE_SCHEDULE}")
        if scope == "registered":
            raise PopulationError(f"{run['path']}: {message}")
        run["provenance"]["not_verified"].append(message)
    misses = paired.soundness(instances, extracted=is_extracted)
    run["soundness"] = {"misses_against_requery": misses, "ok": not any(misses.values())}
    return run, instances, None


def _h2_component(hypothesis: str, instances: Sequence[Mapping[str, Any]], first: str,
                  second: str, extracted: bool, scope: str,
                  registered: Mapping[str, Any] | None, excluded: Sequence[str] | None
                  ) -> dict[str, Any]:
    if hypothesis == "H2a":
        rows = paired.h2a_rows(instances, first, second, extracted=extracted)
    else:
        rows = paired.h2b_rows(instances, first, second)
    strict = scope == "registered"
    families = registered["families"] if strict else None
    composition = registered["composition"] if strict else None
    sequences = len(families) * sum(composition.values()) if strict else None
    short = (_missing(rows.clusters, families, "scenario families")
             or _composition(rows.histories, families, composition)
             or _count(len(rows.histories), sequences, "sequences"))
    if short:
        return _not_tested(short)
    entry = _decide({**_with_rows(_measure(_units(rows), rows, direction=DIRECTION[hypothesis]),
                                  f"{hypothesis}, {first} - {second}"),
                     "contrast": f"{first} - {second}", "population": rows.detail}, hypothesis)
    entry["strata"] = {"revision_density": _strata(rows, "density")}
    if hypothesis == "H2b":
        entry["strata"]["staleness_by_event_log"] = _strata(rows, "staleness")
    else:
        entry["alongside"] = {" - ".join(H2A_ALONGSIDE): _item(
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
    return {**_measure(_share_units(counts), threshold=paired.H2C_THRESHOLD, full=full,
                       direction=DIRECTION["H2c"]),
            "population": rows.detail,
            "without_count_family": _measure(_share_units(without), full=False)}


def analyse_h2c(run_dirs: Mapping[str, Path | None], scope: str,
                registered: Mapping[str, Any] | None = None,
                frozen: Mapping[str, Any] | None = None,
                longmemeval_histories: Sequence[str] | None = None,
                longmemeval_sessions: Mapping[str, Sequence[str]] | None = None, *,
                catch: bool = False) -> tuple[dict[str, Any], dict[str, Any]]:
    """H2c per benchmark. `longmemeval_histories`: the histories of the tested share; required
    in registered scope, where it must list 277 held-out histories; without it (development)
    every history of the run is tested. `longmemeval_sessions`: history -> session IDs, for the
    clusters of histories that share a session."""
    runs: dict[str, Any] = {}
    components: dict[str, dict[str, Any]] = {}
    for benchmark in H2C_BENCHMARKS:
        run_dir = run_dirs.get(benchmark)
        if run_dir is None:
            components[benchmark] = {"status": rules.NOT_PROVIDED}
            continue
        components[benchmark] = _guard(partial(
            _h2c_benchmark, benchmark, run_dir, scope, registered, frozen,
            longmemeval_histories, longmemeval_sessions, runs), catch)
    return _hypothesis(components), runs


def _h2c_benchmark(benchmark: str, run_dir: Path, scope: str,
                   registered: Mapping[str, Any] | None, frozen: Mapping[str, Any] | None,
                   listed: Sequence[str] | None, sessions: Mapping[str, Sequence[str]] | None,
                   runs: dict[str, Any]) -> dict[str, Any]:
    strict = scope == "registered"
    run = runs[f"h2c-{benchmark}"] = load_run(run_dir, ("events.jsonl", "histories.jsonl"),
                                              scope, benchmark, "probe")
    provenance.verify_upstream(run, scope, benchmark, frozen=frozen)
    provenance.verify_probe(run, scope, "natural", frozen)
    provenance.verify_manifest([run], scope, benchmark, frozen)
    reason = _incomplete([run])
    if reason:
        return {**_not_tested(reason), "run": run["run_id"]}
    events = read_jsonl(Path(run["path"]) / "events.jsonl")
    records = paired.h2c_histories(read_jsonl(Path(run["path"]) / "histories.jsonl"),
                                   benchmark)
    if not records:
        raise PopulationError(f"{run['path']}: no history of {benchmark}")
    paired.h2c_events(events, [], benchmark, known=records)     # every event has a history
    if benchmark == "longmemeval-s":
        entry = _h2c_longmemeval(events, records, strict, registered, listed, sessions)
    else:
        entry = _h2c_locomo(events, records,
                            registered["locomo_conversations"] if strict else None)
    return {**entry, "run": run["run_id"]}


def _sessions(records: Mapping[str, Mapping[str, Any]], tested: Sequence[str],
              given: Mapping[str, Sequence[str]] | None) -> dict[str, list[str]] | None:
    """Session IDs per tested history: from the file given, from `session_ids` of
    `histories.jsonl`, or from both when they agree. None when neither has them."""
    recorded = ({h: list(records[h]["session_ids"]) for h in tested}
                if all("session_ids" in records[h] for h in tested) else None)
    if given is None:
        return recorded
    if not isinstance(given, Mapping) or any(
            not isinstance(v, list) or not v or any(not isinstance(x, str) for x in v)
            for v in given.values()):
        raise PopulationError("the file of session IDs must be a JSON object, history ID -> "
                              "non-empty list of session IDs (strings)")
    absent = sorted(set(tested) - set(given))
    if absent:
        raise PopulationError(f"the file of session IDs lacks {len(absent)} tested histories, "
                              f"for example {absent[:3]}")
    listed = {h: list(given[h]) for h in tested}
    if recorded is not None and any(sorted(recorded[h]) != sorted(listed[h]) for h in tested):
        raise PopulationError("the session IDs of histories.jsonl and of the file given differ")
    return listed


def _h2c_longmemeval(events: Sequence[Mapping[str, Any]],
                     records: Mapping[str, Mapping[str, Any]], strict: bool,
                     registered: Mapping[str, Any] | None, listed: Sequence[str] | None,
                     sessions: Mapping[str, Sequence[str]] | None) -> dict[str, Any]:
    benchmark = "longmemeval-s"
    if listed is None:
        if strict:
            raise PopulationError("the registered H2c analysis needs the list of the 277 "
                                  "LongMemEval-S histories of the three main-text strata")
        tested = sorted(records)
    else:
        tested = sorted(set(listed))
        if len(tested) != len(listed):
            raise PopulationError("the list of LongMemEval-S histories repeats an ID")
        if strict:
            if len(tested) != LONGMEMEVAL_HISTORIES:
                raise PopulationError(f"the list of LongMemEval-S histories has {len(tested)} "
                                      f"IDs; {LONGMEMEVAL_HISTORIES} are registered")
            foreign = sorted(set(tested) - set(registered["longmemeval_held_out"]))
            if foreign:
                raise PopulationError(f"{len(foreign)} listed histories are not held-out "
                                      f"histories of LongMemEval-S, for example {foreign[:3]}")
            other = sorted(set(records) - set(registered["longmemeval_held_out"]))
            if other:
                raise PopulationError(f"{len(other)} histories of the run are not held-out "
                                      f"histories of LongMemEval-S, for example {other[:3]}")
        absent = sorted(set(tested) - set(records))
        if absent:
            return _not_tested(f"incomplete: {len(absent)} of {len(tested)} listed histories "
                               f"missing ({', '.join(absent[:5])}"
                               f"{', ...' if len(absent) > 5 else ''})")
    rows, counts = paired.h2c_events(events, tested, benchmark)
    if not rows.keys:
        raise PopulationError("no answer-stale event in the tested LongMemEval-S histories")
    entry = _decide({**_measure(_share_units(counts), rows, threshold=paired.H2C_THRESHOLD,
                                direction=DIRECTION["H2c"]),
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
    session_ids = _sessions(records, tested, sessions)
    if session_ids is None:
        entry["session_clusters"] = {
            "status": "not available: neither a file of session IDs nor `session_ids` in "
                      "histories.jsonl; the clusters of histories that share a session cannot "
                      "be formed"}
    else:
        joined = paired.session_clusters(session_ids)
        sizes = Counter(joined.values())
        largest = max(sizes.values())
        described = {"clusters": len(sizes), "largest_cluster_histories": largest,
                     "most_histories_in_one_cluster": largest > len(tested) / 2,
                     "cluster_name": "the smallest history ID of the cluster",
                     "note": SENSITIVITY_NOTE}
        # D012 reading (27): a single cluster has no bootstrap and no test
        entry["session_clusters"] = (
            {"status": f"not available: all {len(tested)} histories form one cluster",
             **described} if len(sizes) < 2
            else {**_measure(_share_units(counts, joined), full=False), **described})
        if described["most_histories_in_one_cluster"]:
            # protocol section 7, "Overlapping histories"
            entry["interval_label"] = (
                "interval by instance: a lower bound on the uncertainty; histories joined by "
                f"shared sessions form one cluster of {largest} (of {len(tested)})")
    return entry


def _h2c_locomo(events: Sequence[Mapping[str, Any]], records: Mapping[str, Mapping[str, Any]],
                conversations: Sequence[str] | None) -> dict[str, Any]:
    short = _missing(records, conversations, "conversations")
    if short:
        return _not_tested(short)
    names = sorted(records)
    entry = {**_share(events, names, "locomo", full=True), "threshold": paired.H2C_THRESHOLD}
    if not _is_analysed(entry):
        raise PopulationError("no answer-stale event in the LoCoMo conversations")
    if conversations is not None and entry["clusters_without_rows"]:
        raise PopulationError("LoCoMo conversations without an answer-stale event: "
                              f"{entry['clusters_without_rows']}")
    entry["verdict"] = rules.point_outcome(entry["bootstrap"]["value"], paired.H2C_THRESHOLD)
    entry["note"] = ("8 clusters: read from the point estimate; the interval is reported and "
                     "is not a test; no mixed-model test")
    if EXCLUDED_CONVERSATION in records:
        rest = _share(events, [h for h in names if h != EXCLUDED_CONVERSATION], "locomo")
        if _is_analysed(rest):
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
               registered: Mapping[str, Any] | None = None,
               frozen: Mapping[str, Any] | None = None,
               excluded_families: Sequence[str] | None = None,
               standalone: Mapping[str, Path | None] | None = None,
               judge: Mapping[str, Sequence[Path] | None] | None = None,
               audited: Sequence[str] | None = None, catch: bool = False
               ) -> tuple[dict[str, Any], dict[str, Any]]:
    """H1a or H1b per model setting; `pairs`: setting -> (score run of GRACE, score run of the
    comparator). No verdict over the settings. `registered`: the registered populations
    (registered scope). H1b: `excluded_families` (audit). H1a: `standalone` (setting -> score
    run of the standalone slot table), `judge` (setting -> judge score runs of GRACE and of the
    comparator), `audited` (IDs of the audited questions: the part of a read ID before `@`)."""
    runs: dict[str, Any] = {}
    settings: dict[str, dict[str, Any]] = {}
    for setting in sorted(SETTINGS):
        pair = pairs.get(setting)
        if pair is None:
            settings[setting] = {"status": rules.NOT_PROVIDED}
            continue
        more = {"standalone": (standalone or {}).get(setting),
                "judge": (judge or {}).get(setting)} if hypothesis == "H1a" else {}
        settings[setting] = _guard(partial(
            _h1_runs, hypothesis, setting, pair, more, runs, scope, registered, frozen,
            excluded_families, audited), catch)
    out = {"settings": settings,
           "note": "one result per model setting; the settings are not combined"}
    if hypothesis == "H1a":
        out["label_note"] = rules.H1A_LABEL_NOTE
        out["sign_test_note"] = SIGN_NOTE
    return out, runs


def _h1_runs(hypothesis: str, setting: str, pair: Sequence[Path], more: Mapping[str, Any],
             runs: dict[str, Any], scope: str, registered: Mapping[str, Any] | None,
             frozen: Mapping[str, Any] | None, excluded: Sequence[str] | None,
             audited: Sequence[str] | None) -> dict[str, Any]:
    """The two score runs of a model setting, verified, and their analysis."""
    names, benchmark = ENGINES[hypothesis], BENCHMARK[hypothesis]
    loaded = [load_score_run(run_dir, scope, benchmark, engine, setting, frozen)
              for run_dir, engine in zip(pair, names, strict=True)]
    provenance.verify_manifest(loaded, scope, benchmark, frozen)
    for run, role in zip(loaded, ("grace", "comparator"), strict=True):
        runs[f"{hypothesis.lower()}-{setting}-{role}"] = run
    reason = _incomplete(loaded)
    entry = (_not_tested(reason) if reason else
             _guard(partial(_h1_setting, hypothesis, setting, loaded, more, runs, scope,
                            registered, frozen, excluded, audited)))
    entry["runs"] = [r["run_id"] for r in loaded]
    entry["settings_of_the_paired_runs"] = provenance.settings_of_paired_runs(loaded)
    return entry


def _scores(run: Mapping[str, Any]) -> list[dict[str, Any]]:
    return read_jsonl(Path(run["path"]) / "scores.jsonl")


def _h1_setting(hypothesis: str, setting: str, loaded: Sequence[Mapping[str, Any]],
                more: Mapping[str, Any], runs: dict[str, Any], scope: str,
                registered: Mapping[str, Any] | None, frozen: Mapping[str, Any] | None,
                excluded: Sequence[str] | None, audited: Sequence[str] | None) -> dict[str, Any]:
    names = ENGINES[hypothesis]
    strict = scope == "registered"
    grace = paired.read_values(_scores(loaded[0]), hypothesis)
    other = paired.read_values(_scores(loaded[1]), hypothesis)
    rows = paired.read_rows(grace, other, names)
    if hypothesis == "H1a":
        short = (_missing(rows.histories, registered["locomo_conversations"] if strict else None,
                          "conversations")
                 or _count(len(rows.keys), H1A_READS if strict else None, "reads"))
        if strict and not short:
            _check_end_of_history(rows)
    else:
        families = registered["families"] if strict else None
        short = _missing(rows.clusters, families, "scenario families")
        if strict:
            found = sorted(grace.schedules | other.schedules)
            if found != [H1B_SCHEDULE]:
                raise PopulationError(f"reads of the read schedules {found}; H1b is registered "
                                      f"on the schedule {H1B_SCHEDULE} only")
            short = short or _composition(
                rows.histories, families,
                {H1B_DENSITY: registered["composition"][H1B_DENSITY]})
    if short:
        return _not_tested(short)
    direction = DIRECTION[hypothesis] if hypothesis == "H1a" or setting == "b" else None
    entry = {**_with_rows(_measure(_units(rows), rows, direction=direction),
                          f"{hypothesis}, setting ({setting})"),
             "contrast": " - ".join(names), "mean": rows.detail["mean"]}
    if hypothesis == "H1a":
        _h1a(entry, rows, strict, audited)
        _h1a_alongside(entry, (grace, other), setting, loaded, more, runs, scope, frozen)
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


def _pairs(rows: Rows) -> dict[str, list[tuple[float, float]]]:
    by: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for c, a, b in zip(rows.cluster, rows.labels["first"], rows.labels["second"], strict=True):
        by[c].append((a, b))
    return by


def _h1a_version(rows: Rows) -> dict[str, Any]:
    """Interval, co-requirement and test of H1a on a subset, with the outcome of the rule."""
    entry = _measure(_units(rows), rows, full=False)
    entry["co_requirement"] = rules.co_requirement(rules.conversation_differences(_pairs(rows)))
    if _is_analysed(entry):
        entry["outcome_of_the_rule"] = rules.h1a_verdict(entry["bootstrap"]["ci95"],
                                                         entry["co_requirement"])
    entry["note"] = SENSITIVITY_NOTE + "; no statement of agreement is made for this version"
    return entry


def _h1a(entry: dict[str, Any], rows: Rows, strict: bool, audited: Sequence[str] | None
         ) -> None:
    """The stricter rule of H1a, the version without conv-30 and the version without the
    audited questions."""
    if strict and entry["clusters_without_rows"]:
        raise PopulationError(f"conversations without a read: {entry['clusters_without_rows']}")
    differences = rules.conversation_differences(_pairs(rows))
    entry["conversation_differences"] = differences
    entry["co_requirement"] = rules.co_requirement(differences)
    entry["verdict"] = rules.h1a_verdict(entry["bootstrap"]["ci95"], entry["co_requirement"])
    entry["agreement"] = rules.agreement(entry["verdict"], entry["mixed_model"],
                                         DIRECTION["H1a"])
    if EXCLUDED_CONVERSATION in rows.clusters:
        rest = rows.without_clusters([EXCLUDED_CONVERSATION])
        if strict and len(rest.keys) != H1A_READS_WITHOUT_CONV_30:
            raise PopulationError(f"{len(rest.keys)} reads without {EXCLUDED_CONVERSATION}; "
                                  f"{H1A_READS_WITHOUT_CONV_30} are registered")
        entry["without_conv_30"] = _h1a_version(rest)
        if strict and entry["without_conv_30"]["co_requirement"]["conversations"] != 7:
            raise PopulationError("the version without conv-30 does not have 7 conversations "
                                  "with reads")
    else:
        entry["without_conv_30"] = {
            "status": f"not applicable: {EXCLUDED_CONVERSATION} is not among the "
                      "conversations of the runs"}
    if audited is not None:
        entry["without_audited_questions"] = _without_audited(rows, audited)


def _without_audited(rows: Rows, audited: Sequence[str]) -> dict[str, Any]:
    """H1a without the audited questions. An audited question of a conversation of the runs
    that matches no read is an error, and so is a list that matches no read at all."""
    listed = set(audited)
    questions = {k.rpartition("@")[0] for k in rows.keys}
    unmatched = sorted(q for q in listed - questions if q.split(":")[0] in rows.clusters)
    if unmatched:
        raise PopulationError(f"{len(unmatched)} audited questions of conversations of the "
                              f"runs match no read, for example {unmatched[:3]}")
    hit = [k.rpartition("@")[0] in listed for k in rows.keys]
    if not any(hit):
        raise PopulationError("the list of audited questions matches no read")
    return {"audited_questions_listed": len(listed), "audited_questions_in_the_runs": sum(hit),
            **_h1a_version(rows.subset(lambda i: not hit[i]))}


def _system_nodes(run: Mapping[str, Any]) -> set[str]:
    return {n["run_json_sha256"] for n in run["provenance"]["nodes"]
            if n["stage"] in provenance.SYSTEM_STAGES}


def _h1a_alongside(entry: dict[str, Any], reads: Sequence[paired.Reads], setting: str,
                   score_runs: Sequence[Mapping[str, Any]], more: Mapping[str, Any],
                   runs: dict[str, Any], scope: str, frozen: Mapping[str, Any] | None) -> None:
    """The standalone slot table and blind-judge accuracy, reported alongside H1a. An error in
    one of these inputs leaves that item "not available"."""
    names = ENGINES["H1a"]

    def standalone() -> dict[str, Any]:
        run = load_score_run(more["standalone"], scope, "locomo", H1A_STANDALONE, setting,
                             frozen)
        runs[f"h1a-{setting}-standalone"] = run
        provenance.verify_manifest([score_runs[0], run], scope, "locomo", frozen)
        return _alongside(paired.read_rows(reads[0], paired.read_values(_scores(run), "H1a"),
                                           (names[0], H1A_STANDALONE)))

    def judged() -> dict[str, Any]:
        """The judge score runs must be of the analysed pair: the system or read run behind
        each is the one behind the F1 score run of that system (same SHA-256 of `run.json`),
        and its reads are the analysed reads."""
        loaded, values = [], []
        for i, (run_dir, engine) in enumerate(zip(more["judge"], names, strict=True)):
            run = load_score_run(run_dir, scope, "locomo", engine, setting, frozen)
            if "judge" not in {n["stage"] for n in run["provenance"]["nodes"]}:
                message = "no judge run in the upstream graph of the judge score run"
                if scope == "registered":
                    raise PopulationError(f"{run['path']}: {message}")
                run["provenance"]["not_verified"].append(message)
            if _system_nodes(run) != _system_nodes(score_runs[i]):
                message = (f"the judge score run {run['run_id']} is not of the system run "
                           f"behind the score run {score_runs[i]['run_id']}")
                if scope == "registered" or _system_nodes(run):
                    raise PopulationError(message)
                run["provenance"]["not_verified"].append(message)
            judged_reads = paired.judge_values(_scores(run))
            if set(judged_reads.values) | judged_reads.left_out != set(reads[i].values):
                raise PopulationError(f"the reads of the judge score run {run['run_id']} are "
                                      "not the analysed reads")
            runs[f"h1a-{setting}-judge-{i + 1}"] = run
            loaded.append(run)
            values.append(judged_reads)
        provenance.verify_manifest(loaded, scope, "locomo", frozen)
        return _judge(values, names)

    if more.get("standalone") is not None:
        entry.setdefault("alongside", {})["standalone_slot_table"] = _item(standalone)
    if more.get("judge") is not None:
        entry.setdefault("alongside", {})["blind_judge_accuracy"] = _item(judged)


def _judge(reads: Sequence[paired.Reads], names: Sequence[str]) -> dict[str, Any]:
    """Blind-judge accuracy. Each system's accuracy on its own denominator, with the number of
    judgements that could not be parsed and left the denominator. The paired difference and its
    interval only when the reads left out are the same for both systems."""
    first, second = reads
    out: dict[str, Any] = {"status": ANALYSED, "accuracy": {}}
    for name, system in zip(names, reads, strict=True):
        values = [v[0] for v in system.values.values()]
        out["accuracy"][name] = {"value": sum(values) / len(values) if values else None,
                                 "reads": len(values),
                                 "judgements_left_out": len(system.left_out)}
    if first.left_out != second.left_out:
        out["paired_difference"] = {
            "status": "paired difference not computed",
            "reads_left_out_for_one_system_only": len(first.left_out ^ second.left_out)}
    else:
        out["paired_difference"] = _alongside(paired.read_rows(first, second, names))
    return out


# ---------------------------------------------------------------------------------------------
# Everything, and the table


def analyse(inputs: Mapping[str, Any], scope: str, registered: Mapping[str, Any] | None = None,
            frozen: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """All hypotheses.

    `inputs`: `h2a_gold`, `h2_extracted`, `h2c_longmemeval`, `h2c_locomo` (a run directory or
    None each); `h1a`, `h1b` (setting -> two score run directories); `h1a_standalone` (setting
    -> one score run), `h1a_judge` (setting -> two judge score runs); the lists
    `longmemeval_histories`, `excluded_families`, `locomo_audited`; the mapping
    `longmemeval_sessions`; and `soundness_explanation` (`path`, `sha256`); each may be None.
    `registered` (required in registered scope): `locomo_conversations`, `families`,
    `composition` (revision density -> sequences per family) and `longmemeval_held_out`.
    `frozen` (required in registered scope): `engines` (engine config path -> its content),
    `staleness_arms`, `judge` (`sha256`, `content`) and `manifests` (benchmark -> the data
    manifest its config binds)."""
    software = mixed_model.check_software()
    if scope == "registered" and (registered is None or frozen is None):
        raise PopulationError("the registered scope needs the registered populations and the "
                              "frozen file contents")
    excluded = inputs.get("excluded_families")
    h2a, h2b, runs = analyse_h2(inputs.get("h2a_gold"), inputs.get("h2_extracted"), scope,
                                registered, frozen, excluded,
                                inputs.get("soundness_explanation"), catch=True)
    h2c, more = analyse_h2c({"longmemeval-s": inputs.get("h2c_longmemeval"),
                             "locomo": inputs.get("h2c_locomo")}, scope, registered, frozen,
                            inputs.get("longmemeval_histories"),
                            inputs.get("longmemeval_sessions"), catch=True)
    runs.update(more)
    h1a, more = analyse_h1("H1a", inputs.get("h1a") or {}, scope, registered=registered,
                           frozen=frozen, standalone=inputs.get("h1a_standalone"),
                           judge=inputs.get("h1a_judge"), audited=inputs.get("locomo_audited"),
                           catch=True)
    runs.update(more)
    h1b, more = analyse_h1("H1b", inputs.get("h1b") or {}, scope, registered=registered,
                           frozen=frozen, excluded_families=excluded, catch=True)
    runs.update(more)
    hypotheses = {"H2a": h2a, "H2b": h2b, "H2c": h2c, "H1a": h1a, "H1b": h1b}
    failed = errors(hypotheses, scope)
    return {"protocol": "docs/research/preregistration.md, sections 2, 6, 7 and 10",
            "scope": scope,
            "label": ("registered analysis of the formal runs" if scope == "registered" else
                      "development runs: reproduces the development table of section 7; "
                      "not a registered result"),
            "constants": constants(), "software": software, "runs": runs, "limits": LIMITS,
            "hypotheses": hypotheses, "errors": failed, "complete": not failed,
            "table": table_rows(hypotheses)}


def alongside_items(hypotheses: Mapping[str, Any]) -> list[tuple[str, str]]:
    """(label, status) of everything reported alongside a hypothesis analysis."""
    out = []
    for name, entry in hypotheses.items():
        parts = entry.get("components") or entry.get("settings") or {}
        for key, part in parts.items():
            for item, value in (part.get("alongside") or {}).items():
                out.append((f"{name}, {key}, {item}", str(value.get("status"))))
    return out


def errors(hypotheses: Mapping[str, Any], scope: str = "development") -> list[str]:
    """The analyses that ended in an input error; in registered scope also every item reported
    alongside that is "not available"."""
    out = []
    for name, entry in hypotheses.items():
        parts = entry.get("components") or entry.get("settings") or {}
        out += [f"{name}, {key}: {part['reason']}" for key, part in parts.items()
                if part.get("status") == ERROR]
    if scope == "registered":
        out += [f"alongside {label}: {status}" for label, status in alongside_items(hypotheses)
                if status.startswith("not available")]
    return out


def _row(label: str, entry: Mapping[str, Any], *, offset: float = 0.0) -> dict[str, Any]:
    """One table row. A subset version carries `outcome_of_the_rule` and never `verdict`."""
    row: dict[str, Any] = {"analysis": label, "status": entry["status"],
                           "reason": entry.get("reason")}
    if "outcome_of_the_rule" in entry:
        row["outcome_of_the_rule"] = entry["outcome_of_the_rule"]
    else:
        row["verdict"] = entry.get("verdict")
    if not _is_analysed(entry):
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
        if _is_analysed(entry.get("without_conv_30", {})):
            out.append(_row(f"H2c, {H2C_BENCHMARKS[key]}, share, without conv-30 (sensitivity)",
                            entry["without_conv_30"]))
    for setting in ("a", "b"):
        entry = hypotheses["H1a"]["settings"][setting]
        out.append(_row(f"H1a, setting ({setting})", entry))
        if _is_analysed(entry.get("without_conv_30", {})):
            out.append(_row(f"H1a, setting ({setting}), without conv-30 (sensitivity)",
                            entry["without_conv_30"]))
    return [row for row in out if row["status"] != rules.NOT_PROVIDED]


def render_table(result: Mapping[str, Any]) -> str:
    """The table as Markdown, the soundness check first. Numbers are printed with more digits
    than the protocol's development table; the JSON result holds them in full, with the
    sensitivity analyses, the strata and what is reported alongside."""
    lines = [f"Registered hypothesis analysis ({result['label']}).", ""]
    if result.get("errors"):
        lines = [f"INCOMPLETE: {len(result['errors'])} analyses ended in an input error",
                 *(f"- {e}" for e in result["errors"]), "", *lines]
    for path, record in sorted((result.get("frozen_files") or {}).items()):
        entry = record.get("deviation")
        if record.get("basis") == "deviation" and entry:
            lines.append(f"Frozen file read under a recorded deviation: {path} "
                         f"(date {entry['date']}; record: {entry['record']}; reason: "
                         f"{entry['reason']}).")
    for key, run in sorted(result["runs"].items()):
        if "soundness" in run:
            explained = run["soundness"].get("explanation")
            lines.append(
                f"Soundness check, {key}: misses against re-query "
                f"{run['soundness']['misses_against_requery']}"
                + (f"; explained in {explained['path']} (SHA-256 {explained['sha256']})."
                   if explained else ".")
                + (" An explanation file was supplied, not needed."
                   if run["soundness"].get("explanation_note") else ""))
    for label, status in alongside_items(result["hypotheses"]):
        lines.append(f"Alongside, {label}: {status}.")
    for name in ("H1a", "H1b"):
        for setting, entry in sorted(result["hypotheses"][name]["settings"].items()):
            compared = entry.get("settings_of_the_paired_runs")
            if compared:
                differ = sorted(k for k, same in compared["identical_by_key"].items()
                                if not same)
                lines.append(
                    f"Settings of the paired runs, {name} setting ({setting}): "
                    + ("identical" if not differ else f"different in {', '.join(differ)}")
                    + f" ({compared['note']}).")
    clusters = (result["hypotheses"]["H2c"].get("components", {}).get("longmemeval-s", {})
                .get("session_clusters"))
    if clusters is not None:
        lines.append("H2c, LongMemEval-S, clusters of histories that share a session: " + (
            f"{clusters['clusters']} clusters, share {clusters['bootstrap']['value']:.4f} "
            f"[{clusters['bootstrap']['ci95'][0]:.4f}, {clusters['bootstrap']['ci95'][1]:.4f}]"
            if _is_analysed(clusters) else str(clusters["status"])) + ".")
    lines += ["",
              "| Analysis | Rows | Clusters: bootstrap (without rows); model | "
              "Bootstrap: ratio of sums [95%] | Estimate of mu | Standard error | tau2 | z | p | "
              "Optimiser | Interval rule | Test |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for row in result["table"]:
        if not str(row["status"]).startswith(ANALYSED):
            lines.append(f"| {row['analysis']} | | | | | | | | | | {row['status']}: "
                         f"{row['reason']} | |")
            continue
        low, high = row["ci95"]
        model_k = row.get("mixed_model_clusters")
        label = row["analysis"] + (f" ({row['status']})" if row["status"] != ANALYSED else "")
        cells = [label, f"{row['rows']:,}",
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
        if "outcome_of_the_rule" in row:
            rule = f"outcome of the rule (no verdict): {row['outcome_of_the_rule']}"
        else:
            rule = row["verdict"] or "no verdict (descriptive)"
        cells += [rule, row["agreement"] or ""]
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "Verdicts of the hypotheses (the component verdicts are in the table):"]
    for name in ("H2a", "H2b", "H2c"):
        entry = result["hypotheses"][name]
        note = entry.get("description") or entry.get("note")
        lines.append(f"- {name}: {entry['verdict']}" + (f" ({note})" if note else ""))
    for name in ("H1a", "H1b"):
        for setting, entry in sorted(result["hypotheses"][name]["settings"].items()):
            verdict = entry.get("verdict") or ("no verdict (descriptive)"
                                               if _is_analysed(entry) else entry["status"])
            lines.append(f"- {name}, setting ({setting}): {verdict}")
    lines += ["", "H2c: mu is printed as the share (estimate + 0.5). The interval rule decides; "
                  "the test decides nothing.", rules.H1A_LABEL_NOTE, SIGN_NOTE,
              *result.get("limits", [])]
    label = (result["hypotheses"]["H2c"].get("components", {}).get("longmemeval-s", {})
             .get("interval_label"))
    if label:
        lines.append(f"H2c, LongMemEval-S, share: {label}.")

    return "\n".join(lines) + "\n"
