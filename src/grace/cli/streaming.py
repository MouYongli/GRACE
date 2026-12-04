"""LoCoMo evidence-anchored streaming (task T031; plan 6.5): answer consistency of a system run.

The system run itself is an ordinary harness run on the streaming schedule:

    uv run python -m grace.eval.runner.harness.drive --engine configs/engines/grace.yaml \\
        --benchmark locomo --split dev --schedule streaming --history conv-26 --state-probe \\
        --backend client --base-url <chat endpoint> --embed-url <embedding endpoint> \\
        --experiment T031 --run-root "$PROJECT_ROOT/runs/T031/artifacts/<worker>"

`consistency` scores the v(q) and N answers of one completed streaming system run against the same
gold (`grace.eval.analysis.metrics.streaming`); `over-marking` replays the run's change sets with
the natural-staleness probe and counts over-marking at the run's read points; `rebuilds` counts
the run's own view maintenance (E018 part 2, D012 Log (38) (vi), (vii); described at the
functions). It copies the records it scores against (streaming
read tasks of the run's histories and tasks, messages, gold) into `<out>/records/`, so the analysis
reads run-directory files only, and writes `<out>/pairs.jsonl` and `<out>/consistency.json`. It is
an unregistered analysis (no scorer of `configs/common/scorers.yaml`), not a `score` run:

    uv run python -m grace.cli.streaming consistency --run <system RUN_DIR> --out <new dir>

    uv run python -m grace.cli.streaming over-marking --run <system RUN_DIR> --out <new dir>
    uv run python -m grace.cli.streaming rebuilds --run <system RUN_DIR> --out <new dir>

Development splits, and held-out splits after the preregistration tag; `--out` must be a new
directory under runs_root.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import yaml

from grace.cli import formal_locomo as fm
from grace.cli import staleness as probe_cli
from grace.config.paths import REPO_ROOT, shared_dir
from grace.context.memory.graph.changeset import ChangeSet
from grace.context.memory.graph.store import ClaimStore
from grace.context.views.staleness import make_strategy
from grace.context.views.staleness.base import compare
from grace.context.views.store import ViewStore
from grace.context.views.template_families import ViewConfig, load_families
from grace.eval.analysis.metrics import streaming as metric
from grace.eval.analysis.metrics.align import align, read_jsonl
from grace.eval.analysis.registered import bootstrap
from grace.eval.datasets.benchmarks.base import load_config
from grace.eval.datasets.benchmarks.locomo import STREAMING_SCHEDULE
from grace.eval.datasets.benchmarks.locomo_read_points import load_committed
from grace.eval.datasets.benchmarks.splits import load_split, split_open
from grace.eval.runner.harness.rundir import code_state, file_sha256
from grace.eval.runner.probes import natural_staleness as ns

SLUG = "locomo"


def write_jsonl(path: Path, rows) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")


def copy_records(run_dir: Path, resolved: dict[str, Any], out: Path) -> dict[str, Any]:
    """Write the records the run is scored against into `out/records/`; return data provenance."""
    if resolved.get("benchmark") != SLUG or resolved.get("read_tasks") != STREAMING_SCHEDULE:
        raise SystemExit(f"{run_dir}: not a LoCoMo streaming run (benchmark "
                         f"{resolved.get('benchmark')!r}, schedule {resolved.get('read_tasks')!r})")
    split = resolved["split"]
    config = load_config(SLUG)
    if not split_open(config.splits[split].kind):
        raise SystemExit(f"{SLUG}/{split} refused: development splits only "
                         "(held-out after the preregistration tag)")
    records = load_split(SLUG, split)
    histories = set(resolved["histories"])
    tasks = set(resolved["task_ids"]) if "task_ids" in resolved else None
    reads = [t.to_record() for t in records.schedules[STREAMING_SCHEDULE]
             if t.history_id in histories and (tasks is None or t.task_id in tasks)]
    task_ids = {r["task_id"] for r in reads}
    directory = out / "records"
    directory.mkdir(parents=True)
    write_jsonl(directory / STREAMING_SCHEDULE, reads)
    write_jsonl(directory / "histories.jsonl",
                (h.to_record() for h in records.histories if h.history_id in histories))
    write_jsonl(directory / "messages.jsonl",
                (m.to_record() for m in records.messages if m.history_id in histories))
    write_jsonl(directory / "gold.jsonl",
                (g.to_record() for g in records.gold if g.task_id in task_ids))
    read_points = config.options["streaming_read_points"]
    committed = load_committed(REPO_ROOT / read_points)
    separate = sorted(t for t in committed.get("reported_separately") or {}
                      if t in task_ids)
    (directory / "reported_separately.json").write_text(json.dumps(separate, indent=1) + "\n",
                                                        encoding="utf-8")
    return {"benchmark": SLUG, "split": split, "version": config.version,
            "manifest_sha256": config.manifest_sha256, "read_points": read_points}


def consistency(run_dir: Path, out: Path) -> dict[str, Any]:
    run_json = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    if run_json.get("status") != "completed":
        raise SystemExit(f"{run_dir}: run status {run_json.get('status')!r}, not completed")
    resolved = yaml.safe_load((run_dir / "resolved-config.yaml").read_text(encoding="utf-8"))
    out.mkdir(parents=True)
    data = copy_records(run_dir, resolved, out)
    records = out / "records"
    reads = read_jsonl(records / STREAMING_SCHEDULE)
    gold_rows = read_jsonl(records / "gold.jsonl")
    aligned = align(reads, read_jsonl(records / "messages.jsonl"), gold_rows,
                    read_jsonl(run_dir / "predictions.jsonl"))
    gold = {g["task_id"]: g for g in gold_rows}
    n_messages = {h["history_id"]: h["n_messages"]
                  for h in read_jsonl(records / "histories.jsonl")}
    separate = json.loads((records / "reported_separately.json").read_text(encoding="utf-8"))
    rows = metric.pair_rows(aligned, gold, n_messages, separate)
    write_jsonl(out / "pairs.jsonl", rows)
    code = code_state()
    result = {"analysis": "T031 streaming consistency (unregistered)",
              "system_run": {"run_id": run_json["run_id"], "path": run_dir.resolve().as_posix(),
                             "run_json_sha256": file_sha256(run_dir / "run.json"),
                             "engine_config": resolved.get("engine_config")},
              "code_sha": code.sha, "code_dirty": code.dirty, "data": data,
              "summary": metric.summarize(rows)}
    (out / "consistency.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


# ---------------------------------------------------------------------------------------------
# Over-marking at the read points (E018 part 2; D012 Log (38) (vi))
#
# The run's own change sets are replayed with the procedure of the natural-staleness probe
# (`grace.eval.runner.probes.natural_staleness`, E009): the same template views (six families,
# the view config of `configs/experiments/E018/staleness.yaml`), orientations and strategies
# (`ns.STRATEGIES`), the writer's vocabulary of the run. The probe compares adjacent versions;
# here an instance is one (read point, view): a read point is a version at which the run read
# (v(q) or N of some question), and a view enters when it was resident before that version.
# Between two read points the strategies see every change set and their marks accumulate per
# view; at a read point every view is re-queried (`full_check`) and compared with its state at
# the previous read point (the exact reference of `staleness.base.compare`). An instance is
# fresh when the reference finds neither answer nor citation staleness, and over-marked by a
# strategy when it is fresh and the strategy marked the view since the previous read point.
# Stale views are repaired at the read point (confirm on, template rendering), so the next
# comparison starts there. A stale view outside the sound candidate filter (`filter`) is a
# soundness violation (expected 0), as in the probe. No model is called.

# used_claims, used_claims_patterns, claim_pattern_filters, predicate_level (the probe's), and
# `filter`: the claim-pattern push without local filters (H2a's `claim_pattern`).
STRATEGIES_REPORTED = (*ns.REPORTED, "filter")
MAIN_STRATEGY = "claim_pattern_filters"    # push with local filters: the mark step of the main
                                           # configuration (`push_confirm`, local filters)


def changesets_by_version(records: Sequence[Mapping[str, Any]], history_id: str,
                          n_messages: int) -> list[ChangeSet]:
    """One change set per version 1..N: the run's (flushes commit only at some versions) and an
    empty one at every other version."""
    stored = {}
    for record in records:
        cs = ChangeSet.from_record(record)
        if cs.history_id != history_id or not 1 <= cs.version <= n_messages:
            raise ValueError(f"{history_id}: change set at version {cs.version} is outside the "
                             "history")
        if cs.version in stored:
            raise ValueError(f"{history_id}: two change sets at version {cs.version}")
        stored[cs.version] = cs
    return [stored.get(v) or ChangeSet(history_id, v) for v in range(1, n_messages + 1)]


def measure_read_points(history_id: str, changesets: Sequence[ChangeSet], messages: Sequence,
                        vocabulary, base: ViewConfig, orients: Sequence[ns.Orientation],
                        read_versions: Sequence[int]) -> dict[str, Any]:
    """Replay one history and count the (read point, view) instances (section comment)."""
    if [cs.version for cs in changesets] != list(range(1, len(messages) + 1)):
        raise ValueError(f"{history_id}: change sets must cover versions 1..{len(messages)}")
    points = set(read_versions)
    graph = ClaimStore(history_id)
    counts: Counter = Counter()
    violations: list[dict[str, Any]] = []
    stores, strategies, pending = [], [], []
    for o in orients:
        config = replace_config(base, o)
        store = ViewStore(history_id, config=config, families=load_families(o.families),
                          vocabulary=vocabulary)
        stores.append(store)
        strategies.append({name: make_strategy(s, store, **opts)
                           for name, (s, opts) in ns.STRATEGIES.items()})
        pending.append(defaultdict(set))       # view ID -> strategies that marked it
    for cs in changesets:
        graph.commit(cs)
        merged = bool(cs.entity_merges)
        for o, store, strats, marked in zip(orients, stores, strategies, pending, strict=True):
            views = store.views()
            for name, strategy in strats.items():
                for view_id in ns._marks(strategy, cs, views):
                    marked[view_id].add(name)
            if merged:
                for view in views:
                    marked[view.view_id].add("entity_merge")
            if cs.version in points:
                for view in views:
                    marks = marked.pop(view.view_id, set())
                    evaluation, _ = store.evaluate(view.view_id, graph, cs.version)
                    level = compare(view, evaluation).level
                    family = view.binding.family
                    key = (o.index, family)
                    counts[(*key, "instances")] += 1
                    if level == "none":
                        counts[(*key, "fresh")] += 1
                        for name in STRATEGIES_REPORTED:
                            counts[(*key, f"over_marked:{name}")] += name in marks
                    else:
                        counts[(*key, f"stale:{level}")] += 1
                        for name in STRATEGIES_REPORTED:
                            counts[(*key, f"missed:{name}")] += name not in marks
                        if "filter" not in marks and "entity_merge" not in marks:
                            violations.append({"version": cs.version, "view_id": view.view_id,
                                               "orientation": o.index, "level": level})
                        store.maintain(view.view_id, graph, cs.version, confirm=True,
                                       evaluation=evaluation)
                        counts[(*key, "repaired")] += 1
            store.materialise(graph, cs.version)
    return {"history_id": history_id, "read_points": len(points),
            "counts": {"|".join(map(str, k)): v for k, v in sorted(counts.items())},
            "soundness_violations": violations}


def replace_config(base: ViewConfig, o: ns.Orientation) -> ViewConfig:
    return replace(base, families=o.families,
                   speakers={"user": o.user, "assistant": o.assistant})


def totals(histories: Sequence[Mapping[str, Any]], name: str) -> dict[str, float]:
    """Per history: fresh instances and those over-marked by strategy `name`."""
    out: dict[str, float] = {}
    for h in histories:
        fresh = marked = 0
        for key, value in h["counts"].items():
            field = key.split("|")[2]
            fresh += value if field == "fresh" else 0
            marked += value if field == f"over_marked:{name}" else 0
        out[h["history_id"]] = (marked, fresh)
    return out


def over_marking_summary(histories: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Over-marking rate per strategy (over-marked / fresh instances, pooled) with the
    registered interval over conversations, and per conversation."""
    out: dict[str, Any] = {}
    for name in STRATEGIES_REPORTED:
        per = totals(histories, name)
        num = {h: float(v[0]) for h, v in per.items()}
        den = {h: float(v[1]) for h, v in per.items()}
        entry: dict[str, Any] = {
            "over_marked": int(sum(num.values())), "fresh": int(sum(den.values())),
            "per_history": {h: {"over_marked": int(num[h]), "fresh": int(den[h])}
                            for h in sorted(per)}}
        if sum(den.values()):
            entry["interval"] = bootstrap.ratio_interval(num, den, {h: h for h in den})
        out[name] = entry
    return out


def run_vocabularies(run_dir: Path, histories: Sequence[str],
                     vocabulary_run: Path | None = None) -> tuple[dict[str, dict], str]:
    """The writer's vocabulary per history: from the run's own snapshot
    (`snapshot/<history>/writer/writer.json`), or, given `vocabulary_run`, from that run's."""
    source = Path(vocabulary_run) if vocabulary_run is not None else Path(run_dir)
    missing = [h for h in histories
               if not (source / "snapshot" / h / "writer" / "writer.json").is_file()]
    if missing:
        raise SystemExit(f"{source}: no writer state for {missing}; a streaming run saves its "
                         "engine state only when made with a snapshot")
    return probe_cli._writer_vocabularies(source, histories), source.resolve().as_posix()


def check_streaming_run(run_dir: Path, root: Path | None = None
                        ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """A completed LoCoMo streaming system run. An E018 run must be what the driver builds on
    (`formal_locomo.check_upstream`): formal, committed code, the bound held-out data, in the
    formal run root (`root`, default the config's) and the first registered run of its
    streaming cell, so with post-run counts and no infrastructure failure; an E018 smoke run
    is checked in smoke mode and must have post-run counts without an infrastructure failure.
    A run of another experiment (development, e.g. T031) is only checked for its shape. Returns
    run.json, the resolved config and the record of the check."""
    run_dir = Path(run_dir)
    run_json = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    if run_json.get("status") != "completed":
        raise SystemExit(f"{run_dir}: run status {run_json.get('status')!r}, not completed")
    resolved = yaml.safe_load((run_dir / "resolved-config.yaml").read_text(encoding="utf-8"))
    if (run_json.get("stage") != "system" or resolved.get("benchmark") != SLUG
            or resolved.get("read_tasks") != STREAMING_SCHEDULE):
        raise SystemExit(f"{run_dir}: not a LoCoMo streaming system run")
    check: dict[str, Any] = {"run_id": run_json["run_id"], "path": run_dir.resolve().as_posix(),
                             "run_json_sha256": file_sha256(run_dir / "run.json")}
    if run_json.get("experiment") != fm.EXPERIMENT:
        return run_json, resolved, {**check, "check": "shape only (not an E018 run)"}
    smoke = (run_dir / fm.SMOKE_FILE).exists()
    try:
        if smoke:
            fm.check_upstream(run_dir, ("system",), smoke=True)
            if (fm._postrun(run_dir) or {}).get("infrastructure_failure") is not False:
                raise fm.FormalRunError(f"{run_dir}: no post-run counts, or an infrastructure "
                                        "failure")
        else:
            root = Path(root) if root else fm.run_root(fm.load_accuracy(), None)
            fm.check_upstream(run_dir, ("system",), smoke=False, root=root)
    except fm.FormalRunError as error:
        raise SystemExit(str(error)) from None
    if (fm.cell_of(run_dir) or {}).get("schedule") != fm.STREAMING:
        raise SystemExit(f"{run_dir}: not a run of a streaming cell")
    return run_json, resolved, {**check, "check": "E018 smoke run" if smoke else
                                "formal_locomo.check_upstream: the first registered run of "
                                "its streaming cell",
                                "postrun_sha256": file_sha256(run_dir / fm.POSTRUN)}


def over_marking(run_dir: Path, out: Path, *, vocabulary_run: Path | None = None,
                 views: Mapping[str, Any] | None = None,
                 root: Path | None = None) -> dict[str, Any]:
    run_dir = Path(run_dir)
    run_json, resolved, checked = check_streaming_run(run_dir, root)
    engine = resolved.get("engine") or {}
    if not (engine.get("params") or {}).get("views"):
        raise SystemExit(f"{run_dir}: the engine has no views; over-marking does not apply")
    split = resolved["split"]
    config = load_config(SLUG)
    if not split_open(config.splits[split].kind):
        raise SystemExit(f"{SLUG}/{split} refused: development splits only "
                         "(held-out after the preregistration tag)")
    histories = list(resolved["histories"])
    records = load_split(SLUG, split)
    messages: dict[str, list] = defaultdict(list)
    for m in records.messages:
        if m.history_id in histories:
            messages[m.history_id].append(m)
    for ms in messages.values():
        ms.sort(key=lambda m: m.version)
    # the run's message log (snapshot) is the split the replay reads, as for the E009 probe
    has_log = all((run_dir / "snapshot" / h / "log" / "messages.jsonl").is_file()
                  for h in histories)
    if has_log:
        try:
            probe_cli._check_log(run_dir, histories, messages)
        except ValueError as error:
            raise SystemExit(str(error)) from None
    elif vocabulary_run is None:
        raise SystemExit(f"{run_dir}: no message log in the snapshot")
    changesets: dict[str, list] = defaultdict(list)
    for r in read_jsonl(run_dir / "changesets.jsonl"):
        changesets[r["history_id"]].append(r)
    read_versions: dict[str, set[int]] = defaultdict(set)
    for r in read_jsonl(run_dir / "traces" / "read.jsonl"):
        read_versions[r["history_id"]].add(int(r["version"]))
    vocabularies, vocabulary_source = run_vocabularies(run_dir, histories, vocabulary_run)
    views = views or yaml.safe_load(
        (REPO_ROOT / "configs/experiments/E018/staleness.yaml").read_text())["views"]
    base = probe_cli.view_config(views)
    out.mkdir(parents=True)
    results = []
    for h in histories:
        vocabulary = ns.vocabulary_from(vocabularies[h], f"streaming-{h}")
        orients = ns.orientations(probe_cli.speakers_of(messages[h]), None)
        results.append(measure_read_points(
            h, changesets_by_version(changesets[h], h, len(messages[h])), messages[h],
            vocabulary, base, orients, sorted(read_versions[h])))
    write_jsonl(out / "histories.jsonl", results)
    code = code_state()
    result = {"analysis": "streaming over-marking at read points (E018 part 2; D012 Log (38) "
                          "(vi); replay of the run's change sets with the E009 probe procedure)",
              "system_run": {**checked,
                             "changesets_sha256": file_sha256(run_dir / "changesets.jsonl"),
                             "engine_config": resolved.get("engine_config")},
              "message_log_checked": has_log,
              "instances": "the replay's template views (configs/experiments/E018/"
                           "staleness.yaml, one store per orientation, repaired whenever the "
                           "reference finds staleness: the E009 procedure), not the engine's "
                           "own resident views",
              "vocabulary_source": vocabulary_source, "views": dict(views),
              "strategies": {k: {"strategy": s, **o} for k, (s, o) in ns.STRATEGIES.items()},
              "main_strategy": MAIN_STRATEGY,
              "bootstrap": {"routine": "grace.eval.analysis.registered.bootstrap.ratio_interval",
                            "cluster": "conversation", "seed": bootstrap.SEED,
                            "resamples": bootstrap.RESAMPLES},
              "code_sha": code.sha, "code_dirty": code.dirty,
              "read_points": sum(r["read_points"] for r in results),
              "soundness_violations": sum(len(r["soundness_violations"]) for r in results),
              "summary": over_marking_summary(results)}
    (out / "over-marking.json").write_text(json.dumps(result, indent=2) + "\n",
                                           encoding="utf-8")
    return result


# ---------------------------------------------------------------------------------------------
# Rebuilds (D012 Log (38) (vii))


def rebuild_counts(run_dir: Path, root: Path | None = None) -> dict[str, Any]:
    """The run's own view maintenance: read-time staleness decisions by decision and action
    (`traces/read.jsonl`), write-time stale marks by level and trigger (`traces/write.jsonl`),
    and the model calls of view rendering (`calls.jsonl`, call type `render`). Views are
    rendered by template in the main configuration, so a rebuild costs no LLM token; the count
    of render calls checks that."""
    run_dir = Path(run_dir)
    _, _, checked = check_streaming_run(run_dir, root)
    decisions: Counter = Counter()
    per_history: dict[str, Counter] = defaultdict(Counter)
    reads = 0
    for r in read_jsonl(run_dir / "traces" / "read.jsonl"):
        reads += 1
        for d in r.get("staleness_decisions") or []:
            decisions[(d["decision"], d["action"])] += 1
            per_history[r["history_id"]][d["action"]] += 1
    marks: Counter = Counter()
    for w in read_jsonl(run_dir / "traces" / "write.jsonl"):
        for m in w.get("stale_marks") or []:
            marks[(m.get("level"), w.get("trigger", "write"))] += 1
    render = [c for c in read_jsonl(run_dir / "calls.jsonl") if c.get("call_type") == "render"]
    resolved = yaml.safe_load((run_dir / "resolved-config.yaml").read_text(encoding="utf-8"))
    return {"run_id": checked["run_id"], "system_run": checked,
            "engine_config": resolved.get("engine_config"), "reads": reads,
            "decisions": {f"{d}|{a}": n for (d, a), n in sorted(decisions.items())},
            "rebuilds": sum(n for (_, a), n in decisions.items() if a == "rebuild"),
            "patches": sum(n for (_, a), n in decisions.items() if a == "patch"),
            "per_history": {h: dict(c) for h, c in sorted(per_history.items())},
            "stale_marks": {f"{lv}|{t}": n for (lv, t), n in sorted(marks.items(),
                                                                     key=str)},
            "render_calls": len(render),
            "rebuild_llm_tokens": sum(int(c.get("input_tokens") or 0)
                                      + int(c.get("output_tokens") or 0) for c in render),
            "note": "0 LLM tokens by construction when the views are rendered by template "
                    "(configs/views/default.yaml, rendering.mode: template); render_calls "
                    "checks it"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    cons = sub.add_parser("consistency", help="score v(q) and N answers of a streaming run")
    cons.add_argument("--run", type=Path, required=True, help="completed system RUN_DIR")
    cons.add_argument("--out", type=Path, required=True, help="new directory under runs_root")
    om = sub.add_parser("over-marking", help="over-marking at the read points of a GRACE run")
    om.add_argument("--run", type=Path, required=True, help="completed system RUN_DIR")
    om.add_argument("--out", type=Path, required=True, help="new directory under runs_root")
    om.add_argument("--vocabulary-run", type=Path, default=None,
                    help="take the writer vocabulary from this run's snapshot")
    om.add_argument("--root", type=Path, default=None,
                    help="formal run root of an E018 run (default: the config's)")
    rb = sub.add_parser("rebuilds", help="view maintenance counts of a streaming run")
    rb.add_argument("--run", type=Path, required=True, help="completed system RUN_DIR")
    rb.add_argument("--out", type=Path, required=True, help="new directory under runs_root")
    rb.add_argument("--root", type=Path, default=None,
                    help="formal run root of an E018 run (default: the config's)")
    args = parser.parse_args(argv)
    runs = shared_dir("runs_root").resolve()
    out = args.out.resolve()
    if runs not in out.parents:
        parser.error(f"--out must lie under {runs}")
    if out.exists():
        parser.error(f"{out} exists; every invocation writes a new directory")
    if args.command == "over-marking":
        result = over_marking(args.run, out, vocabulary_run=args.vocabulary_run,
                              root=args.root)
        print(json.dumps({k: {"over_marked": v["over_marked"], "fresh": v["fresh"]}
                          for k, v in result["summary"].items()}, indent=1))
        print(out)
        return 0
    if args.command == "rebuilds":
        result = rebuild_counts(args.run, args.root)
        out.mkdir(parents=True)
        (out / "rebuilds.json").write_text(json.dumps(result, indent=2) + "\n",
                                           encoding="utf-8")
        print(json.dumps({k: result[k] for k in ("rebuilds", "patches", "render_calls")}))
        print(out)
        return 0
    result = consistency(args.run, out)
    print(json.dumps(result["summary"]["all"], indent=1))
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
