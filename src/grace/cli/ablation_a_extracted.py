"""E008, ablation A on extracted graphs: stale content reaching the answering LLM per strategy, and
how much of it is due to extraction rather than detection.

    uv run python -m grace.cli.ablation_a_extracted ingest \\
        --config configs/experiments/E008-ablation-a-extracted.yaml \\
        --base-url <8B url> --embed-url <embedding url> --writer-url <32B url>

    uv run python -m grace.cli.ablation_a_extracted probe --config <config> \\
        --ingest <ingest run dir> --schedule per_turn --judge-url <8B url>
    uv run python -m grace.cli.ablation_a_extracted summary --config <config> --run <probe dir>

- `ingest` (stage `ingest`): one shared harness ingest (`stages.run_ingest`) of the config's
  development sequences with the engine of `ingest.engine` (GRACE's main configuration); every
  message is written, then `finish()`, and the snapshot is saved.
- `probe` (stage `probe`, upstream: the ingest run; CPU plus the predicate-judge calls of the
  alignment): (1) the writer graph of every sequence is aligned to its gold graph with E006's
  claim-occurrence matching (`eval/analysis/metrics/ablation_a_extracted.align_sequence`), giving
  a claim map and one writer binding per gold binding; E006's graph-quality summary of the same
  matching goes to `metrics.json`; (2) per sequence, E003's replay runs on the writer graph: one
  resident view per bound gold binding on its writer binding, built at L0 per arm (the store
  following the writer's vocabulary in force), the writer's change sets committed one by one and
  passed to every arm; at each read point the graph-level outcomes are E003's (re-query on the
  writer graph); (3) the end-to-end outcome of every gold binding: the gold change of the
  interval from the event log (`GoldStaleness.value`) and whether the served writer view after
  the arm's read, and the re-query of the writer view, reflect it (`reflects`).
  Writes `instances.jsonl` (sequence x read point x gold binding; one entry per arm in the order
  of `ARM_FIELDS`, `null` for an unbound binding), `sequences.jsonl` (as E003), `alignment.jsonl`
  (per sequence: binding map, support and coverage counts), `calls.jsonl` (judge calls) and
  `metrics.json`. `n_records`: instances.
- `summary` (not a run): recomputes the metrics of a completed probe run to `<out>/summary.json`.

Development data, and held-out data once the preregistration tag exists (`splits.split_open` on
the kind of the config's split).
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shlex
import sys
import time
import traceback
from collections import Counter
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from typing import Any

import yaml

from grace.cli import ablation_a as e003
from grace.config.paths import REPO_ROOT, project_root, shared_dir
from grace.context.memory.graph.store import ClaimStore
from grace.context.memory.graph.vocabulary import load_vocabulary
from grace.context.pipeline.update.validate import LocalVocabulary
from grace.context.views.staleness import SOUND, load_arms, make_strategy
from grace.context.views.staleness.base import compare
from grace.context.views.store import ViewStore
from grace.context.views.template_families import ViewConfig
from grace.context.views.view import Binding
from grace.eval.analysis.metrics import ablation_a_extracted as analysis
from grace.eval.analysis.metrics import graph as g
from grace.eval.analysis.metrics import graph_sequences as gs
from grace.eval.datasets.benchmarks.base import BenchmarkConfig, verify_manifest
from grace.eval.datasets.benchmarks.splits import held_out_access, split_open
from grace.eval.datasets.changeseq.gold_sequence import GoldSequence, load_gold_sequence
from grace.eval.runner.harness import drive, rundir, stages
from grace.eval.runner.harness.drive import ClientSettings

EXPERIMENT = "E008"
FAMILY = e003.FAMILY
SCHEDULES = e003.SCHEDULES
REPAIRED, ORACLE = e003.REPAIRED, e003.ORACLE
ARM_FIELDS = analysis.ARM_FIELDS
KEYS = ("experiment", "seed", "run_worker", "benchmark", "ingest", "gold", "alignment", "views",
        "arms_config", "reference_arm", "rebuild_arm", "schedules", "primary_schedule",
        "sound_arms", "repaired_variants", "end_to_end", "sensitivity", "rebuild_tokens", "d008",
        "comparison", "processes")


def load_experiment(path: Path) -> dict[str, Any]:
    config = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if missing := [k for k in KEYS if k not in config]:
        raise ValueError(f"{path}: missing keys {missing}")
    if config["experiment"] != EXPERIMENT:
        raise ValueError(f"{path}: experiment must be {EXPERIMENT}")
    arms = load_arms(REPO_ROOT / config["arms_config"])
    for key in ("reference_arm", "rebuild_arm"):
        if config[key] not in arms:
            raise ValueError(f"{path}: {key} {config[key]!r} is not an arm")
    sound = {a for a, (s, _) in arms.items() if s in SOUND}
    if set(config["sound_arms"]) != sound:
        raise ValueError(f"{path}: sound_arms differ from the sound strategies {sorted(sound)}")
    if unknown := set(config["repaired_variants"]) - (set(arms) - sound):
        raise ValueError(f"{path}: repaired_variants must be unsound arms, got {sorted(unknown)}")
    if unknown := set(config["schedules"]) - set(SCHEDULES):
        raise ValueError(f"{path}: unknown schedules {sorted(unknown)}")
    known = set(arms) | {f"{a}{REPAIRED}" for a in config["repaired_variants"]}
    named = set(config["end_to_end"]["primary_arms"]) | {
        a for pair in config["end_to_end"]["narrowing_contrasts"] for a in pair}
    if unknown := named - known:
        raise ValueError(f"{path}: end_to_end names unknown arms {sorted(unknown)}")
    if config["views"].get("rendering", "template") != "template":
        raise ValueError(f"{path}: E008 renders views from templates only (no model call)")
    if config["alignment"]["predicate_match"] not in ("normalised", "lexical", "judge"):
        raise ValueError(f"{path}: unknown predicate_match")
    return config


def benchmark_config(config: Mapping[str, Any]) -> BenchmarkConfig:
    bc = BenchmarkConfig.from_dict(config["benchmark"]["config"])
    if not split_open(bc.splits[config["benchmark"]["split"]].kind):
        raise ValueError("E008 reads development splits only "
                         "(held-out after the preregistration tag)")
    return bc


def run_root(config: Mapping[str, Any]) -> Path:
    return shared_dir("runs_root") / EXPERIMENT / "artifacts" / config["run_worker"]


def run_ingest(config_path: Path, *, base_url: str, embed_url: str, writer_url: str,
               workers: int | None = None, command: str | None = None,
               root: Path | None = None) -> stages.StageRun:
    config = load_experiment(config_path)
    bc = benchmark_config(config)
    split = config["benchmark"]["split"]
    ingest = config["ingest"]
    client = ClientSettings(base_url, REPO_ROOT / ingest["models"]["answer"], embed_url,
                            writer_url=writer_url)
    return stages.run_ingest(engine_config=REPO_ROOT / ingest["engine"], experiment=EXPERIMENT,
                             run_root=root or run_root(config), benchmark=bc.benchmark,
                             split=split, seed=int(config["seed"]),
                             history_ids=sorted(bc.splits[split].histories), client=client,
                             command=command, benchmark_config=bc,
                             workers=workers or int(ingest["workers"]))


# ---------------------------------------------------------------------------------------------
# Inputs of the probe


def view_config(config: Mapping[str, Any]) -> ViewConfig:
    return e003.view_config(config)


def ingest_snapshot(ingest_dir: Path) -> tuple[dict[str, Any], dict[str, Path]]:
    """run.json of a completed E008 ingest run and its snapshot directory per history."""
    ingest_dir = Path(ingest_dir).resolve()
    run = json.loads((ingest_dir / "run.json").read_text(encoding="utf-8"))
    if run.get("stage") != "ingest" or run.get("status") != "completed":
        raise ValueError(f"{ingest_dir}: upstream must be a completed ingest run")
    manifest = json.loads((ingest_dir / stages.SNAPSHOT / stages.MANIFEST)
                          .read_text(encoding="utf-8"))
    dirs = {}
    for entry in manifest["histories"]:
        first = entry["files"][0]["path"].split("/", 1)[0]
        dirs[entry["history_id"]] = ingest_dir / stages.SNAPSHOT / first
    return run, dirs


def writer_state(snapshot_dir: Path) -> tuple[ClaimStore, LocalVocabulary]:
    """The writer's claim store and local vocabulary saved in a GRACE engine snapshot."""
    store = ClaimStore.restore(Path(snapshot_dir) / "store")
    state = json.loads((Path(snapshot_dir) / "writer" / "writer.json").read_text("utf-8"))
    return store, LocalVocabulary.from_record(load_vocabulary(), state["vocabulary"])


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").split("\n")
            if line.strip()]


def flagged_versions(config: Mapping[str, Any], seq_dirs: Mapping[str, Path]
                     ) -> dict[str, dict[str, list[int]]]:
    """Per sequence, the versions of the S1 messages (T016 agent labels in `mismatch_labels`)
    and of the S2 messages (S1 plus the program-scan pattern)."""
    sens = config["sensitivity"]
    wanted = set(sens["mismatch_labels"])
    labelled: dict[str, set[str]] = {}
    with (REPO_ROOT / sens["agent_labels"]).open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            parts = row["item_id"].split(":")
            if len(parts) == 2 and row["label"] in wanted:   # message items only
                labelled.setdefault(parts[0], set()).add(parts[1])
    scan = sens["program_scan"]
    pattern = re.compile(scan["pattern"], re.IGNORECASE)
    out = {}
    for sid, d in seq_dirs.items():
        text = {m["message_id"]: m["text"] for m in _jsonl(d / "messages.jsonl")}
        s1, s2 = set(), set()
        for r in _jsonl(d / "events.jsonl"):
            if r["message_id"] in labelled.get(sid, ()):
                s1.add(r["version"])
            if (r["cue"].get("skeleton") == scan["skeleton"]
                    and any(e.get("type") == "NewClaim" and e.get("predicate") in
                            scan["predicates"] for e in r["events"])
                    and pattern.search(text.get(r["message_id"], ""))):
                s2.add(r["version"])
        if missing := labelled.get(sid, set()) - {m for m in text if m in labelled.get(sid, ())}:
            raise ValueError(f"{sid}: labelled messages not in the sequence: {sorted(missing)}")
        out[sid] = {"s1": sorted(s1), "s2": sorted(s1 | s2)}
    return out


# ---------------------------------------------------------------------------------------------
# Replay of one sequence on its writer graph


def _rows(rows) -> list[tuple[tuple[str, ...], tuple[str, ...]]]:
    """Per view row: its witness claims and evidence messages."""
    return [(tuple(c for w in r.witnesses for c in w.claims), tuple(r.evidence)) for r in rows]


def replay_extracted(seq: GoldSequence, writer: ClaimStore, vocabulary: LocalVocabulary,
                     alignment: Mapping[str, Any], points: Sequence[int],
                     arms: Mapping[str, tuple], vconfig: ViewConfig, *, reference_arm: str,
                     rebuild_arm: str, schedule: str, repaired: Sequence[str] = (),
                     flags: Mapping[str, Sequence[int]] | None = None
                     ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Instances and per-arm summaries of one sequence (module docstring). Graph-level outcomes
    follow `grace.cli.ablation_a.replay_sequence` on the writer graph, per writer view; the
    end-to-end outcome is per gold binding."""
    arms = {**arms, **{f"{a}{REPAIRED}": arms[a] for a in repaired}}
    sid, start = seq.sequence_id, seq.setup_length
    flags = {k: set(v) for k, v in (flags or {}).items()}
    changesets = writer.changesets()
    if [cs.version for cs in changesets] != list(range(1, seq.length + 1)):
        raise ValueError(f"{sid}: writer change sets are not one per version 1..{seq.length}")
    graph = ClaimStore(sid, writer.mode)
    for cs in changesets:
        if cs.version <= start:
            graph.commit(cs)
    label = changesets[start - 1].vocabulary_version
    claim_map = alignment["claim_map"]
    candidates = alignment.get("claim_candidates") or {c: [g] for c, g in claim_map.items()}
    aligned_gold = frozenset(claim_map.values())
    view_of: dict[str, str | None] = {}
    writer_bindings: dict[str, Binding] = {}
    for b in seq.bindings:
        target = alignment["binding_map"].get(b.binding_id)
        if target is None:
            view_of[b.binding_id] = None
            continue
        vb = Binding(FAMILY[b.template], target[0], target[1])
        writer_bindings[vb.view_id] = vb
        view_of[b.binding_id] = vb.view_id
    stores, strategies = {}, {}
    for arm, (name, options) in arms.items():
        store = ViewStore(sid, config=vconfig, vocabulary=(
            vocabulary.at(label) if label is not None else vocabulary.seed),
            vocabularies=vocabulary.at)
        strategy = make_strategy(name, store, **options)
        strategy.prime(cs for cs in changesets if cs.version <= start)
        for vb in writer_bindings.values():
            store.build(vb, graph, start)
        stores[arm], strategies[arm] = store, strategy
    vids = sorted(writer_bindings)
    previous = {arm: {v.view_id: v for v in stores[arm].views()} for arm in arms}
    missed_before = {arm: dict.fromkeys(vids, False) for arm in arms}
    log_pos = {arm: len(strategies[arm].log.records) for arm in arms}
    event_pos = {arm: len(stores[arm].events) for arm in arms}
    types, macros = seq.change_types(), seq.focus_macros()
    labelled = {(x["binding_id"], x["version"]): "answer" if x["answer_stale"] else
                "citation" if x["citation_stale"] else "none" for x in seq.labels}
    instances: list[dict[str, Any]] = []
    todo = set(points)
    last = start
    for cs in changesets:
        if cs.version <= start:
            continue
        graph.commit(cs)
        for arm in arms:
            strategies[arm].write(cs, graph)
        r = cs.version
        if r not in todo:
            continue
        ref_store = stores[reference_arm]
        evaluations = {vid: ref_store.evaluate(vid, graph, r)[0] for vid in vids}
        q_rows = {vid: _rows(evaluations[vid].rows) for vid in vids}
        q_content = {vid: analysis.view_content(q_rows[vid], claim_map) for vid in vids}
        q_lenient = {vid: analysis.view_content_lenient(q_rows[vid], candidates)
                     for vid in vids}
        per_arm: dict[str, dict[str, list]] = {}
        for arm in arms:
            strategy, store = strategies[arm], stores[arm]
            writes = e003._write_levels(strategy, log_pos[arm])
            eager = {e.view_id: e.action for e in store.events[event_pos[arm]:]}
            record = strategy.read(graph, r, read_id=f"{sid}-r{r}")
            checks = {c.view_id: c for c in record.checks}
            per_arm[arm] = {}
            for vid in vids:
                prev = previous[arm][vid]
                ref = compare(prev, evaluations[vid]).level
                check = checks[vid]
                flag = check.flagged if check.flagged != "none" else (
                    writes.get(vid, "none") if vid in eager else "none")
                decided = check.fingerprint if check.checked else flag
                maintained = check.maintained or vid in eager
                action = check.action or eager.get(vid)
                stale = ref != "none"
                missed = stale and (not maintained or (
                    ref == "answer" and decided not in ("answer", "invalid")))
                carried = stale and missed_before[arm][vid]
                over = not stale and decided != "none"
                per_arm[arm][vid] = [ref, decided, flag, bool(check.checked), maintained,
                                     action, missed, carried, over]
                missed_before[arm][vid] = missed
                after = store.get(vid)
                if not missed and compare(after, evaluations[vid]).level != "none":
                    raise AssertionError(f"{sid} v{r} {vid} {arm}: not missed, but the view after "
                                         "the read differs from the re-query reference")
        full = stores[rebuild_arm]
        served = {}
        for arm in arms:
            served[arm] = {}
            for vid in vids:
                view, target = stores[arm].get(vid), full.get(vid)
                fp, tfp = dict(view.fingerprints), dict(target.fingerprints)
                rows = _rows(view.rows)
                served[arm][vid] = (analysis.view_content(rows, claim_map),
                                    analysis.view_content_lenient(rows, candidates), [
                    fp.get("answers") == tfp.get("answers"), fp == tfp,
                    view.text(r) == target.text(r)])
        for b in seq.bindings:
            bid = b.binding_id
            vid = view_of[bid]
            level = seq.gold.stale(bid, last, r) or "none"
            change = analysis.gold_change(seq.gold.value(bid, last), seq.gold.value(bid, r))
            # cross-check with the generator's label (single-message intervals only)
            log_level = labelled[(bid, r)] if r == last + 1 else level
            row = {"history_id": sid, "family": seq.family, "schedule": schedule,
                   "version": r, "previous": last, "binding_id": bid, "template": b.template,
                   "view_id": vid, "bound": vid is not None, "gold": level, "gold_log": log_level,
                   "change": {k: len(v) for k, v in change.items()}}
            t = e003._interval_types(types, bid, last, r)
            m = e003._interval_types(macros, bid, last, r)
            row.update({"types": t, "type": e003.stratum(t), "macros": m,
                        "macro": e003.stratum(m)})
            row.update({k: any(last < v <= r for v in flags.get(k, ())) for k in ("s1", "s2")})
            stale = level in analysis.STALE
            if vid is not None:
                mapped_q, qe = q_content[vid]
                lc, lm = q_lenient[vid]
                q_ok = analysis.reflects(level, change, mapped_q, qe) if stale else None
                q_len = (analysis.reflects_lenient(level, change, mapped_q, qe, lc, lm)
                         if stale else None)
                q_multi = bool(stale and (change["w_plus"] & (lc - mapped_q)))
                q_unaligned = bool(stale and any(c not in claim_map
                                                 for cs, _ in q_rows[vid] for c in cs))
            else:
                mapped_q, q_ok = None, (False if stale else None)
                q_len, q_multi, q_unaligned = q_ok, False, False
            row["q_reflects"] = q_ok
            row.update({"q_reflects_lenient": q_len, "q_multi": q_multi,
                        "q_unaligned": q_unaligned})
            row["cause"] = (analysis.cause(level, change, mapped_q, aligned_gold)
                            if stale and not q_ok else None)
            arms_out = {}
            for arm in arms:
                if vid is None:
                    arms_out[arm] = None
                    continue
                (mapped, se), (lc, lm), agree = served[arm][vid]
                ok = analysis.reflects(level, change, mapped, se) if stale else None
                ok_len = (analysis.reflects_lenient(level, change, mapped, se, lc, lm)
                          if stale else None)
                arms_out[arm] = per_arm[arm][vid] + agree + [ok, ok_len]
            row["arms"] = arms_out
            instances.append(row)
        for arm in arms:
            if arm.endswith(REPAIRED):
                for vid in vids:
                    if per_arm[arm][vid][ARM_FIELDS.index("missed")]:
                        stores[arm].maintain(vid, graph, r, read_id=ORACLE, confirm=True)
                        missed_before[arm][vid] = False
        for arm in arms:
            previous[arm] = {v.view_id: v for v in stores[arm].views()}
            log_pos[arm] = len(strategies[arm].log.records)
            event_pos[arm] = len(stores[arm].events)
        last = r
    if last != max(points):
        raise RuntimeError(f"{sid}: replay ended at {last}, last read point {max(points)}")
    summaries = []
    for arm, (name, options) in arms.items():
        events = [e for e in stores[arm].events if e.version > start and e.read_id != ORACLE]
        oracle = sum(e.read_id == ORACLE for e in stores[arm].events)
        actions: Counter = Counter(e.action for e in events)
        units: Counter = Counter()
        for e in events:
            units[e.action] += e.units_rendered
        summaries.append({"history_id": sid, "family": seq.family, "schedule": schedule,
                          "arm": arm, "strategy": name, "options": dict(options),
                          "read_points": len(points), "views": len(vids),
                          "events_by_action": dict(sorted(actions.items())),
                          "units_by_action": dict(sorted(units.items())),
                          "oracle_repairs": oracle,
                          "invalidations": len(stores[arm].invalidations),
                          "strategy_summary": strategies[arm].log.summary()})
    return instances, summaries


def _replay_job(args: tuple) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]], float]:
    seq_dir, snapshot_dir, alignment, flags, schedule, arms, config = args
    started = time.perf_counter()
    gold_cfg = config["gold"]
    seq = load_gold_sequence(Path(seq_dir), check_stored_graph=gold_cfg["check_stored_graph"],
                             check_labels=gold_cfg["check_labels"])
    writer, vocabulary = writer_state(Path(snapshot_dir))
    points = e003.schedule_points(seq, Path(seq_dir), schedule)
    instances, summaries = replay_extracted(
        seq, writer, vocabulary, alignment, points, arms, view_config(config),
        reference_arm=config["reference_arm"], rebuild_arm=config["rebuild_arm"],
        schedule=schedule, repaired=config["repaired_variants"], flags=flags)
    return seq.sequence_id, instances, summaries, time.perf_counter() - started


# ---------------------------------------------------------------------------------------------
# Alignment of every sequence


def _judge(config: Mapping[str, Any], url: str | None, ledger: Path, run_id: str):
    from grace.cli.graph_quality import _client
    from grace.llm.prompts import load_pinned
    jc = config["alignment"]["judge"]
    if config["alignment"]["predicate_match"] != "judge":
        return None
    if not url:
        raise ValueError("--judge-url is required for the judge predicate matcher")
    client = _client(REPO_ROOT / jc["model_config"], url, ledger, run_id)
    decoding = {"temperature": jc["temperature"], "max_tokens": jc["max_tokens"],
                "seed": jc["seed"]}
    prompt = load_pinned(jc["prompt"], REPO_ROOT / "configs" / "common" / "prompts.yaml")
    return g.llm_judge(client, prompt, decoding, g.PREDICATE_VERDICTS)


def align_all(config: Mapping[str, Any], seq_dirs: Mapping[str, Path],
              snapshots: Mapping[str, Path], ingest_dir: Path, judge
              ) -> tuple[dict[str, dict[str, Any]], dict[str, Any], g.PredicateMatcher]:
    """Alignment per sequence and E006's graph-quality summary of the same matching."""
    matcher = g.PredicateMatcher(config["alignment"]["predicate_match"], judge)
    workers = int(config["alignment"]["workers"])

    def run_many(fn, items):
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            return list(pool.map(fn, items))

    run = g.read_writer_run(ingest_dir)
    quality, _ = gs.score_run(run, dict(seq_dirs), matcher, run_many)
    out = {}
    exclude = config["alignment"]["task_subject_exclude"]
    for sid, d in seq_dirs.items():
        store, _ = writer_state(snapshots[sid])
        reps = store.state(store.head).representatives()
        bindings = _jsonl(d / "bindings.jsonl")
        out[sid] = analysis.align_sequence(d, run.graphs[sid], bindings, matcher, reps, exclude)
    return out, quality, matcher


# ---------------------------------------------------------------------------------------------
# Probe run


def write_jsonl(handle, record: Mapping[str, Any]) -> None:
    handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True,
                            separators=(",", ":")) + "\n")


def run_probe(config_path: Path, ingest_dir: Path, schedule: str, *,
              judge_url: str | None = None, root: Path | None = None,
              data_root: Path | None = None, code: rundir.CodeState | None = None,
              command: str | None = None, processes: int | None = None,
              e005_dir: Path | None = None, compute: str | None = None,
              judge=None) -> tuple[Path, str]:
    config = load_experiment(config_path)
    if schedule not in config["schedules"]:
        raise ValueError(f"schedule {schedule!r} is not in the config")
    bc = benchmark_config(config)
    split = config["benchmark"]["split"]
    source = bc.source_dir(data_root or project_root())
    verify_manifest(source, bc.manifest_sha256)
    seq_dirs = e003.sequence_dirs(bc, split, data_root)
    ingest_dir = Path(ingest_dir).resolve()
    up_run, snapshots = ingest_snapshot(ingest_dir)
    if up_run["experiment"] != EXPERIMENT:
        raise ValueError(f"{ingest_dir}: not an {EXPERIMENT} ingest run")
    if missing := sorted(set(seq_dirs) - set(snapshots)):
        raise ValueError(f"{ingest_dir}: sequences missing from the snapshot: {missing}")
    if [(d["benchmark"], d["version"], d["manifest_sha256"], d["split"])
            for d in up_run["data"]] != [(bc.benchmark, bc.version, bc.manifest_sha256, split)]:
        raise ValueError(f"{ingest_dir}: benchmark data differ from the config's")
    arms = load_arms(REPO_ROOT / config["arms_config"])
    vconfig = view_config(config)
    code = code or rundir.code_state()
    run_dir = rundir.create(root or run_root(config), EXPERIMENT)
    resolved = {"stage": "probe", "experiment": EXPERIMENT,
                "config": drive.repo_relative(config_path), "schedule": schedule,
                "ingest_run": up_run["run_id"], "judge_url": judge_url,
                "arms": {a: {"strategy": s, **o} for a, (s, o) in arms.items()},
                "view_config": {"state_speaker": vconfig.state_speaker,
                                "choice_predicate": vconfig.choice_predicate,
                                "families": list(vconfig.families),
                                "rendering": vconfig.rendering.mode},
                **{k: config[k] for k in KEYS if k != "experiment"}}
    (run_dir / "resolved-config.yaml").write_text(
        yaml.safe_dump(resolved, sort_keys=True, allow_unicode=True), encoding="utf-8")
    run = rundir.RunJson(run_dir, {
        "run_id": run_dir.name, "experiment": EXPERIMENT, "stage": "probe",
        "upstream": [{"run_id": up_run["run_id"], "stage": "ingest",
                      "path": ingest_dir.as_posix(),
                      "run_json_sha256": rundir.file_sha256(ingest_dir / "run.json")}],
        "code_sha": code.sha, "code_dirty": code.dirty,
        "config_path": drive.repo_relative(config_path),
        "config_sha256": rundir.file_sha256(run_dir / "resolved-config.yaml"),
        "resources_sha256": rundir.resources_sha256(),
        "data": [{"benchmark": bc.benchmark, "version": bc.version,
                  "manifest_sha256": bc.manifest_sha256, "split": split,
                  "path": source.resolve().as_posix()}],
        "project_root": project_root().as_posix(), "seed": int(config["seed"]),
        "command": command or " ".join(shlex.quote(a) for a in sys.argv),
        "environment": rundir.environment("cpu (predicate judge on the serving endpoint)"),
        "compute": compute or "none",
        "held_out_access": held_out_access(bc.splits[split].kind)})
    log = (run_dir / "run.log").open("a", encoding="utf-8")
    ledger = run_dir / "calls.jsonl"
    ledger.touch()
    n = 0
    try:
        if judge is None:
            judge = _judge(config, judge_url, ledger, run_dir.name)
        alignment, quality, matcher = align_all(config, seq_dirs, snapshots, ingest_dir, judge)
        flags = flagged_versions(config, seq_dirs)
        with (run_dir / "alignment.jsonl").open("w", encoding="utf-8") as handle:
            for sid in seq_dirs:
                a = alignment[sid]
                write_jsonl(handle, {"history_id": sid, "binding_map": a["binding_map"],
                                     "support": a["support"], "counts": a["counts"],
                                     "claim_map_size": len(a["claim_map"]),
                                     "claim_map": a["claim_map"],
                                     "claim_candidates": a["claim_candidates"],
                                     "flagged": flags[sid]})
        log.write(json.dumps({"alignment": {s: a["counts"] for s, a in alignment.items()}})
                  + "\n")
        log.flush()
        jobs = [(str(seq_dirs[sid]), str(snapshots[sid]), alignment[sid], flags[sid], schedule,
                 arms, config) for sid in seq_dirs]
        workers = min(processes or int(config["processes"]), len(jobs))
        results = {}
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for sid, instances, summaries, seconds in pool.map(_replay_job, jobs):
                results[sid] = (instances, summaries)
                log.write(f"{sid}: {len(instances)} instances in {seconds:.1f}s\n")
                log.flush()
        with (run_dir / "instances.jsonl").open("w", encoding="utf-8") as ifile, \
                (run_dir / "sequences.jsonl").open("w", encoding="utf-8") as sfile:
            for sid in seq_dirs:
                instances, summaries = results[sid]
                for row in instances:
                    write_jsonl(ifile, row)
                    n += 1
                for s in summaries:
                    write_jsonl(sfile, s)
        e005 = e005_dir or shared_dir("runs_root") / config["rebuild_tokens"]["e005_llm_run"]
        verdicts = Counter(x["verdict"] for x in matcher.log)
        extra = {"graph_quality": quality, "ingest_run": up_run["run_id"],
                 "predicate_matcher": {"method": matcher.method,
                                       "judged_pairs": len(matcher.log),
                                       "verdicts": dict(sorted(verdicts.items()))}}
        metrics = analysis.write_metrics(run_dir, config, e005, extra)
        run.data["model_calls"] = len(_jsonl(ledger)) if ledger.stat().st_size else 0
        log.write(json.dumps({"soundness": metrics["soundness"]}) + "\n")
    except Exception as exc:  # noqa: BLE001 - recorded as the run's failure, then re-raised
        log.write(traceback.format_exc())
        log.close()
        run.finish(n, f"{type(exc).__name__}: {exc}")
        raise
    log.write(f"done: {n} instances\n")
    log.close()
    run.finish(n)
    return run_dir, run.data["status"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grace.cli.ablation_a_extracted",
                                     description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    i = sub.add_parser("ingest")
    i.add_argument("--config", type=Path, required=True)
    i.add_argument("--base-url", required=True)
    i.add_argument("--embed-url", required=True)
    i.add_argument("--writer-url", required=True)
    i.add_argument("--workers", type=int, default=None)
    p = sub.add_parser("probe")
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--ingest", type=Path, required=True, help="the completed E008 ingest run")
    p.add_argument("--schedule", choices=SCHEDULES, required=True)
    p.add_argument("--judge-url", default=None)
    p.add_argument("--compute", default=None, help="reservation copied into run.json")
    p.add_argument("--processes", type=int, default=None)
    s = sub.add_parser("summary")
    s.add_argument("--config", type=Path, required=True)
    s.add_argument("--run", type=Path, required=True)
    s.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    command = " ".join(["python", "-m", "grace.cli.ablation_a_extracted",
                        *(shlex.quote(a) for a in (argv if argv is not None else
                                                   sys.argv[1:]))])
    if args.command == "ingest":
        result = run_ingest(args.config, base_url=args.base_url, embed_url=args.embed_url,
                            writer_url=args.writer_url, workers=args.workers, command=command)
        print(f"{result.run_dir}: {result.status}"
              + (f" ({result.failure})" if result.failure else ""))
        return 0 if result.status == "completed" else 1
    if args.command == "probe":
        run_dir, status = run_probe(args.config, args.ingest, args.schedule,
                                    judge_url=args.judge_url, processes=args.processes,
                                    command=command, compute=args.compute)
        print(f"{run_dir}: {status}")
        return 0 if status == "completed" else 1
    config = load_experiment(args.config)
    run_json = json.loads((args.run / "run.json").read_text(encoding="utf-8"))
    if run_json["status"] != "completed":
        raise SystemExit(f"{args.run}: run is {run_json['status']}")
    out = args.out or args.run.parent.parent / f"{EXPERIMENT}-summary" / run_json["run_id"]
    e005 = shared_dir("runs_root") / config["rebuild_tokens"]["e005_llm_run"]
    old = json.loads((args.run / "metrics.json").read_text(encoding="utf-8"))
    metrics = analysis.summarise(args.run, config, e005)
    metrics.update({k: old[k] for k in ("graph_quality", "ingest_run", "predicate_matcher")
                    if k in old})
    out.mkdir(parents=True, exist_ok=False)
    path = out / "summary.json"
    path.write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
