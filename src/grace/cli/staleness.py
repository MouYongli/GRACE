"""E002 and E009, natural staleness distribution (plan 6.5): extraction and measurement.

    uv run python -m grace.cli.staleness extract \\
        --config configs/experiments/E002-rough-staleness-distribution.yaml --benchmark locomo \\
        --base-url http://127.0.0.1:8121/v1 [--base-url ...]
    uv run python -m grace.cli.staleness measure --config <config> --upstream <run dir> \\
        [--upstream <run dir> ...] | --input <key of the config's upstream table>
    uv run python -m grace.cli.staleness locomo-final \\
        --config configs/experiments/E009-natural-staleness-distribution.yaml \\
        --corrections <human export JSONL>

- `extract` (stage `ingest`, E002 only): every message of the benchmark's development split is
  read by one extraction call (`grace.eval.runner.probes.natural_extract`; prompt
  `extract-claims-rough`, the model pin of the config, every call through
  `grace.llm.client.ChatClient`). Histories run in parallel, the messages of one history in
  version order. Several `--base-url` values spread histories over servers of the same model.
  Writes the contract's `calls.jsonl`, `changesets.jsonl`, `traces/write.jsonl` and `snapshot/`
  (the claim graph of every history, committed through `ClaimStore`, which checks every change
  set), plus `extractions.jsonl` (raw output, parse status and mapping notes per message) and
  `vocabulary.jsonl` (the run-local predicate table per history). `n_records`: messages.
- `measure` (stage `probe`, CPU only, no model call): replays the change sets of one or more
  upstream runs of one benchmark and re-queries the template views after every message
  (`grace.eval.runner.probes.natural_staleness`). Upstream kinds (`load_upstream`): an E002
  `extract` run (E002), a GRACE harness ingest run with the writer's local vocabulary, and a
  corrected extraction written by `grace.cli.annotate.locomo_correction apply` (E009). Writes
  `events.jsonl` (one record per stale, typed or marked (message, view) pair), `histories.jsonl`
  (counters per history), `distribution.json` (totals, and for E009 bootstrap intervals over
  histories; `grace.eval.analysis.metrics.natural_staleness`) and `audit-sample.tsv` (typed
  staleness events drawn for a later human audit). `n_records`: messages.
- `locomo-final` (E009): `locomo_correction apply --require-complete` on the human export (no
  agent fallback), then `measure` on the corrected run.

Development splits only.
"""

from __future__ import annotations

import argparse
import json
import random
import shlex
import sys
import threading
import traceback
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import yaml

from grace.config.paths import REPO_ROOT, project_root, shared_dir
from grace.context.memory.graph.changeset import ChangeSet
from grace.context.memory.graph.store import ClaimStore
from grace.context.memory.graph.vocabulary import load_vocabulary
from grace.context.pipeline.update.validate import LocalVocabulary
from grace.context.views.template_families import load_view_config
from grace.eval.analysis.metrics.natural_staleness import TYPES, intervals, summarise
from grace.eval.datasets.benchmarks.base import load_config
from grace.eval.datasets.benchmarks.splits import load_split, split_open
from grace.eval.runner.harness import drive, rundir
from grace.eval.runner.probes import natural_extract as nx
from grace.eval.runner.probes import natural_staleness as ns
from grace.llm.client import ChatClient, Endpoint, LLMCallFailed
from grace.llm.prompts import load_pinned
from grace.llm.records import CallContext, CallLedger
from grace.llm.tokens import HFTokenCounter, TokenizerPin, locate_snapshot

EXPERIMENT = "E002"
WORKER = "manager"
KEYS = ("experiment", "seed", "benchmarks", "extraction", "views", "measurement",
        "decision_rule", "audit_sample")
# Experiments this driver measures, with their config keys and the upstream kinds `measure`
# accepts (see `load_upstream`). E002 extracts with its own one-off prompt; E009 measures the
# graphs of GRACE's writer (shared ingest runs) and the hand-corrected LoCoMo extraction.
EXPERIMENTS: dict[str, dict[str, Any]] = {
    "E002": {"keys": KEYS, "upstream": ("rough_extraction",)},
    "E009": {"keys": ("experiment", "seed", "run_worker", "benchmarks", "upstream", "views",
                      "measurement", "decision_rule", "audit_sample", "intervals"),
             "upstream": ("writer_ingest", "corrected_extraction")},
}
PROMPTS = REPO_ROOT / "configs" / "common" / "prompts.yaml"
MAX_FAILED_SHARE = 0.02     # an extraction run with more failed calls than this is `failed`


def load_experiment(path: Path) -> dict[str, Any]:
    config = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    experiment = config.get("experiment")
    if experiment not in EXPERIMENTS:
        raise ValueError(f"{path}: experiment must be one of {sorted(EXPERIMENTS)}")
    if missing := [k for k in EXPERIMENTS[experiment]["keys"] if k not in config]:
        raise ValueError(f"{path}: missing keys {missing}")
    return config


def run_root(config: Mapping[str, Any] | None = None) -> Path:
    experiment = config["experiment"] if config else EXPERIMENT
    worker = (config or {}).get("run_worker", WORKER)
    return shared_dir("runs_root") / experiment / "artifacts" / worker


def write_jsonl(handle, record: Mapping[str, Any]) -> None:
    handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def load_records(config: Mapping[str, Any], benchmark: str):
    spec = config["benchmarks"][benchmark]
    bc = load_config(benchmark)
    if not split_open(bc.splits[spec["split"]].kind):
        raise ValueError(f"{config['experiment']} reads development splits only "
                         "(held-out after the preregistration tag)")
    records = load_split(benchmark, spec["split"], config=bc)
    data = [{"benchmark": benchmark, "version": bc.version,
             "manifest_sha256": bc.manifest_sha256, "split": spec["split"],
             "path": bc.source_dir(project_root()).resolve().as_posix()}]
    by_history: dict[str, list] = defaultdict(list)
    for m in records.messages:
        by_history[m.history_id].append(m)
    for messages in by_history.values():
        messages.sort(key=lambda m: m.version)
        if [m.version for m in messages] != list(range(1, len(messages) + 1)):
            raise ValueError(f"{messages[0].history_id}: message versions are not 1..N")
    return records, by_history, data


def speakers_of(messages: Sequence) -> list[str]:
    return list(dict.fromkeys(m.speaker for m in messages if m.speaker))


def participants(spec: Mapping[str, Any], messages: Sequence) -> str:
    if spec["roles"] is not None:
        return spec["participants"]
    a, b = speakers_of(messages)
    return spec["participants"].format(a=a, b=b)


def start_run(config_path: Path, resolved: Mapping[str, Any], stage: str, data, seed: int,
              device: str, upstream: list[dict[str, Any]], command: str | None,
              config: Mapping[str, Any] | None = None):
    code = rundir.code_state()
    experiment = config["experiment"] if config else EXPERIMENT
    run_dir = rundir.create(run_root(config), experiment)
    (run_dir / "resolved-config.yaml").write_text(
        yaml.safe_dump(dict(resolved), sort_keys=True, allow_unicode=True), encoding="utf-8")
    run = rundir.RunJson(run_dir, {
        "run_id": run_dir.name, "experiment": experiment, "stage": stage, "upstream": upstream,
        "code_sha": code.sha, "code_dirty": code.dirty,
        "config_path": drive.repo_relative(config_path),
        "config_sha256": rundir.file_sha256(run_dir / "resolved-config.yaml"),
        "resources_sha256": rundir.resources_sha256(), "data": data,
        "project_root": project_root().as_posix(), "seed": seed,
        "command": command or " ".join(shlex.quote(a) for a in sys.argv),
        "environment": rundir.environment(device)})
    return run_dir, run


# ---------------------------------------------------------------------------------------------
# extract (stage ingest)


def extract(config_path: Path, benchmark: str, base_urls: Sequence[str], *,
            histories: Sequence[str] | None = None, workers: int | None = None,
            serving: Mapping[str, Any] | None = None, command: str | None = None) -> Path:
    config = load_experiment(config_path)
    if config["experiment"] != EXPERIMENT:
        raise ValueError(f"{config_path}: `extract` is the one-off extraction of {EXPERIMENT}")
    spec, ex = config["benchmarks"][benchmark], config["extraction"]
    records, by_history, data = load_records(config, benchmark)
    chosen = [h for h in records.histories if histories is None or h.history_id in histories]
    if histories is not None and len(chosen) != len(set(histories)):
        raise ValueError(f"unknown histories in {histories}")
    model_path = REPO_ROOT / ex["model_config"]
    model = yaml.safe_load(model_path.read_text(encoding="utf-8"))
    pin = TokenizerPin.from_file(model_path)
    counter = HFTokenCounter(pin, locate_snapshot(pin))
    prompt = load_pinned(ex["prompt"], PROMPTS)
    seed_vocabulary = load_vocabulary()
    settings = nx.Settings(**{k: ex[k] for k in (
        "message_chars", "earlier_messages", "earlier_chars", "max_claims", "max_predicates",
        "recent_versions")})
    workers = workers or int(ex["workers"])
    resolved = {"stage": "ingest", "experiment": EXPERIMENT,
                "config": drive.repo_relative(config_path), "benchmark": benchmark,
                "split": spec["split"], "histories": [h.history_id for h in chosen],
                "partial": histories is not None, "participants": spec["participants"],
                "roles": spec["roles"], "extraction": {**ex, "workers": workers},
                "settings": vars(settings), "prompt_sha256": prompt.sha256,
                "seed_vocabulary": seed_vocabulary.version,
                "model": {"model_config": ex["model_config"], "served_name": model["served_name"],
                          "label": f"{pin.hf_repo}@{pin.revision}", "thinking": model["thinking"],
                          "base_urls": list(base_urls), "serving": dict(serving or {})}}
    run_dir, run = start_run(config_path, resolved, "ingest", data, int(config["seed"]),
                             "cpu (model on the serving endpoints)", [], command)
    log = (run_dir / "run.log").open("a", encoding="utf-8")
    ledger = CallLedger(run_dir / "calls.jsonl", run_dir.name)
    ledger.path.touch()
    clients = [ChatClient(Endpoint.for_model(pin, url, model["served_name"]), ledger, counter,
                          max_attempts=int(ex["max_attempts"])) for url in base_urls]
    decoding = dict(ex["decoding"])
    lock = threading.Lock()
    progress = Counter()
    n_messages = sum(len(by_history[h.history_id]) for h in chosen)

    def say(text: str) -> None:
        with lock:
            log.write(f"{rundir.utc_now()} {text}\n")
            log.flush()

    def validate(text: str) -> str | None:
        """The parse error, so that the ledger records invalid output as `invalid_output`."""
        try:
            nx.parse_output(text)
        except nx.ExtractionError as exc:
            return str(exc)
        return None

    def make_chat(client: ChatClient, history_id: str):
        def chat(messages, version: int):
            context = CallContext("extract", "write", history_id, None, version)
            try:
                result = client.chat(messages, context, prompt_sha256=prompt.sha256,
                                     decoding=decoding, validate=validate)
            except LLMCallFailed as exc:
                return None, "failed", str(exc), [r.call_id for r in exc.records]
            return (result.text, result.status, result.error,
                    [r.call_id for r in result.records])
        return chat

    def on_message(history_id: str, version: int, status: str) -> None:
        with lock:
            progress[status] += 1
            done = sum(progress.values())
            if progress["failed"] > max(50, MAX_FAILED_SHARE * n_messages):
                raise RuntimeError(f"{progress['failed']} failed extraction calls; aborting")
        if done % 500 == 0:
            say(f"{done}/{n_messages} messages; status {dict(progress)}")

    def one(i: int, history):
        messages = by_history[history.history_id]
        result = nx.extract_history(
            history, messages, make_chat(clients[i % len(clients)], history.history_id), prompt,
            seed_vocabulary, participants=participants(spec, messages), settings=settings,
            on_message=on_message)
        store = ClaimStore(history.history_id)
        for cs in result.changesets:
            store.commit(cs)
        files = store.save(run_dir / "snapshot" / history.history_id)
        return result, store.head, files

    failure, n = None, 0
    manifest = []
    try:
        (run_dir / "traces").mkdir()
        with (run_dir / "changesets.jsonl").open("w", encoding="utf-8") as cfile, \
                (run_dir / "extractions.jsonl").open("w", encoding="utf-8") as xfile, \
                (run_dir / "traces" / "write.jsonl").open("w", encoding="utf-8") as tfile, \
                (run_dir / "vocabulary.jsonl").open("w", encoding="utf-8") as vfile, \
                ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(one, i, h): h.history_id for i, h in enumerate(chosen)}
            for future in as_completed(futures):
                result, head, files = future.result()
                for cs in result.changesets:
                    cfile.write(cs.to_json() + "\n")
                for record in result.records:
                    write_jsonl(xfile, record)
                for record in result.traces:
                    write_jsonl(tfile, record)
                write_jsonl(vfile, {"history_id": result.history_id,
                                    "predicates": result.vocabulary})
                for handle in (cfile, xfile, tfile, vfile):
                    handle.flush()
                n += len(result.changesets)
                manifest.append({"history_id": result.history_id, "version": head, "files": [
                    {"path": Path(f).relative_to(run_dir / "snapshot").as_posix(),
                     "sha256": rundir.file_sha256(Path(f))} for f in files]})
                say(f"history {result.history_id} done: {len(result.changesets)} messages, "
                    f"status {dict(result.status)}")
        (run_dir / "snapshot" / "manifest.json").write_text(json.dumps(
            {"histories": sorted(manifest, key=lambda h: h["history_id"])}, indent=2) + "\n",
            encoding="utf-8")
        if n != n_messages:
            failure = f"{n} of {n_messages} messages extracted"
        elif progress["failed"] > MAX_FAILED_SHARE * n_messages:
            failure = f"{progress['failed']} failed calls exceed {MAX_FAILED_SHARE:.0%}"
        say(f"finished: {n} messages, status {dict(progress)}")
    except Exception as exc:  # noqa: BLE001 - recorded as the run's failure
        failure = f"{type(exc).__name__}: {exc}"
        log.write(traceback.format_exc())
    finally:
        log.close()
        if failure is None and histories is not None:
            failure = "partial: a subset of histories (smoke test, not a formal run)"
        run.finish(n, failure)
    return run_dir


# ---------------------------------------------------------------------------------------------
# measure (stage probe)


@dataclass
class Upstream:
    """The change sets of one upstream run, whatever wrote them (`load_upstream`)."""

    kind: str                 # rough_extraction | writer_ingest | corrected_extraction
    run_dir: Path
    run: dict[str, Any]
    benchmark: str
    histories: list[str]
    changesets: dict[str, list[dict[str, Any]]]
    vocabularies: dict[str, dict[str, dict[str, Any]]]   # history -> predicate -> {exclusive}
    notes: dict[str, Any] = field(default_factory=dict)

    def record(self) -> dict[str, Any]:
        return {"run_id": self.run["run_id"], "stage": self.run["stage"],
                "path": self.run_dir.as_posix(),
                "run_json_sha256": rundir.file_sha256(self.run_dir / "run.json")}


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    with Path(path).open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _by_history(records: Sequence[Mapping[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        out[record["history_id"]].append(dict(record))
    return out


def _writer_vocabularies(run_dir: Path, histories: Sequence[str]
                         ) -> dict[str, dict[str, dict[str, Any]]]:
    """Per history, the seed vocabulary plus every predicate the writer added (snapshot
    `writer/writer.json`). A predicate's exclusivity is fixed when it is added and never changes,
    and no claim uses it before, so the final table answers every version's lookups."""
    seed = load_vocabulary()
    out = {}
    for h in histories:
        state = json.loads((run_dir / "snapshot" / h / "writer" / "writer.json")
                           .read_text(encoding="utf-8"))
        local = LocalVocabulary.from_record(seed, state["vocabulary"])
        out[h] = {p: {"exclusive": spec.exclusive}
                  for p, spec in local.current.predicates.items()}
    return out


def _check_log(run_dir: Path, histories: Sequence[str], by_history: Mapping[str, Sequence]
               ) -> None:
    """The ingest's message log must be the benchmark split the measurement reads."""
    for h in histories:
        path = run_dir / "snapshot" / h / "log" / "messages.jsonl"
        logged = [r["message_id"] for r in _read_jsonl(path)]
        if logged != [m.message_id for m in by_history[h]]:
            raise ValueError(f"{run_dir.name}/{h}: message log differs from the benchmark split")


def load_upstream(upstream_dir: Path) -> Upstream:
    """Read one completed upstream run. Three kinds are recognised:

    - `rough_extraction`: an E002 `extract` run (stage `ingest`, `vocabulary.jsonl`);
    - `writer_ingest`: a harness ingest run of GRACE (stage `ingest`, `snapshot/<history>/writer/
      writer.json` with the writer's local vocabulary), e.g. the shared E007 ingests;
    - `corrected_extraction`: a run of `grace.cli.annotate.locomo_correction apply` (stage
      `probe`, upstream: a writer ingest), whose change sets replace the ingest's; vocabulary,
      benchmark and history list come from that ingest.
    """
    run_dir = Path(upstream_dir).resolve()
    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    if run.get("status") != "completed":
        raise ValueError(f"{run_dir}: upstream run is not completed")
    resolved = yaml.safe_load((run_dir / "resolved-config.yaml").read_text("utf-8"))
    changesets = _by_history(_read_jsonl(run_dir / "changesets.jsonl"))
    if run["stage"] == "ingest" and (run_dir / "vocabulary.jsonl").exists():
        if run["experiment"] != EXPERIMENT:
            raise ValueError(f"{run_dir}: a rough extraction must be an {EXPERIMENT} run")
        vocabularies = {r["history_id"]: r["predicates"]
                        for r in _read_jsonl(run_dir / "vocabulary.jsonl")}
        return Upstream("rough_extraction", run_dir, run, resolved["benchmark"],
                        list(resolved["histories"]), changesets, vocabularies)
    if run["stage"] == "ingest":
        histories = list(resolved["histories"])
        if missing := [h for h in histories
                       if not (run_dir / "snapshot" / h / "writer" / "writer.json").exists()]:
            raise ValueError(f"{run_dir}: no writer state for histories {missing[:5]}")
        merges = sum(len(r.get("entity_merges") or ()) for rs in changesets.values()
                     for r in rs)
        return Upstream("writer_ingest", run_dir, run, resolved["benchmark"], histories,
                        changesets, _writer_vocabularies(run_dir, histories),
                        {"entity_merges": merges})
    if run["stage"] == "probe" and "ingest_run_id" in resolved:
        (parent,) = run["upstream"]
        ingest = load_upstream(Path(parent["path"]))
        if ingest.kind != "writer_ingest" or ingest.run["run_id"] != resolved["ingest_run_id"]:
            raise ValueError(f"{run_dir}: upstream of a correction must be its writer ingest")
        if rundir.file_sha256(ingest.run_dir / "run.json") != parent["run_json_sha256"]:
            raise ValueError(f"{run_dir}: the ingest's run.json changed since the correction")
        if sorted(changesets) != sorted(ingest.histories):
            raise ValueError(f"{run_dir}: histories differ from the ingest's")
        vocabularies = {h: dict(v) for h, v in ingest.vocabularies.items()}
        added = Counter()
        for h, records in changesets.items():   # predicates a correction introduced
            for r in records:
                for c in r["entries"]["claims"]:
                    if c["predicate"] not in vocabularies[h]:
                        vocabularies[h][c["predicate"]] = {"exclusive": False}
                        added[h] += 1
        return Upstream("corrected_extraction", run_dir, run, ingest.benchmark,
                        list(ingest.histories), changesets, vocabularies,
                        {"ingest": ingest.record(),
                         "correction_inputs": {"corrections": resolved.get("corrections"),
                                               "fallback_proposals":
                                                   resolved.get("fallback_proposals"),
                                               "undecided_items_policy":
                                                   resolved.get("undecided_items_policy")},
                         "predicates_added_by_corrections": dict(sorted(added.items()))})
    raise ValueError(f"{run_dir}: not a recognised upstream (stage {run['stage']!r})")


def view_config(views: Mapping[str, Any]):
    base = load_view_config(REPO_ROOT / views["base_config"])
    return replace(base, instantiation_threshold=int(views["instantiation_threshold"]),
                   state_speaker=views["state_speaker"],
                   choice_predicate=views["choice_predicate"])


def _measure_one(args: dict[str, Any]) -> dict[str, Any]:
    """Process-pool worker: replay one history; plain data in and out."""
    base = view_config(args["views"])
    changesets = [ChangeSet.from_record(r) for r in args["changesets"]]
    changesets.sort(key=lambda cs: cs.version)
    vocabulary = ns.vocabulary_from(args["vocabulary"],
                                    f"{args.get('experiment', EXPERIMENT)}-{args['history_id']}")
    orients = ns.orientations(speakers_of(args["messages"]), args["roles"])
    result = ns.measure_history(args["history_id"], changesets, args["messages"], vocabulary,
                                base, orients, benchmark=args["benchmark"],
                                full_check=args["full_check"])
    return {"events": result.events,
            "history": {"benchmark": args["benchmark"], "messages": len(args["messages"]),
                        "orientations": [vars(o) | {"families": list(o.families)}
                                         for o in orients], **result.summary()}}


def audit_sample(events: Sequence[Mapping[str, Any]], per_type: int, seed: int
                 ) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    out = []
    for t in TYPES:
        typed = sorted((e for e in events if e["type"] == t and e["outcome"] != "none"),
                       key=lambda e: (e["history_id"], e["version"], e["view_id"],
                                      e["orientation"]))
        out += rng.sample(typed, min(per_type, len(typed)))
    return out


def measure(config_path: Path, upstream_dirs: Path | Sequence[Path], *,
            processes: int | None = None, command: str | None = None,
            label: str | None = None) -> Path:
    """One probe run over the histories of one or more upstream runs of the same benchmark
    (e.g. the two LongMemEval-S dev ingests). `label` is recorded in the resolved config."""
    config = load_experiment(config_path)
    experiment = config["experiment"]
    dirs = [upstream_dirs] if isinstance(upstream_dirs, str | Path) else list(upstream_dirs)
    ups = [load_upstream(d) for d in dirs]
    if bad := [u.run_dir.name for u in ups if u.kind not in EXPERIMENTS[experiment]["upstream"]]:
        raise ValueError(f"{experiment} does not measure upstream runs {bad} of their kind")
    if len({u.benchmark for u in ups}) != 1:
        raise ValueError("upstream runs of different benchmarks")
    histories = [h for u in ups for h in u.histories]
    if len(set(histories)) != len(histories):
        raise ValueError("upstream runs share histories")
    benchmark = ups[0].benchmark
    spec = config["benchmarks"][benchmark]
    records, by_history, data = load_records(config, benchmark)
    for u in ups:
        if u.kind != "rough_extraction":
            _check_log(u.run_dir, u.histories, by_history)
    changesets = {h: u.changesets[h] for u in ups for h in u.histories}
    vocabularies = {h: u.vocabularies[h] for u in ups for h in u.histories}
    full_check = bool(config["measurement"]["full_check"][benchmark])
    processes = processes or int(config["measurement"]["processes"])
    resolved = {"stage": "probe", "experiment": experiment,
                "config": drive.repo_relative(config_path), "benchmark": benchmark,
                "split": spec["split"], "histories": histories, "roles": spec["roles"],
                "views": config["views"], "full_check": full_check, "processes": processes,
                "strategies": {k: {"strategy": s, **o} for k, (s, o) in ns.STRATEGIES.items()},
                "decision_rule": config["decision_rule"], "audit_sample": config["audit_sample"]}
    if experiment != EXPERIMENT:   # E002's resolved config keeps its original shape
        resolved |= {"label": label, "intervals": config["intervals"],
                     "upstream_runs": [{"run_id": u.run["run_id"], "kind": u.kind,
                                        "histories": len(u.histories), **u.notes} for u in ups]}
    run_dir, run = start_run(config_path, resolved, "probe", data, int(config["seed"]), "cpu",
                             [u.record() for u in ups], command, config)
    log = (run_dir / "run.log").open("a", encoding="utf-8")
    failure, n = None, 0
    try:
        (run_dir / "calls.jsonl").touch()
        (run_dir / "traces").mkdir()
        jobs = [{"history_id": h, "benchmark": benchmark, "messages": by_history[h],
                 "changesets": changesets[h], "vocabulary": vocabularies[h],
                 "roles": spec["roles"], "views": config["views"], "full_check": full_check,
                 "experiment": experiment}
                for h in histories]
        events, summaries = [], []
        with ProcessPoolExecutor(max_workers=processes) as pool, \
                (run_dir / "events.jsonl").open("w", encoding="utf-8") as efile, \
                (run_dir / "histories.jsonl").open("w", encoding="utf-8") as hfile:
            futures = [pool.submit(_measure_one, job) for job in jobs]
            for future in as_completed(futures):
                out = future.result()
                for e in out["events"]:
                    write_jsonl(efile, e)
                write_jsonl(hfile, out["history"])
                events += out["events"]
                summaries.append(out["history"])
                n += out["history"]["messages"]
                log.write(f"{rundir.utc_now()} {out['history']['history_id']}: "
                          f"{len(out['events'])} events in {out['history']['seconds']} s\n")
                log.flush()
        messages = {benchmark: sum(h["messages"] for h in summaries)}
        distribution = summarise(events, summaries, messages, config["decision_rule"])
        if "intervals" in config:
            iv = config["intervals"]
            for b, value in intervals(events, summaries, resamples=int(iv["resamples"]),
                                      seed=int(iv["seed"]), level=float(iv["level"]),
                                      min_histories=int(iv["min_histories"])).items():
                distribution[b]["intervals"] = value
        (run_dir / "distribution.json").write_text(
            json.dumps(distribution, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        sample = audit_sample(events, int(config["audit_sample"]["per_type"]),
                              int(config["audit_sample"]["seed"]))
        texts = {(m.history_id, m.version): m for m in records.messages}
        with (run_dir / "audit-sample.tsv").open("w", encoding="utf-8") as handle:
            handle.write("history_id\tversion\tmessage_id\tspeaker\tview_id\torientation\ttype"
                         "\toutcome\tmessage\tlabel_correct\n")
            for e in sample:
                m = texts[(e["history_id"], e["version"])]
                text = " ".join(m.text.split())[:500]
                handle.write("\t".join(str(x) for x in (
                    e["history_id"], e["version"], e["message_id"], e["speaker"], e["view_id"],
                    e["orientation"], e["type"], e["outcome"], text, "")) + "\n")
        expected = sum(len(by_history[h]) for h in histories)
        violations = distribution[benchmark]["soundness_violations"]
        if n != expected:
            failure = f"{n} of {expected} messages measured"
        elif violations:
            failure = f"{violations} soundness violations of the candidate filter"
    except Exception as exc:  # noqa: BLE001 - recorded as the run's failure
        failure = f"{type(exc).__name__}: {exc}"
        log.write(traceback.format_exc())
    finally:
        log.close()
        run.finish(n, failure)
    return run_dir


def config_inputs(config_path: Path, key: str) -> list[Path]:
    """The upstream run directories the config names under `upstream.<key>`."""
    table = load_experiment(config_path).get("upstream") or {}
    if key not in table:
        raise ValueError(f"{config_path}: no upstream input {key!r} (have {sorted(table)})")
    value = table[key]
    return [shared_dir("runs_root") / p for p in ([value] if isinstance(value, str) else value)]


HUMAN_BASES = frozenset({"human", "agent-confirmed", "agent-overridden"})  # the page's export


def correction_label(corrections: Sequence[Path]) -> str:
    """The input label of a correction export, from its records' `basis` and `review` fields:
    the correction page writes `human`, `agent-confirmed` or `agent-overridden` (a human
    decided or confirmed every record); agent passes write other bases (`agent`,
    `agent-agreed`, `agent-adjudicated`, ...) and `review: pending-human`."""
    human = agent = 0
    for path in corrections:
        for line in Path(path).read_text(encoding="utf-8").split("\n"):
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("basis") in HUMAN_BASES and record.get("review") != "pending-human":
                human += 1
            else:
                agent += 1
    if human and not agent:
        return "LoCoMo dev, human-corrected"
    if agent and not human:
        return "LoCoMo dev, agent correction, human review pending"
    return f"LoCoMo dev, mixed correction ({human} human, {agent} agent records)"


def locomo_final(config_path: Path, corrections: Sequence[Path], *,
                 ingest: Path | None = None, processes: int | None = None,
                 command: str | None = None, label: str | None = None) -> tuple[Path, Path]:
    """E009's final LoCoMo step: apply the complete human correction export to the shared
    LoCoMo ingest (`locomo_correction apply --require-complete`, no agent fallback) and measure
    the corrected extraction. Returns (correction run, measurement run). `label` (default:
    `correction_label` of the export) is recorded in the measurement's resolved config."""
    from grace.cli.annotate import locomo_correction as lc

    if load_experiment(config_path)["experiment"] != "E009":
        raise ValueError(f"{config_path}: the final LoCoMo step belongs to E009")
    argv = ["apply", "--require-complete",
            "--corrections", *(Path(p).as_posix() for p in corrections)]
    if ingest is not None:
        argv += ["--ingest", Path(ingest).as_posix()]
    code, correction_dir = lc.run_apply(lc.parse(argv))
    if code != 0 or correction_dir is None:
        raise RuntimeError(f"locomo_correction apply failed (exit {code})")
    return correction_dir, measure(config_path, [correction_dir], processes=processes,
                                   command=command,
                                   label=label or correction_label(corrections))

# ---------------------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grace.cli.staleness", description=__doc__.split(
        "\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("extract", help="stage ingest: one extraction call per message (E002)")
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--benchmark", required=True)
    p.add_argument("--base-url", action="append", required=True)
    p.add_argument("--history", action="append", help="subset (smoke test; run is `failed`)")
    p.add_argument("--workers", type=int)
    p.add_argument("--serving", type=json.loads, default={},
                   help="server settings to record, as JSON (GPU, vLLM version, arguments)")
    m = sub.add_parser("measure", help="stage probe: replay and type every change")
    m.add_argument("--config", type=Path, required=True)
    src = m.add_mutually_exclusive_group(required=True)
    src.add_argument("--upstream", type=Path, action="append",
                     help="upstream run directory; repeat for several runs of one benchmark")
    src.add_argument("--input", help="a key of the config's `upstream` table (E009): run "
                     "directories relative to runs_root; the key becomes the label")
    m.add_argument("--processes", type=int)
    m.add_argument("--label", help="free-text label recorded in the resolved config (E009)")
    f = sub.add_parser("locomo-final", help="E009: apply the human correction export "
                       "(--require-complete) and measure the corrected LoCoMo extraction")
    f.add_argument("--config", type=Path, required=True)
    f.add_argument("--corrections", type=Path, nargs="+", required=True,
                   help="JSONL export(s) of the correction page")
    f.add_argument("--ingest", type=Path, help="default: the shared LoCoMo dev ingest")
    f.add_argument("--processes", type=int)
    f.add_argument("--label", help="input label recorded in the resolved config (default: "
                   "from the export's `basis`/`review` fields: human or agent correction)")
    args = parser.parse_args(argv)
    command = " ".join(shlex.quote(a) for a in ["python", "-m", "grace.cli.staleness",
                                                *(argv if argv is not None else sys.argv[1:])])
    if args.command == "extract":
        run_dir = extract(args.config, args.benchmark, args.base_url, histories=args.history,
                          workers=args.workers, serving=args.serving, command=command)
    elif args.command == "measure":
        if args.input:
            upstream = config_inputs(args.config, args.input)
            label = args.label or args.input
        else:
            upstream = args.upstream[0] if len(args.upstream) == 1 else args.upstream
            label = args.label
        run_dir = measure(args.config, upstream, processes=args.processes, command=command,
                          label=label)
    else:
        correction_dir, run_dir = locomo_final(args.config, args.corrections,
                                               ingest=args.ingest, processes=args.processes,
                                               command=command, label=args.label)
        print(f"correction run: {correction_dir}")
    status = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    print(f"{run_dir}: {status['status']}" + (f" ({status['failure']})"
                                             if status["failure"] else ""))
    return 0 if status["status"] == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
