"""E003, ablation A on gold graphs: misses and over-marking of the staleness strategies.

    uv run python -m grace.cli.ablation_a probe \\
        --config configs/experiments/E003-ablation-a-gold.yaml --schedule per_turn
    uv run python -m grace.cli.ablation_a summary --config <config> --run <probe run dir>

- `probe` (stage `probe`, CPU only, no model call, no question): for every development sequence
  the gold graph is built from the event log (`eval/datasets/changeseq/gold_sequence.py`), one
  resident view per gold binding is built at the end of the setup episode (version L0) for each
  arm of `configs/views/staleness.yaml` (one view store per arm, one shared graph), and the
  change sets after L0 are committed one by one and passed to every arm (`Strategy.write`). At
  each read point of the schedule (`per_turn`: every version after L0; `native`: the read
  versions of the sequence's primary schedule file) and for every view:

  1. **Reference** (w.r.t. the claim graph): the view's query is re-evaluated at r once and
     compared, by answer, witness and evidence fingerprints (`staleness.base.compare`), with each
     arm's view as it was after the previous read (so an eager rebuild in the interval does not
     hide the staleness it repaired).
  2. **Decision**: the arm reads (`Strategy.read`); its decision is its fingerprint verdict if it
     re-queried the view, else its flags at the read, else (an eager arm) the level of its
     write-side marks in the interval.
  3. **Outcome**: missed (stale and not maintained, or answer-stale and decided citation only),
     carried (stale and already missed at the previous read), over-marked (fresh and decided
     stale); agreement of the arm's view after the read with the `rebuild_every_turn` arm's view
     (answer fingerprint, all fingerprints, view text); the end-to-end reference (the
     generator's gold staleness from the event log) for the view's cut-off before and after the
     read.
  4. **Repaired variants** (`repaired_variants` of the config, unsound arms): the arm runs a
     second time as `<arm>@repaired`, whose missed views are repaired by an oracle maintenance
     after the read (not counted as cost), so its misses are counted on the reference trajectory.

  Writes `instances.jsonl` (one record per sequence, read point and view, with one compact
  entry per arm; field order in `ARM_FIELDS`), `sequences.jsonl` (per sequence and arm: the
  strategy log summary and maintenance events by action, with units rendered), and
  `metrics.json` (`eval/analysis/metrics/ablation_a.py` over those files and the E005 run named
  in the config). `n_records`: instances (sequence x read point x view).
- `summary` (not a run): recomputes the metrics of a completed probe run to `<out>/summary.json`.

Development data, and held-out data once the preregistration tag exists (`splits.split_open` on
the kind of the config's split and on the split in every sequence's meta).
"""

from __future__ import annotations

import argparse
import json
import shlex
import sys
import time
import traceback
from collections import Counter
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import yaml

from grace.config.paths import REPO_ROOT, project_root, shared_dir
from grace.context.memory.graph.store import ClaimStore
from grace.context.views.staleness import SOUND, load_arms, make_strategy
from grace.context.views.staleness.base import compare
from grace.context.views.store import ViewStore
from grace.context.views.template_families import ViewConfig, load_view_config
from grace.context.views.view import Binding
from grace.eval.analysis.metrics import ablation_a as analysis
from grace.eval.datasets.benchmarks.base import BenchmarkConfig, verify_manifest
from grace.eval.datasets.benchmarks.splits import split_open
from grace.eval.datasets.changeseq.gold_sequence import (
    GoldSequence,
    load_gold_sequence,
    read_points,
)
from grace.eval.runner.harness import drive, rundir

EXPERIMENT = "E003"
FAMILY = {"V1": "list", "V2": "current", "V3": "count", "V4": "constraints", "V5": "pending",
          "V6": "choice"}
SCHEDULES = ("per_turn", "native")
KEYS = ("experiment", "seed", "run_worker", "benchmark", "gold", "views", "arms_config",
        "reference_arm", "rebuild_arm", "schedules", "primary_schedule", "sound_arms",
        "rebuild_tokens", "d008", "comparison", "processes", "repaired_variants")
ARM_FIELDS = analysis.ARM_FIELDS
LEVEL = {"answer": 2, "citation": 1, "none": 0}
REPAIRED = "@repaired"
ORACLE = "oracle-repair"


# ---------------------------------------------------------------------------------------------
# Config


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
        raise ValueError(f"{path}: sound_arms {sorted(config['sound_arms'])} differ from the "
                         f"sound strategies of the arms {sorted(sound)}")
    for a, b in config["d008"]["contrasts"]:
        if a not in arms or b not in arms:
            raise ValueError(f"{path}: d008 contrast {a} - {b} names an unknown arm")
    if unknown := set(config["repaired_variants"]) - (set(arms) - sound):
        raise ValueError(f"{path}: repaired_variants must be unsound arms, got {sorted(unknown)}")
    if unknown := set(config["schedules"]) - set(SCHEDULES):
        raise ValueError(f"{path}: unknown schedules {sorted(unknown)}")
    if config["views"].get("rendering", "template") != "template":
        raise ValueError(f"{path}: E003 renders views from templates only (no model call)")
    return config


def benchmark_config(config: Mapping[str, Any]) -> BenchmarkConfig:
    bc = BenchmarkConfig.from_dict(config["benchmark"]["config"])
    if not split_open(bc.splits[config["benchmark"]["split"]].kind):
        raise ValueError("E003 reads development splits only "
                         "(held-out after the preregistration tag)")
    return bc


def view_config(config: Mapping[str, Any]) -> ViewConfig:
    views = config["views"]
    base = load_view_config(REPO_ROOT / views["base_config"])
    return replace(base, state_speaker=views["state_speaker"],
                   choice_predicate=views["choice_predicate"],
                   rendering=replace(base.rendering, mode="template"))


def sequence_dirs(bc: BenchmarkConfig, split: str, root: Path | None = None) -> dict[str, Path]:
    source = bc.source_dir(root or project_root())
    dataset = json.loads((source / "dataset.json").read_text(encoding="utf-8"))
    paths = {s["sequence_id"]: source / s["path"] for s in dataset["sequences"]}
    wanted = sorted(bc.splits[split].histories)  # a set: sort for a deterministic file order
    if missing := [h for h in wanted if h not in paths]:
        raise ValueError(f"sequences missing from the dataset: {missing}")
    return {h: paths[h] for h in wanted}


def run_root(config: Mapping[str, Any]) -> Path:
    return shared_dir("runs_root") / EXPERIMENT / "artifacts" / config["run_worker"]


# ---------------------------------------------------------------------------------------------
# Replay of one sequence


def view_binding(b) -> Binding:
    return Binding(FAMILY[b.template], b.subject, b.predicate)


def schedule_points(seq: GoldSequence, seq_dir: Path, schedule: str) -> list[int]:
    if schedule == "per_turn":
        return list(range(seq.setup_length + 1, seq.length + 1))
    points = read_points(seq_dir, seq.primary_schedule)
    if not points or points[0] <= seq.setup_length:
        raise ValueError(f"{seq.sequence_id}: read points must lie after L0={seq.setup_length}")
    return points


def _interval_types(types: Mapping[tuple[str, int], str], binding_id: str, lo: int, hi: int
                    ) -> list[str]:
    return sorted({types[(binding_id, t)] for t in range(lo + 1, hi + 1)
                   if (binding_id, t) in types})


def stratum(values: Sequence[str]) -> str:
    return values[0] if len(values) == 1 else "none" if not values else "mixed"


def _write_levels(strategy, since: int) -> dict[str, str]:
    """View ID -> strongest write-side mark level in the write records after index `since`."""
    out: dict[str, str] = {}
    for record in strategy.log.records[since:]:
        for m in getattr(record, "marks", ()):
            if LEVEL[m.level] > LEVEL.get(out.get(m.view_id, "none"), 0):
                out[m.view_id] = m.level
    return out


def replay_sequence(seq: GoldSequence, points: Sequence[int], arms: Mapping[str, tuple],
                    vconfig: ViewConfig, *, reference_arm: str, rebuild_arm: str,
                    schedule: str, repaired: Sequence[str] = ()
                    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Instances and per-arm summaries of one sequence (module docstring). Each arm named in
    `repaired` runs a second time as `<arm>@repaired`: after every read (and after the agreement
    check) its missed views are repaired by an oracle maintenance (read ID `oracle-repair`, not
    counted as the arm's cost), so that its next interval starts from the reference state."""
    arms = {**arms, **{f"{a}{REPAIRED}": arms[a] for a in repaired}}
    sid, start = seq.sequence_id, seq.setup_length
    graph_changesets = seq.store.changesets()
    graph = ClaimStore(sid, seq.store.mode)
    for cs in graph_changesets:
        if cs.version <= start:
            graph.commit(cs)
    bindings = [view_binding(b) for b in seq.bindings]
    gold_id = {vb.view_id: b.binding_id for vb, b in zip(bindings, seq.bindings, strict=True)}
    if len(gold_id) != len(bindings):
        raise ValueError(f"{sid}: two bindings map to one view")
    stores, strategies = {}, {}
    for arm, (name, options) in arms.items():
        store = ViewStore(sid, config=vconfig)
        strategy = make_strategy(name, store, **options)
        strategy.prime(cs for cs in graph_changesets if cs.version <= start)
        for vb in bindings:
            store.build(vb, graph, start)
        stores[arm], strategies[arm] = store, strategy
    previous = {arm: {v.view_id: v for v in stores[arm].views()} for arm in arms}
    missed_before = {arm: dict.fromkeys(gold_id, False) for arm in arms}
    log_pos = {arm: len(strategies[arm].log.records) for arm in arms}
    event_pos = {arm: len(stores[arm].events) for arm in arms}
    types, macros = seq.change_types(), seq.focus_macros()
    instances: list[dict[str, Any]] = []
    todo = set(points)
    last = start
    for cs in graph_changesets:
        if cs.version <= start:
            continue
        graph.commit(cs)
        for arm in arms:
            strategies[arm].write(cs, graph)
        r = cs.version
        if r not in todo:
            continue
        ref_store = stores[reference_arm]
        evaluations = {vid: ref_store.evaluate(vid, graph, r)[0] for vid in gold_id}
        per_arm: dict[str, dict[str, list]] = {}
        for arm in arms:
            strategy, store = strategies[arm], stores[arm]
            writes = _write_levels(strategy, log_pos[arm])
            eager = {e.view_id: e.action for e in store.events[event_pos[arm]:]}
            record = strategy.read(graph, r, read_id=f"{sid}-r{r}")
            checks = {c.view_id: c for c in record.checks}
            per_arm[arm] = {}
            for vid in gold_id:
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
                bid = gold_id[vid]
                gold_before = seq.gold.stale(bid, prev.cutoff, r) or "none"
                after = store.get(vid)
                gold_after = seq.gold.stale(bid, after.cutoff, r) or "none"
                per_arm[arm][vid] = [ref, gold_before, gold_after, decided, flag,
                                     bool(check.checked), maintained, action, missed, carried,
                                     over]
                missed_before[arm][vid] = missed
                # An arm that did not miss must serve the reference state after the read (guards
                # against an eager arm that skipped a write inside a multi-write interval).
                if not missed and compare(after, evaluations[vid]).level != "none":
                    raise AssertionError(f"{sid} v{r} {vid} {arm}: not missed, but the view after "
                                         "the read differs from the re-query reference")
        full = stores[rebuild_arm]
        for vid in gold_id:
            target = full.get(vid)
            text = target.text(r)
            row = {"history_id": sid, "family": seq.family, "schedule": schedule,
                   "version": r, "previous": last, "view_id": vid, "binding_id": gold_id[vid],
                   "template": vid.split(":", 1)[0]}
            t = _interval_types(types, gold_id[vid], last, r)
            m = _interval_types(macros, gold_id[vid], last, r)
            row.update({"types": t, "type": stratum(t), "macros": m, "macro": stratum(m)})
            arms_out = {}
            for arm in arms:
                view = stores[arm].get(vid)
                fp, tfp = dict(view.fingerprints), dict(target.fingerprints)
                agree_answer = fp.get("answers") == tfp.get("answers")
                agree_all = fp == tfp
                agree_text = view.text(r) == text
                arms_out[arm] = per_arm[arm][vid] + [agree_answer, agree_all, agree_text]
            row["arms"] = arms_out
            instances.append(row)
        for arm in arms:
            if arm.endswith(REPAIRED):
                for vid in gold_id:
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
                          "read_points": len(points), "views": len(gold_id),
                          "events_by_action": dict(sorted(actions.items())),
                          "units_by_action": dict(sorted(units.items())),
                          "oracle_repairs": oracle,
                          "strategy_summary": strategies[arm].log.summary()})
    return instances, summaries


def _replay_job(args: tuple) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]], float]:
    seq_dir, schedule, arms, config, reference_arm, rebuild_arm = args
    repaired = config.get("repaired_variants", [])
    vconfig, gold_cfg = view_config(config), config["gold"]
    started = time.perf_counter()
    seq = load_gold_sequence(Path(seq_dir), check_stored_graph=gold_cfg["check_stored_graph"],
                             check_labels=gold_cfg["check_labels"])
    points = schedule_points(seq, Path(seq_dir), schedule)
    instances, summaries = replay_sequence(seq, points, arms, vconfig,
                                           reference_arm=reference_arm, repaired=repaired,
                                           rebuild_arm=rebuild_arm, schedule=schedule)
    return seq.sequence_id, instances, summaries, time.perf_counter() - started


# ---------------------------------------------------------------------------------------------
# Runs


def write_jsonl(handle, record: Mapping[str, Any]) -> None:
    handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True,
                            separators=(",", ":")) + "\n")


def run_probe(config_path: Path, schedule: str, *, root: Path | None = None,
              data_root: Path | None = None, code: rundir.CodeState | None = None,
              command: str | None = None, processes: int | None = None,
              e005_dir: Path | None = None) -> tuple[Path, str]:
    config = load_experiment(config_path)
    if schedule not in config["schedules"]:
        raise ValueError(f"schedule {schedule!r} is not in the config")
    bc = benchmark_config(config)
    split = config["benchmark"]["split"]
    source = bc.source_dir(data_root or project_root())
    verify_manifest(source, bc.manifest_sha256)
    dirs = sequence_dirs(bc, split, data_root)
    arms = load_arms(REPO_ROOT / config["arms_config"])
    vconfig = view_config(config)
    code = code or rundir.code_state()
    run_dir = rundir.create(root or run_root(config), EXPERIMENT)
    resolved = {"stage": "probe", "experiment": EXPERIMENT,
                "config": drive.repo_relative(config_path), "schedule": schedule,
                "arms": {a: {"strategy": s, **o} for a, (s, o) in arms.items()},
                "view_config": {"state_speaker": vconfig.state_speaker,
                                "choice_predicate": vconfig.choice_predicate,
                                "families": list(vconfig.families),
                                "rendering": vconfig.rendering.mode},
                **{k: config[k] for k in KEYS if k != "experiment"}}
    (run_dir / "resolved-config.yaml").write_text(
        yaml.safe_dump(resolved, sort_keys=True, allow_unicode=True), encoding="utf-8")
    run = rundir.RunJson(run_dir, {
        "run_id": run_dir.name, "experiment": EXPERIMENT, "stage": "probe", "upstream": [],
        "code_sha": code.sha, "code_dirty": code.dirty,
        "config_path": drive.repo_relative(config_path),
        "config_sha256": rundir.file_sha256(run_dir / "resolved-config.yaml"),
        "resources_sha256": rundir.resources_sha256(),
        "data": [{"benchmark": bc.benchmark, "version": bc.version,
                  "manifest_sha256": bc.manifest_sha256, "split": split,
                  "path": source.resolve().as_posix()}],
        "project_root": project_root().as_posix(), "seed": int(config["seed"]),
        "command": command or " ".join(shlex.quote(a) for a in sys.argv),
        "environment": rundir.environment("cpu")})
    log = (run_dir / "run.log").open("a", encoding="utf-8")
    n = 0
    try:
        jobs = [(str(d), schedule, arms, config, config["reference_arm"],
                 config["rebuild_arm"]) for d in dirs.values()]
        workers = min(processes or int(config["processes"]), len(jobs))
        results = {}
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for sid, instances, summaries, seconds in pool.map(_replay_job, jobs):
                results[sid] = (instances, summaries)
                log.write(f"{sid}: {len(instances)} instances in {seconds:.1f}s\n")
                log.flush()
        with (run_dir / "instances.jsonl").open("w", encoding="utf-8") as ifile, \
                (run_dir / "sequences.jsonl").open("w", encoding="utf-8") as sfile:
            for sid in dirs:
                instances, summaries = results[sid]
                for row in instances:
                    write_jsonl(ifile, row)
                    n += 1
                for s in summaries:
                    write_jsonl(sfile, s)
        e005 = e005_dir or shared_dir("runs_root") / config["rebuild_tokens"]["e005_llm_run"]
        metrics = analysis.write_metrics(run_dir, config, e005)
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
    parser = argparse.ArgumentParser(prog="grace.cli.ablation_a",
                                     description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("probe")
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--schedule", choices=SCHEDULES, required=True)
    p.add_argument("--processes", type=int, default=None)
    s = sub.add_parser("summary")
    s.add_argument("--config", type=Path, required=True)
    s.add_argument("--run", type=Path, required=True)
    s.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    if args.command == "probe":
        command = " ".join(["python", "-m", "grace.cli.ablation_a",
                            *(shlex.quote(a) for a in (argv if argv is not None
                                                       else sys.argv[1:]))])
        run_dir, status = run_probe(args.config, args.schedule, processes=args.processes,
                                    command=command)
        print(f"{run_dir}: {status}")
        return 0 if status == "completed" else 1
    config = load_experiment(args.config)
    run_json = json.loads((args.run / "run.json").read_text(encoding="utf-8"))
    if run_json["status"] != "completed":
        raise SystemExit(f"{args.run}: run is {run_json['status']}")
    out = args.out or args.run.parent.parent / f"{EXPERIMENT}-summary" / run_json["run_id"]
    e005 = shared_dir("runs_root") / config["rebuild_tokens"]["e005_llm_run"]
    metrics = analysis.summarise(args.run, config, e005)
    out.mkdir(parents=True, exist_ok=False)
    path = out / "summary.json"
    path.write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
