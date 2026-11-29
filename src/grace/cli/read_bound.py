"""E009 supplement: the read-point bound (stage `probe`, CPU only, no model call).

    uv run python -m grace.cli.read_bound --config configs/experiments/E009-read-point-bound.yaml \\
        --input <key of the config's `inputs` table> [--processes N]

For every read of the named read runs of the main configuration, the view the read hit (the
engine's `view_hits` in `traces/read.jsonl`) is checked for answer and citation staleness at the
read version under the two citation-based strategies, against read-time re-query
(`grace.eval.runner.probes.read_point_staleness`). The change sets are replayed from each read
run's upstream ingest run (whose `run.json` checksum must match the one the read run recorded).
Writes `reads.jsonl` (one record per read with its hits), `histories.jsonl` (per history: read
version, invalidation versions, stale resident views at the read) and `bound.json` (totals and
bootstrap intervals over histories; `grace.eval.analysis.metrics.read_point_bound`).
`n_records`: reads. Development splits only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shlex
import sys
import traceback
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import yaml

from grace.cli.staleness import (
    _check_log,
    load_records,
    load_upstream,
    start_run,
    view_config,
    write_jsonl,
)
from grace.config.paths import shared_dir
from grace.context.memory.graph.changeset import ChangeSet
from grace.context.memory.graph.vocabulary import load_vocabulary
from grace.context.pipeline.update.validate import LocalVocabulary
from grace.eval.analysis.metrics import read_point_bound as metrics
from grace.eval.runner.harness import drive, rundir
from grace.eval.runner.probes import read_point_staleness as rp

KEYS = ("experiment", "seed", "run_worker", "benchmarks", "inputs", "views", "processes",
        "intervals")


def load_config(path: Path) -> dict[str, Any]:
    config = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if missing := [k for k in KEYS if k not in config]:
        raise ValueError(f"{path}: missing keys {missing}")
    if config["experiment"] != "E009":
        raise ValueError(f"{path}: the read-point bound belongs to E009")
    return config


def load_read_run(run_dir: Path) -> tuple[dict[str, Any], Path, list[dict[str, Any]]]:
    """A completed read run, its upstream ingest directory (checksum-verified) and its traces."""
    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    if run.get("stage") != "read" or run.get("status") != "completed":
        raise ValueError(f"{run_dir}: not a completed read run")
    (up,) = run["upstream"]
    ingest = Path(up["path"])
    if rundir.file_sha256(ingest / "run.json") != up["run_json_sha256"]:
        raise ValueError(f"{run_dir}: the upstream ingest's run.json changed since the read")
    with (run_dir / "traces" / "read.jsonl").open(encoding="utf-8") as handle:
        traces = [json.loads(line) for line in handle if line.strip()]
    return run, ingest, traces


def _replay_one(args: Mapping[str, Any]) -> dict[str, Any]:
    """Process-pool worker: replay one history; plain data in and out."""
    config = view_config(args["views"])
    changesets = [ChangeSet.from_record(r) for r in args["changesets"]]
    reads = [rp.ReadPoint(r["read_id"], tuple(r["view_hits"])) for r in args["reads"]]
    local = LocalVocabulary.from_record(load_vocabulary(), args["writer_vocabulary"])
    out = rp.replay_history(args["history_id"], changesets, local.seed, config, reads,
                            args["version"], vocabularies=local.at)
    reads_out = [{"benchmark": args["benchmark"], "read_run": args["read_run"], **r}
                 for r in out.reads]
    return {"reads": reads_out,
            "history": {"benchmark": args["benchmark"], "history_id": out.history_id,
                        "read_run": args["read_run"], "version": out.version,
                        "reads": len(out.reads), "resident": out.resident,
                        "invalidation_versions_global_rule": out.invalidation_versions,
                        "invalidations": out.invalidations,
                        "vocabulary_rule_violations": out.vocabulary_rule_violations,
                        "resident_view_ids_sha256": hashlib.sha256(
                            "\n".join(out.resident_view_ids).encode("utf-8")).hexdigest(),
                        "snapshot_views_match": args["snapshot_views"] == out.resident_view_ids,
                        "seconds": round(out.seconds, 3)}}


def writer_vocabulary(ingest: Path, history_id: str) -> dict[str, Any]:
    """The writer's local vocabulary record of one history (labels the view store follows)."""
    path = ingest / "snapshot" / history_id / "writer" / "writer.json"
    return json.loads(path.read_text(encoding="utf-8"))["vocabulary"]


def snapshot_view_ids(ingest: Path, history_id: str) -> list[str]:
    """View IDs of the ingest snapshot's resident store (replay check)."""
    path = ingest / "snapshot" / history_id / "views" / "views.jsonl"
    with path.open(encoding="utf-8") as handle:
        return sorted(json.loads(line)["view"]["view_id"] for line in handle if line.strip())


def run(config_path: Path, key: str, *, processes: int | None = None,
        command: str | None = None) -> Path:
    config = load_config(config_path)
    if key not in config["inputs"]:
        raise ValueError(f"{config_path}: no input {key!r} (have {sorted(config['inputs'])})")
    spec = config["inputs"][key]
    benchmark = spec["benchmark"]
    read_dirs = [shared_dir("runs_root") / p for p in spec["read_runs"]]
    loaded = [load_read_run(d) for d in read_dirs]
    records, by_history, data = load_records(config, benchmark)
    jobs, upstream = [], []
    for (read_run, ingest, traces), d in zip(loaded, read_dirs, strict=True):
        up = load_upstream(ingest)
        if up.kind != "writer_ingest" or up.benchmark != benchmark:
            raise ValueError(f"{ingest}: expected a {benchmark} writer ingest")
        _check_log(up.run_dir, up.histories, by_history)
        upstream.append({"run_id": read_run["run_id"], "stage": "read", "path": d.as_posix(),
                         "run_json_sha256": rundir.file_sha256(d / "run.json")})
        upstream.append(up.record())
        for h, (version, reads) in rp.reads_by_history(traces).items():
            jobs.append({"history_id": h, "benchmark": benchmark, "read_run": read_run["run_id"],
                         "version": version, "changesets": up.changesets[h],
                         "reads": [{"read_id": r.read_id, "view_hits": list(r.view_hits)}
                                   for r in reads],
                         "views": config["views"],
                         "writer_vocabulary": writer_vocabulary(ingest, h),
                         "snapshot_views": snapshot_view_ids(ingest, h)})
    if len({j["history_id"] for j in jobs}) != len(jobs):
        raise ValueError("read runs share histories")
    processes = processes or int(config["processes"])
    resolved = {"stage": "probe", "experiment": "E009", "analysis": "read-point bound",
                "config": drive.repo_relative(config_path), "input": key,
                "benchmark": benchmark, "split": config["benchmarks"][benchmark]["split"],
                "read_runs": [r["run_id"] for r, _, _ in loaded],
                "histories": sorted(j["history_id"] for j in jobs), "views": config["views"],
                "view_vocabulary": "the writer's vocabulary in force at each version (labels "
                                   "from snapshot/<history>/writer/writer.json); per-predicate "
                                   "invalidation (ViewStore.note_changeset, 2026-11-29)",
                "arms": list(rp.ARMS), "intervals": config["intervals"],
                "processes": processes}
    run_dir, run_json = start_run(config_path, resolved, "probe", data, int(config["seed"]),
                                  "cpu", upstream, command, config)
    log = (run_dir / "run.log").open("a", encoding="utf-8")
    failure, n = None, 0
    try:
        (run_dir / "calls.jsonl").touch()
        (run_dir / "traces").mkdir()
        reads, histories = [], []
        with ProcessPoolExecutor(max_workers=processes) as pool:
            futures = [pool.submit(_replay_one, job) for job in jobs]
            for future in as_completed(futures):
                out = future.result()
                reads += out["reads"]
                histories.append(out["history"])
                n += len(out["reads"])
                log.write(f"{rundir.utc_now()} {out['history']['history_id']}: "
                          f"{len(out['reads'])} reads in {out['history']['seconds']} s\n")
                log.flush()
        reads.sort(key=lambda r: (r["history_id"], r["read_id"]))
        histories.sort(key=lambda h: h["history_id"])
        with (run_dir / "reads.jsonl").open("w", encoding="utf-8") as handle:
            for r in reads:
                write_jsonl(handle, r)
        with (run_dir / "histories.jsonl").open("w", encoding="utf-8") as handle:
            for h in histories:
                write_jsonl(handle, h)
        bound = metrics.summarise(reads, histories, rp.ARMS)
        iv = config["intervals"]
        for b, value in metrics.intervals(reads, rp.ARMS, resamples=int(iv["resamples"]),
                                          seed=int(iv["seed"]), level=float(iv["level"]),
                                          min_histories=int(iv["min_histories"])).items():
            bound[b]["intervals"] = value
        mismatched = [h["history_id"] for h in histories if not h["snapshot_views_match"]]
        bound[benchmark]["snapshot_view_mismatches"] = mismatched
        rule = sum(len(h["vocabulary_rule_violations"]) for h in histories)
        bound[benchmark]["vocabulary_rule_violations"] = rule
        bound[benchmark]["invalidation_events"] = {
            "per_predicate_rule": sum(len(h["invalidations"]) for h in histories),
            "global_rule_versions": sum(len(h["invalidation_versions_global_rule"])
                                        for h in histories)}
        (run_dir / "bound.json").write_text(json.dumps(bound, indent=2, sort_keys=True) + "\n",
                                            encoding="utf-8")
        expected = sum(len(t) for _, _, t in loaded)
        if n != expected:
            failure = f"{n} of {expected} reads measured"
        elif mismatched:
            failure = f"replayed views differ from the ingest snapshot in {mismatched[:5]}"
        elif rule:
            failure = f"{rule} views left valid at a vocabulary change changed family"
    except Exception as exc:  # noqa: BLE001 - recorded as the run's failure
        failure = f"{type(exc).__name__}: {exc}"
        log.write(traceback.format_exc())
    finally:
        log.close()
        run_json.finish(n, failure)
    return run_dir


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grace.cli.read_bound",
                                     description=__doc__.split("\n\n")[0])
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--input", required=True, help="a key of the config's `inputs` table")
    parser.add_argument("--processes", type=int)
    args = parser.parse_args(argv)
    command = " ".join(shlex.quote(a) for a in ["python", "-m", "grace.cli.read_bound",
                                                *(argv if argv is not None else sys.argv[1:])])
    run_dir = run(args.config, args.input, processes=args.processes, command=command)
    status = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    print(f"{run_dir}: {status['status']}" + (f" ({status['failure']})"
                                             if status["failure"] else ""))
    return 0 if status["status"] == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
