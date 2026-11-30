"""E015, ablation F: the writer's vocabulary policy (frozen with aliases, inline local extension,
local extension with the vocabulary-maintenance call).

    uv run python -m grace.cli.ablation_f build-vocab            # writes the frozen vocabularies
    uv run python -m grace.cli.ablation_f ingest --target locomo --arm frozen-core \\
        --base-url <8B url> --embed-url <embedding url> --writer-url <32B url> [--workers 2]
    uv run python -m grace.cli.ablation_f read --arm frozen-core --upstream <ingest run> \\
        --budget 1024 --base-url ... --embed-url ... --writer-url ...
    uv run python -m grace.cli.ablation_f system --arm frozen-core --budget 1024 ...  # change-seq
    uv run python -m grace.cli.ablation_f score --system <change-seq system run>
    uv run python -m grace.cli.ablation_f extract-sequences --arm frozen-core --writer-url ...
    uv run python -m grace.cli.graph_quality score-sequences <extract run> \\
        --config configs/experiments/E015/graph-<arm>.yaml --judge-url <8B url> \\
        --experiment E015 --run-parent <run root>
    uv run python -m grace.cli.locomo_score --run <read run> --experiment E015 --run-root <root>
    uv run python -m grace.cli.ablation_f judge-merges --run <ingest or extract run> \\
        --judge-url <8B url>
    uv run python -m grace.cli.ablation_f analyse --manifest <runs manifest> --out <new dir>

Config: `configs/experiments/E015-ablation-f.yaml` (`--config`). One changed factor per arm, the
writer's vocabulary policy:

- `frozen-seed`, `frozen-core`: `unknown_predicates: drop` (writer config
  `configs/experiments/E015/writer-frozen.yaml`) over a frozen vocabulary of this experiment
  (`configs/experiments/E015/vocabulary-*.yaml`, predicate-file shape). The engine reads its seed
  vocabulary from `resources/rdf/predicates.yaml` and has no option for another one; this driver
  hands the arm's vocabulary to the engine by replacing `load_vocabulary` in the two modules that
  call it (`context/engine.py`, `context/pipeline/update/updater.py`) for the duration of the
  stage (`arm_vocabulary`). No engine code changes. The vocabulary's version label (for example
  `v1-e015-core`) is the seed label of every writer state and change set of the run, so a
  snapshot of a frozen arm cannot be restored without it (the restore checks the seed label), and
  the vocabulary file and its SHA-256 are written to `arm.json` in every run directory.
- `local`: the main configuration (`configs/engines/grace.yaml`).
- `maintenance`: `configs/engines/grace-vocab-maintenance.yaml` (T032).

`build-vocab` derives the frozen vocabularies from the writer states of the earlier shared
development ingests named in the config (`frozen.sources`) by the mechanical rule of
`eval/analysis/metrics/vocabulary.build_frozen_vocabularies`, and writes them with a header that
names every source run and the rule; it reads no evaluation readout.

`judge-merges` (stage `probe`, one upstream run of the maintenance arm) judges every committed
alias of the maintenance call with the E006 predicate judge (`predicate-judge`, Qwen3-8B): the
candidate as written and the alias target, on the candidate's subject and object and the text of
its message. Writes `merges.jsonl`.

`analyse` (not a run) reads a runs manifest (arm -> run directories per target) and writes
`summary.json` with schema growth, write cost, maintenance outcomes and trigger precision,
linking on the controlled sequences, graph quality, LoCoMo F1 and change-seq set match per arm,
and paired differences with bootstrap intervals; every input run's `run.json` checksum is
recorded. Development data only.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import shlex
import sys
import traceback
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping
from pathlib import Path
from statistics import mean
from typing import Any

import yaml

from grace.config.paths import REPO_ROOT, project_root, shared_dir
from grace.eval.analysis.metrics import vocabulary as vm
from grace.eval.analysis.metrics.align import read_jsonl
from grace.eval.runner.harness import rundir

EXPERIMENT = "E015"
WORKER = "w01-E015"
CONFIG = REPO_ROOT / "configs" / "experiments" / "E015-ablation-f.yaml"
ARM_FILE = "arm.json"


def run_root() -> Path:
    return shared_dir("runs_root") / EXPERIMENT / "artifacts" / WORKER


def load_experiment(path: Path) -> dict[str, Any]:
    path = Path(path)
    config = yaml.safe_load((path if path.is_absolute() else REPO_ROOT / path)
                            .read_text(encoding="utf-8"))
    for key in ("experiment", "seed", "models", "arms", "targets", "comparison", "frozen"):
        if key not in config:
            raise ValueError(f"{path}: missing {key!r}")
    if config["experiment"] != EXPERIMENT:
        raise ValueError(f"{path}: experiment is {config['experiment']!r}")
    return config


def _arm(config: Mapping[str, Any], arm: str) -> Mapping[str, Any]:
    if arm not in config["arms"]:
        raise ValueError(f"unknown arm {arm!r}; arms are {sorted(config['arms'])}")
    return config["arms"][arm]


# ---------------------------------------------------------------------------------------------
# The arm's vocabulary


def load_arm_vocabulary(path: Path):
    """The frozen vocabulary of an arm (predicate-file shape, `load_vocabulary`'s checks)."""
    from grace.context.memory.graph.vocabulary import load_vocabulary
    return load_vocabulary(Path(path))


@contextlib.contextmanager
def arm_vocabulary(config: Mapping[str, Any], arm: str) -> Iterator[dict[str, Any]]:
    """For a frozen arm, make the engine and the updater start every history from the arm's
    vocabulary instead of the seed file; a no-op for the other arms. Yields the `arm.json`
    record."""
    spec = _arm(config, arm)
    record: dict[str, Any] = {"arm": arm, "engine": spec["engine"],
                              "vocabulary": spec.get("vocabulary")}
    if not spec.get("vocabulary"):
        yield record
        return
    import grace.context.engine as engine_module
    import grace.context.pipeline.update.updater as updater_module
    path = REPO_ROOT / spec["vocabulary"]
    vocabulary = load_arm_vocabulary(path)
    record.update(vocabulary_sha256=rundir.file_sha256(path), vocabulary_version=vocabulary.version,
                  predicates=len(vocabulary.predicates), aliases=len(vocabulary.aliases))
    saved = engine_module.load_vocabulary, updater_module.load_vocabulary

    def frozen(path=None):
        return vocabulary

    engine_module.load_vocabulary = frozen
    updater_module.load_vocabulary = frozen
    try:
        yield record
    finally:
        engine_module.load_vocabulary, updater_module.load_vocabulary = saved


def _write_arm(run_dir: Path, record: Mapping[str, Any]) -> None:
    path = Path(run_dir) / ARM_FILE
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------------------------
# build-vocab


def _states(run_dir: Path) -> list[dict[str, Any]]:
    run_dir = Path(run_dir)
    files = sorted(run_dir.glob("snapshot/*/writer/writer.json")) or \
        sorted(run_dir.glob("graphs/*/writer.json"))
    return [json.loads(p.read_text(encoding="utf-8")) for p in files]


def build_vocab(config: Mapping[str, Any]) -> dict[str, Any]:
    frozen = config["frozen"]
    root = project_root()
    states, sources = [], []
    for rel in frozen["sources"]:
        run_dir = root / rel
        run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        if run["status"] != "completed":
            raise ValueError(f"{rel}: run is {run['status']}")
        found = _states(run_dir)
        states += found
        sources.append({"run_id": run["run_id"], "histories": len(found),
                        "run_json_sha256": rundir.file_sha256(run_dir / "run.json")})
    seed_path = REPO_ROOT / "resources" / "rdf" / "predicates.yaml"
    seed = yaml.safe_load(seed_path.read_text(encoding="utf-8"))
    built = vm.build_frozen_vocabularies(states, seed, core_size=int(frozen["core_size"]),
                                         min_histories=int(frozen["min_histories"]))
    rule = ("alias rule (grace.eval.analysis.metrics.vocabulary.alias_key): two names are the "
            "same predicate when their lowerCamelCase tokens agree after dropping a leading "
            "auxiliary (has, have, is, are, does) and a third-person or plural s; tense is "
            "kept. Frequent: used in at least "
            f"{frozen['min_histories']} histories of the sources.")
    for key, out_key in (("seed_aliases", "seed"), ("core_aliases", "core")):
        target = REPO_ROOT / frozen["outputs"][out_key]
        table = built[key]
        version = frozen["versions"][out_key]
        header = [
            f"# E015 frozen vocabulary `{out_key}` (ablation F). Generated by",
            "# `uv run python -m grace.cli.ablation_f build-vocab` from the writer states of the",
            "# shared development ingests below (development data only; no evaluation readout",
            "# was read). Held-out runs would need this table fixed as it is.",
            *(f"#   source {s['run_id']} ({s['histories']} histories, run.json sha256 "
              f"{s['run_json_sha256']})" for s in sources),
            f"# Seed: resources/rdf/predicates.yaml (version {seed['version']}).",
            *(f"# {line}" for line in _wrap(rule)),
            ("# Predicates: the seed predicates only; aliases: the seed aliases plus every "
             "frequent writer name whose key is a seed predicate's key."
             if out_key == "seed" else
             f"# Predicates: the seed plus the most widespread writer-added names (histories, "
             f"then uses, then name), one per alias key, up to {frozen['core_size']} "
             "predicates; exclusivity: the writer's majority proposal (ties multi). Aliases: "
             "the seed aliases plus every frequent writer name whose key is a vocabulary "
             "predicate's key."),
        ]
        body = {"version": version,
                "predicates": {n: {"exclusive": bool(s["exclusive"])}
                               for n, s in table["predicates"].items()},
                "aliases": dict(table["aliases"])}
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(header) + "\n" + yaml.safe_dump(body, sort_keys=False),
                          encoding="utf-8")
    record = {"sources": sources, **built["record"]}
    rec_path = REPO_ROOT / frozen["outputs"]["record"]
    rec_path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record


def _wrap(text: str, width: int = 96) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        if len(line) + len(word) + 1 > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return [*lines, line] if line else lines


# ---------------------------------------------------------------------------------------------
# Stages


def _client(args, config):
    from grace.eval.runner.harness.drive import ClientSettings
    if not args.base_url:
        return None
    return ClientSettings(args.base_url, REPO_ROOT / config["models"]["answer"], args.embed_url,
                          writer_url=args.writer_url)


def _benchmark_kwargs(target: Mapping[str, Any]) -> dict[str, Any]:
    from grace.eval.datasets.benchmarks.base import BenchmarkConfig
    kwargs: dict[str, Any] = {"benchmark": target["benchmark"], "split": target["split"]}
    if "config" in target:
        kwargs["benchmark_config"] = BenchmarkConfig.from_dict(target["config"])
    return kwargs


def _histories(target: Mapping[str, Any]) -> list[str] | None:
    if target.get("histories"):
        return list(target["histories"])
    if target.get("histories_from"):
        resolved = yaml.safe_load((project_root() / target["histories_from"]
                                   / "resolved-config.yaml").read_text(encoding="utf-8"))
        return list(resolved["histories"])
    return None


def run_ingest(config, target_name: str, arm: str, client, *, workers: int = 1,
               out_root: Path | None = None, backend_factory=None, history_ids=None):
    from grace.eval.runner.harness import stages
    target = config["targets"][target_name]
    with arm_vocabulary(config, arm) as record:
        result = stages.run_ingest(engine_config=REPO_ROOT / _arm(config, arm)["engine"],
                                   experiment=EXPERIMENT, run_root=out_root or run_root(),
                                   seed=int(config["seed"]),
                                   history_ids=history_ids or _histories(target),
                                   client=client, workers=workers,
                                   backend_factory=backend_factory,
                                   command=shlex.join(sys.argv), **_benchmark_kwargs(target))
    _write_arm(result.run_dir, record)
    return result


def run_read(config, arm: str, upstream: Path, budget: int, client, *, workers: int = 1,
             out_root: Path | None = None, backend_factory=None):
    from grace.eval.runner.harness import stages
    up_arm = json.loads((Path(upstream) / ARM_FILE).read_text(encoding="utf-8")) \
        if (Path(upstream) / ARM_FILE).exists() else None
    if up_arm is not None and up_arm["arm"] != arm:
        raise ValueError(f"upstream {Path(upstream).name} is arm {up_arm['arm']!r}, not {arm!r}")
    with arm_vocabulary(config, arm) as record:
        result = stages.run_read(engine_config=REPO_ROOT / _arm(config, arm)["engine"],
                                 upstream=Path(upstream), budget=budget, experiment=EXPERIMENT,
                                 run_root=out_root or run_root(), seed=int(config["seed"]),
                                 client=client, workers=workers,
                                 backend_factory=backend_factory,
                                 command=shlex.join(sys.argv))
    _write_arm(result.run_dir, record)
    return result


def run_system(config, arm: str, budget: int, client, *, out_root: Path | None = None,
               backend_factory=None, history_ids=None):
    from grace.eval.runner.harness import drive
    target = config["targets"]["change-seq"]
    with arm_vocabulary(config, arm) as record:
        result = drive.run_system(engine_config=REPO_ROOT / _arm(config, arm)["engine"],
                                  budget=budget, experiment=EXPERIMENT,
                                  run_root=out_root or run_root(), seed=int(config["seed"]),
                                  history_ids=history_ids or _histories(target), client=client,
                                  backend_factory=backend_factory,
                                  command=shlex.join(sys.argv), **_benchmark_kwargs(target))
    _write_arm(result.run_dir, record)
    return result


def score_config(config: Mapping[str, Any]) -> dict[str, Any]:
    """The change-seq target in the shape `ablation_c.run_score` reads."""
    t = config["targets"]["change-seq"]
    return {"benchmark": {"config": t["config"], "split": t["split"]},
            "scoring": t["scoring"], "population": t["population"]}


def extract_sequences(config, arm: str, writer_url: str, *, workers: int,
                      out_root: Path | None = None, compute: str | None = None) -> int:
    """The arm's writer over whole controlled sequences (`graph_quality extract-sequences` with
    the arm's graph config), under the arm's vocabulary."""
    from grace.cli import graph_quality
    graph_config = REPO_ROOT / config["targets"]["graph"]["configs"][arm]
    parent = out_root or run_root()
    # The run ID is drawn here and handed to graph_quality, so that arm.json goes only into the
    # directory of this run (other E015 runs may be created concurrently under the same parent).
    run_id = rundir.new_run_id(EXPERIMENT)
    args = argparse.Namespace(config=graph_config, writer_url=writer_url, compute=compute,
                              workers=workers, experiment=EXPERIMENT, run_parent=parent,
                              run_id=run_id)
    with arm_vocabulary(config, arm) as record:
        try:
            code = graph_quality.extract_sequences(args)
        finally:
            run_dir = parent / EXPERIMENT / run_id
            if run_dir.is_dir():
                _write_arm(run_dir, record)
    return code


# ---------------------------------------------------------------------------------------------
# judge-merges (stage probe)


def _messages_for(run_dir: Path, run: Mapping[str, Any], history_id: str) -> dict[str, str]:
    snap = run_dir / "snapshot" / history_id / "log" / "messages.jsonl"
    if not snap.exists():
        snap = Path(run["data"][0]["path"]) / "sequences" / history_id / "messages.jsonl"
    # split on newlines only: message texts may hold other line separators (U+2028)
    rows = [json.loads(line) for line in snap.read_text(encoding="utf-8").split("\n")
            if line.strip()]
    return {r["message_id"]: r["text"] for r in rows}


def judge_merges(config, upstream: Path, judge_url: str, *, out_root: Path | None = None,
                 workers: int = 8) -> Path:
    from grace.cli.graph_quality import _client as chat_client
    from grace.cli.graph_quality import _parallel
    from grace.eval.analysis.metrics import graph as g
    from grace.llm.prompts import load_pinned

    upstream = Path(upstream).resolve()
    up = json.loads((upstream / "run.json").read_text(encoding="utf-8"))
    if up["status"] != "completed":
        raise ValueError(f"{up['run_id']} is {up['status']}")
    jc = config["merge_judge"]
    run_dir = rundir.create(out_root or run_root(), EXPERIMENT)
    resolved = {"stage": "probe", "experiment": EXPERIMENT, "upstream": up["run_id"],
                "merge_judge": jc, "judge_url": judge_url}
    (run_dir / "resolved-config.yaml").write_text(yaml.safe_dump(resolved, sort_keys=False),
                                                  encoding="utf-8")
    code = rundir.code_state()
    run = rundir.RunJson(run_dir, {
        "run_id": run_dir.name, "experiment": EXPERIMENT, "stage": "probe",
        "upstream": [{"run_id": up["run_id"], "stage": up["stage"], "path": upstream.as_posix(),
                      "run_json_sha256": rundir.file_sha256(upstream / "run.json")}],
        "code_sha": code.sha, "code_dirty": code.dirty,
        "config_path": CONFIG.relative_to(REPO_ROOT).as_posix(),
        "config_sha256": rundir.file_sha256(run_dir / "resolved-config.yaml"),
        "resources_sha256": rundir.resources_sha256(), "data": up.get("data", []),
        "project_root": project_root().as_posix(), "seed": int(jc["seed"]),
        "command": shlex.join(sys.argv),
        "environment": rundir.environment("cpu (judge model on the serving endpoint)")})
    log = (run_dir / "run.log").open("a", encoding="utf-8")
    n = 0
    try:
        client = chat_client(REPO_ROOT / jc["model_config"], judge_url, run_dir / "calls.jsonl",
                             run_dir.name)
        registry = REPO_ROOT / "configs" / "common" / "prompts.yaml"
        judge = g.llm_judge(client, load_pinned(jc["prompt"], registry),
                            {"temperature": jc["temperature"], "max_tokens": jc["max_tokens"],
                             "seed": jc["seed"]}, g.PREDICATE_VERDICTS)
        calls = vm.maintenance_calls(_states(upstream))
        items, texts = [], {}
        for c in calls:
            for expression, target in vm.merge_pairs(c):
                h = c["history_id"]
                if h not in texts:
                    texts[h] = _messages_for(upstream, up, h)
                cand = c["candidate"]
                items.append({"history_id": h, "version": c["version"],
                              "message_id": c["message_id"], "expression": expression,
                              "written": cand["predicate"], "target": target,
                              "inputs": {"quote": texts[h].get(c["message_id"], ""),
                                         "subject": cand["subject"], "object": cand["object"],
                                         "predicate_a": cand["predicate"],
                                         "predicate_b": target}})
        verdicts = _parallel(workers)(lambda x: judge(x["inputs"]), items)
        with (run_dir / "merges.jsonl").open("x", encoding="utf-8") as f:
            for x, v in zip(items, verdicts, strict=True):
                f.write(json.dumps({**x, "verdict": v}, ensure_ascii=False, sort_keys=True)
                        + "\n")
        n = len(items)
        log.write(f"{n} merges judged: {dict(Counter(verdicts))}\n")
        log.close()
        run.finish(n)
    except BaseException as exc:
        log.write(traceback.format_exc())
        log.close()
        run.finish(n, f"{type(exc).__name__}: {exc}")
        raise
    return run_dir


# ---------------------------------------------------------------------------------------------
# analyse (not a run)


def _completed(run_dir: Path) -> dict[str, Any]:
    run = json.loads((Path(run_dir) / "run.json").read_text(encoding="utf-8"))
    if run.get("status") != "completed":
        raise ValueError(f"{run_dir}: run is {run.get('status')!r}")
    return run


def _messages_per_history(run_dir: Path) -> dict[str, int]:
    out = {}
    for path in sorted(Path(run_dir).glob("snapshot/*/log/messages.jsonl")):
        out[path.parent.parent.name] = sum(1 for line in path.read_text("utf-8").split("\n")
                                           if line.strip())
    return out


def write_side(run_dir: Path, n_messages: Mapping[str, int] | None = None) -> dict[str, Any]:
    """Schema growth, write cost and maintenance calls of one ingest or extract run."""
    run_dir = Path(run_dir)
    states = {s["history_id"]: s for s in _states(run_dir)}
    n_messages = n_messages or _messages_per_history(run_dir)
    growth = {h: vm.schema_growth(s, n_messages.get(h) or int(s["head"]))
              for h, s in sorted(states.items())}
    cost = vm.write_cost(read_jsonl(run_dir / "calls.jsonl"))
    calls = vm.maintenance_calls(states.values())
    return {"growth": growth, "cost": cost, "maintenance": calls,
            "states": list(states.values())}


def _sum_growth(growth: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    hs = list(growth.values())
    if not hs:
        return {}
    added = sorted(h["added"] for h in hs)
    return {"histories": len(hs),
            "added_mean": mean(added), "added_median": added[len(added) // 2],
            "added_max": added[-1],
            "added_at_mean": {k: mean(h["added_at"][k] for h in hs) for k in hs[0]["added_at"]},
            "aliases_mean": mean(h["aliases"] for h in hs),
            "splits_total": sum(h["splits"] for h in hs),
            "distinct_used_mean": mean(h["distinct_used"] for h in hs),
            "accepted_items_mean": mean(h["accepted_items"] for h in hs),
            "accepted_items_total": sum(h["accepted_items"] for h in hs)}


def _sum_cost(cost: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    hs = list(cost.values())
    by_type: dict[str, Counter] = defaultdict(Counter)
    for h in hs:
        for k, v in h["by_type"].items():
            by_type[k].update(v)
    return {"histories": len(hs), "input": sum(h["input"] for h in hs),
            "output": sum(h["output"] for h in hs), "calls": sum(h["calls"] for h in hs),
            "by_type": {k: dict(v) for k, v in sorted(by_type.items())}}


def _w_tokens(cost: Mapping[str, Mapping[str, Any]]) -> dict[str, float]:
    return {h: float(v["input"] + v["output"]) for h, v in cost.items()}


def sequence_linking(extract_dir: Path, score_dir: Path, sequence_dirs: Mapping[str, Path]
                     ) -> dict[str, Any]:
    """Per-sequence anchor pairs with predicate equivalence (the score run's judge verdicts) and
    per-sequence graph-quality counts, recomputed from files only."""
    from grace.eval.analysis.metrics import graph as g
    from grace.eval.analysis.metrics import graph_sequences as gs

    run = g.read_writer_run(Path(extract_dir))
    matcher = g.PredicateMatcher("judge", judge=_no_new_judgement)
    for j in read_jsonl(Path(score_dir) / "judgements.jsonl"):
        if j.get("check") != "predicate":
            continue
        key = matcher._key(j["subject"], j["predicate_a"], j["predicate_b"], j["object"])
        matcher.cache[key] = j["verdict"]
    updates_by: dict[str, list] = defaultdict(list)
    for u in run.updates:
        updates_by[u["history_id"]].append(u)
    pairs, counts = [], {}
    for sid, path in sorted(sequence_dirs.items()):
        graph = run.graphs.get(sid)
        c, _ = gs.score_sequence(sid, path, graph, updates_by.get(sid, []), matcher)
        counts[sid] = c
        gold, _ = gs.gold_occurrences(path)
        writer, _ = gs.writer_occurrences(graph) if graph is not None else ([], [])
        for i, j in gs.match_occurrences(gold, writer, None):
            gp, wp = gold[i]["predicate"], writer[j]["predicate"]
            pairs.append({"sequence": sid, "message_id": gold[i]["message_id"],
                          "gold_predicate": gp, "writer_predicate": wp,
                          "equivalent": matcher.equivalent(str(writer[j]["subject"]), gp, wp,
                                                           gold[i]["object"], "")})
    drops: Counter = Counter()
    for u in run.updates:
        for d in u.get("dropped", []):
            if str(d.get("item", "")).startswith("claims["):
                drops[d.get("reason")] += 1
    return {"pairs": pairs, "counts": counts, "claim_drops": dict(drops)}


def _no_new_judgement(inputs: Mapping[str, Any]) -> str:
    raise ValueError(f"predicate pair not judged by the score run: {dict(inputs)}")


def gold_merge_verdicts(calls, extract_dir: Path, sequence_dirs: Mapping[str, Path]
                        ) -> dict[tuple, str]:
    """Gold-based verdicts of the committed aliases on the controlled sequences: `same` when the
    gold predicate of the candidate's own claim (gold occurrences on its message that name-match
    the candidate's subject and object) is the gold predicate most of the alias target's
    anchor-matched writer occurrences carry; `unjudged` when either side has no anchor."""
    from grace.eval.analysis.metrics import graph as g
    from grace.eval.analysis.metrics import graph_sequences as gs

    run = g.read_writer_run(Path(extract_dir))
    out = {}
    cache: dict[str, tuple] = {}
    for c in calls:
        for expression, target in vm.merge_pairs(c):
            sid = c["history_id"]
            if sid not in cache:
                gold, _ = gs.gold_occurrences(sequence_dirs[sid])
                graph = run.graphs.get(sid)
                writer, _ = gs.writer_occurrences(graph) if graph is not None else ([], [])
                cache[sid] = (gold, writer, gs.match_occurrences(gold, writer, None))
            gold, writer, anchor = cache[sid]
            cand = {"subject": c["candidate"]["subject"],
                    "object": str(c["candidate"]["object"])}
            own = {g_["predicate"] for g_ in gold if g_["message_id"] == c["message_id"]
                   and gs.names_match(g_, cand)}
            target_gold = Counter(gold[i]["predicate"] for i, j in anchor
                                  if writer[j]["predicate"] == target
                                  and writer[j]["message_id"] != c["message_id"])
            key = (sid, int(c["version"]), expression, target)
            if not own or not target_gold:
                out[key] = "unjudged"
            else:
                out[key] = "same" if target_gold.most_common(1)[0][0] in own else "different"
    return out


def _scores(score_dir: Path, target: str, population=None) -> tuple[dict, dict]:
    rows = read_jsonl(Path(score_dir) / "scores.jsonl")
    if target == "locomo":
        rows = [r for r in rows if "f1" in r]
        values = {r["read_id"]: (r["f1"] if r["f1"] is not None else 0.0) for r in rows}
        clusters = {r["read_id"]: r["read_id"].split(":")[0] for r in rows}
        return values, clusters
    rows = [r for r in rows if r["question_type"] in population["include_types"]]
    return ({r["read_id"]: r["value"] for r in rows},
            {r["read_id"]: r["family"] for r in rows})


def analyse(config: Mapping[str, Any], manifest: Mapping[str, Any], out: Path) -> dict[str, Any]:
    from grace.eval.analysis.metrics import changeseq as cs
    from grace.eval.datasets.benchmarks.base import BenchmarkConfig

    boot = config["comparison"]["bootstrap"]
    R, S = int(boot["resamples"]), int(boot["seed"])
    root = project_root()
    inputs: dict[str, Any] = {}

    def use(path: str) -> Path:
        p = Path(path)
        p = p if p.is_absolute() else root / p
        run = _completed(p)
        inputs[run["run_id"]] = {"path": p.as_posix(), "stage": run["stage"],
                                 "code_sha": run["code_sha"],
                                 "run_json_sha256": rundir.file_sha256(p / "run.json")}
        return p

    arms = list(manifest["arms"])
    summary: dict[str, Any] = {"experiment": EXPERIMENT, "arms": {}, "paired": {},
                               "bootstrap": boot, "inputs": inputs}
    per_arm: dict[str, dict[str, Any]] = {a: {} for a in arms}
    seq_cfg = config["targets"]["graph"]["dataset"]
    bc = BenchmarkConfig.from_dict(seq_cfg)
    seq_dirs = {sid: bc.source_dir(root) / "sequences" / sid
                for sid in config["targets"]["graph"]["ids"]}
    family = {sid: sid.split("-rho")[0] for sid in seq_dirs}

    for arm in arms:
        m = manifest["arms"][arm]
        a: dict[str, Any] = {}
        # write side on the natural benchmarks (ingest runs)
        for target in ("locomo", "longmemeval-s"):
            dirs = [use(p) for p in m.get(f"{target}_ingest", [])]
            if not dirs:
                continue
            ws = {"growth": {}, "cost": {}, "maintenance": [], "states": []}
            for d in dirs:
                part = write_side(d)
                ws["growth"].update(part["growth"])
                ws["cost"].update(part["cost"])
                ws["maintenance"] += part["maintenance"]
                ws["states"] += part["states"]
            per_arm[arm][target] = ws
            a[target] = {"schema_growth": _sum_growth(ws["growth"]),
                         "write_cost": _sum_cost(ws["cost"]),
                         "maintenance": vm.maintenance_summary(ws["maintenance"]),
                         "d011_clusters": vm.cluster_fragmentation(ws["states"])}
        # controlled sequences: writer over whole sequences + E006 scoring
        if m.get("graph_extract"):
            ext, sco = use(m["graph_extract"]), use(m["graph_score"])
            n_msgs = {sid: sum(1 for _ in read_jsonl(d / "messages.jsonl"))
                      for sid, d in seq_dirs.items()}
            ws = write_side(ext, n_msgs)
            link = sequence_linking(ext, sco, seq_dirs)
            per_arm[arm]["graph"] = {**ws, **link}
            pairs_by_family: dict[str, list] = defaultdict(list)
            for p in link["pairs"]:
                pairs_by_family[family[p["sequence"]]].append(p)
            a["graph"] = {
                "schema_growth": _sum_growth(ws["growth"]),
                "write_cost": _sum_cost(ws["cost"]),
                "maintenance": vm.maintenance_summary(ws["maintenance"]),
                "linking": vm.linking(link["pairs"]),
                "linking_gold_ci": vm.ratio_bootstrap(
                    {f: sum(p["equivalent"] for p in ps) for f, ps in pairs_by_family.items()},
                    {f: len(ps) for f, ps in pairs_by_family.items()}, resamples=R,
                    seed=S)["ci95"],
                "loose_f1": vm.f1_bootstrap(link["counts"], family, "loose", resamples=R,
                                            seed=S),
                "anchor_f1": vm.f1_bootstrap(link["counts"], family, "anchor", resamples=R,
                                             seed=S),
                "anchor_recall": (sum(c["anchor"] for c in link["counts"].values())
                                  / max(1, sum(c["gold"] for c in link["counts"].values()))),
                "claim_drops": link["claim_drops"],
            }
            if m.get("graph_merges"):
                mj = use(m["graph_merges"])
                judged = {(r["history_id"], int(r["version"]), r["expression"], r["target"]):
                          r["verdict"] for r in read_jsonl(mj / "merges.jsonl")}
                gold_v = gold_merge_verdicts(ws["maintenance"], ext, seq_dirs)
                a["graph"]["trigger_precision"] = {
                    "judge": vm.trigger_precision(ws["maintenance"], judged),
                    "gold": vm.trigger_precision(ws["maintenance"], {
                        k: v for k, v in gold_v.items()}),
                    "gold_unjudged": sum(v == "unjudged" for v in gold_v.values()),
                    "gold_vs_judge": dict(Counter(
                        f"{gold_v[k]}/{judged[k]}" for k in gold_v)),
                }
        for target in ("locomo", "longmemeval-s"):
            if m.get(f"{target}_merges") and target in a:
                mj = use(m[f"{target}_merges"])
                judged = {(r["history_id"], int(r["version"]), r["expression"], r["target"]):
                          r["verdict"] for r in read_jsonl(mj / "merges.jsonl")}
                a[target]["trigger_precision"] = vm.trigger_precision(
                    per_arm[arm][target]["maintenance"], judged)
        # quality per read
        if m.get("locomo_score"):
            v, cl = _scores(use(m["locomo_score"]), "locomo")
            per_arm[arm]["locomo_f1"] = (v, cl)
            a["locomo_f1"] = {"mean": mean(v.values()), "n_reads": len(v),
                              "read_ci95": cs.cluster_bootstrap(v, {r: r for r in v},
                                                                resamples=R, seed=S)["ci95"]}
        if m.get("changeseq_score"):
            pop = config["targets"]["change-seq"]["population"]
            v, cl = _scores(use(m["changeseq_score"]), "change-seq", pop)
            per_arm[arm]["changeseq"] = (v, cl)
            fam = cs.cluster_bootstrap(v, cl, resamples=R, seed=S)
            a["changeseq_set_match"] = {
                "mean": mean(v.values()), "n_reads": len(v), "family_ci95": fam["ci95"],
                "read_ci95": cs.cluster_bootstrap(v, {r: r for r in v}, resamples=R,
                                                  seed=S)["ci95"]}
        summary["arms"][arm] = a

    for a_name, b_name in [tuple(p) for p in config["comparison"]["pairs"]]:
        if a_name not in per_arm or b_name not in per_arm:
            continue
        A, B = per_arm[a_name], per_arm[b_name]
        entry: dict[str, Any] = {}
        for target in ("locomo", "longmemeval-s", "graph"):
            if target in A and target in B:
                ga, gb = A[target]["growth"], B[target]["growth"]
                entry[f"{target}_added"] = vm.paired_mean_bootstrap(
                    {h: float(x["added"]) for h, x in ga.items()},
                    {h: float(x["added"]) for h, x in gb.items()}, resamples=R, seed=S)
                entry[f"{target}_distinct_used"] = vm.paired_mean_bootstrap(
                    {h: float(x["distinct_used"]) for h, x in ga.items()},
                    {h: float(x["distinct_used"]) for h, x in gb.items()}, resamples=R, seed=S)
                entry[f"{target}_w_tokens"] = vm.paired_mean_bootstrap(
                    _w_tokens(A[target]["cost"]), _w_tokens(B[target]["cost"]), resamples=R,
                    seed=S)
        if "graph" in A and "graph" in B:
            def fam_counts(pairs, key):
                out: dict[str, float] = defaultdict(float)
                for p in pairs:
                    out[family[p["sequence"]]] += key(p)
                return out
            pa, pb = A["graph"]["pairs"], B["graph"]["pairs"]
            entry["graph_linking_gold"] = vm.paired_ratio_bootstrap(
                (fam_counts(pa, lambda p: p["equivalent"]), fam_counts(pa, lambda p: 1)),
                (fam_counts(pb, lambda p: p["equivalent"]), fam_counts(pb, lambda p: 1)),
                resamples=R, seed=S)
            entry["graph_loose_f1"] = vm.f1_bootstrap(
                A["graph"]["counts"], family, "loose", other=B["graph"]["counts"],
                resamples=R, seed=S)
        for key, unit in (("locomo_f1", None), ("changeseq", "family")):
            if key in A and key in B:
                va, cla = A[key]
                vb, _ = B[key]
                common = sorted(set(va) & set(vb))
                xa = {r: va[r] for r in common}
                xb = {r: vb[r] for r in common}
                e = {"read": _slim(cs.paired_bootstrap(xa, xb, {r: r for r in common},
                                                       resamples=R, seed=S))}
                if unit:
                    e[unit] = _slim(cs.paired_bootstrap(xa, xb, {r: cla[r] for r in common},
                                                        resamples=R, seed=S))
                entry[key] = e
        summary["paired"][f"{a_name} - {b_name}"] = entry
    out.mkdir(parents=True, exist_ok=False)
    (out / "manifest.yaml").write_text(yaml.safe_dump(dict(manifest), sort_keys=False),
                                       encoding="utf-8")
    (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True,
                                                 default=str) + "\n", encoding="utf-8")
    return summary


def _slim(paired: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in paired.items() if k not in ("per_cluster", "leave_one_cluster_out")}


# ---------------------------------------------------------------------------------------------
# reports (experiment-report skill; not a run)

REPORT_ROLES = {
    "locomo_ingest": "LoCoMo dev ingest (writer only, session units) of arm {arm}",
    "longmemeval-s_ingest": "LongMemEval-S dev ingest (67 histories, write side only) of arm {arm}",
    "locomo_read": "LoCoMo dev read at 1,024 on the arm's ingest, arm {arm}",
    "locomo_score": "LoCoMo F1 (registered, categories 1-4) of the arm's read run, arm {arm}",
    "changeseq_system": "change-seq per-turn system run (5 rho-10 sequences, budget 1,024), arm "
                        "{arm}",
    "changeseq_score": "change-seq set match of the arm's system run, arm {arm}",
    "graph_extract": "writer over all 25 whole controlled sequences (graph quality and linking), "
                     "arm {arm}",
    "graph_score": "E006 sequence scorer (judge predicate matcher) of the arm's extract run, arm "
                   "{arm}",
    "locomo_merges": "predicate-judge of the committed aliases of the maintenance call (LoCoMo)",
    "graph_merges": "predicate-judge of the committed aliases of the maintenance call (sequences)",
    "longmemeval-s_merges": "predicate-judge of the committed aliases (LongMemEval-S)",
}


def _report_runs(manifest: Mapping[str, Any]) -> list[tuple[str, str, Path]]:
    root = project_root()
    runs = []
    for arm, m in manifest["arms"].items():
        for key, val in m.items():
            for p in (val if isinstance(val, list) else [val]):
                path = Path(p) if Path(p).is_absolute() else root / p
                runs.append((arm, key, path))
                if key in ("locomo_score", "changeseq_score"):
                    rj = json.loads((path / "run.json").read_text(encoding="utf-8"))
                    kind = "read" if key.startswith("locomo") else "system"
                    runs.append((arm, key.replace("score", kind),
                                 Path(rj["upstream"][0]["path"])))
    return runs


def write_reports(manifest: Mapping[str, Any], summary: Mapping[str, Any]) -> list[str]:
    """`report.yaml` for every E015 run of a runs manifest, from its run.json, metrics.json,
    arm.json and the analysis summary. Runs of other experiments named in the manifest (the
    reused LongMemEval-S ingest) are skipped: their reports belong to their experiment."""
    written, seen = [], set()
    for arm, key, d in _report_runs(manifest):
        if d in seen:
            continue
        seen.add(d)
        rj = json.loads((d / "run.json").read_text(encoding="utf-8"))
        if rj["experiment"] != EXPERIMENT:
            continue
        metrics: dict[str, Any] = {}
        n_invalid = None
        mpath = d / "metrics.json"
        if key in ("locomo_score", "changeseq_score"):
            for r in json.loads(mpath.read_text(encoding="utf-8"))["metrics"]:
                if not r.get("stratum"):
                    metrics[r["metric"]] = {k: r.get(k) for k in
                                            ("value", "n_total", "n_scored", "n_invalid")}
                    n_invalid = r.get("n_invalid", n_invalid)
        elif key == "graph_score":
            a = json.loads(mpath.read_text(encoding="utf-8"))["all"]
            metrics = {"anchor": a["anchor"], "loose": a["loose"],
                       "endings": {k: a["endings"][k] for k in
                                   ("gold", "writer", "matched", "recall", "precision")}}
        elif key.endswith("merges"):
            rows = read_jsonl(d / "merges.jsonl")
            metrics = {"merges": len(rows),
                       **{v: sum(r["verdict"] == v for r in rows)
                          for v in ("same", "different", "invalid")}}
            n_invalid = metrics["invalid"]
        elif key.endswith("ingest") or key == "graph_extract":
            target = {"locomo_ingest": "locomo", "longmemeval-s_ingest": "longmemeval-s",
                      "graph_extract": "graph"}[key]
            s = summary["arms"][arm].get(target, {})
            metrics = {k: s.get(k) for k in ("schema_growth", "write_cost", "maintenance")}
            if target == "graph":
                metrics["claim_drops"] = s.get("claim_drops")
        arm_file = d / ARM_FILE
        report = {
            "experiment": EXPERIMENT, "run_id": rj["run_id"], "status": rj["status"],
            "question": REPORT_ROLES[key].format(arm=arm) + " (ablation F: the writer's "
                        "vocabulary policy; compared with the other arms in the analysis)",
            "code_sha": rj["code_sha"],
            "config": {"path": rj["config_path"], "sha256": rj["config_sha256"]},
            "data": [{k: x.get(k) for k in ("benchmark", "version", "manifest_sha256", "split")}
                     for x in rj.get("data", [])],
            "seed": rj["seed"], "environment": rj["environment"],
            "device": rj["environment"].get("device"), "command": rj["command"],
            "upstream": [u["run_id"] for u in rj.get("upstream", [])],
            "failure": rj.get("failure"),
            "counts": {"n_total": rj["n_records"], "n_scored": rj["n_records"],
                       "n_invalid": n_invalid},
            "metrics": metrics,
            "arm": (json.loads(arm_file.read_text(encoding="utf-8")) if arm_file.exists()
                    else {"arm": arm}),
            "artifacts": {"run": d.as_posix(),
                          "metrics": "metrics.json" if mpath.exists() else None,
                          "log": "run.log"},
            "interpretation": "One arm of E015; read against the other arms in "
                              "docs/work/experiments/E015-ablations-f-h.md (Results). "
                              "Development data only.",
            "limitations": ["Writer output differs between runs at temperature 0 (server "
                            "batching); two LoCoMo histories make history-level intervals "
                            "coarse."],
            "reviewed_by": None,
        }
        (d / "report.yaml").write_text(yaml.safe_dump(report, sort_keys=False,
                                                      allow_unicode=True), encoding="utf-8")
        written.append(rj["run_id"])
    return written


# ---------------------------------------------------------------------------------------------
# Entry point


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    def served(p):
        p.add_argument("--config", type=Path, default=CONFIG)
        p.add_argument("--arm", required=True)
        p.add_argument("--base-url", default=None, help="planner/answer endpoint; omitted: the "
                       "fake backend (no number from it is real)")
        p.add_argument("--embed-url", default=None)
        p.add_argument("--writer-url", default=None)
        p.add_argument("--history", action="append", default=None)
        p.add_argument("--run-root", type=Path, default=None)
    bv = sub.add_parser("build-vocab", help="write the frozen vocabularies of the frozen arms")
    bv.add_argument("--config", type=Path, default=CONFIG)
    ing = sub.add_parser("ingest", help="one arm's ingest run on a natural benchmark")
    served(ing)
    ing.add_argument("--target", required=True, choices=["locomo", "longmemeval-s"])
    ing.add_argument("--workers", type=int, default=1)
    rd = sub.add_parser("read", help="one arm's read run on its ingest")
    served(rd)
    rd.add_argument("--upstream", type=Path, required=True)
    rd.add_argument("--budget", type=int, required=True)
    rd.add_argument("--workers", type=int, default=1)
    sy = sub.add_parser("system", help="one arm's system run on the controlled sequences")
    served(sy)
    sy.add_argument("--budget", type=int, required=True)
    sc = sub.add_parser("score", help="set match of a change-seq system run")
    sc.add_argument("--config", type=Path, default=CONFIG)
    sc.add_argument("--system", type=Path, required=True)
    sc.add_argument("--run-root", type=Path, default=None)
    xs = sub.add_parser("extract-sequences", help="one arm's writer over whole sequences")
    xs.add_argument("--config", type=Path, default=CONFIG)
    xs.add_argument("--arm", required=True)
    xs.add_argument("--writer-url", required=True)
    xs.add_argument("--workers", type=int, default=4)
    xs.add_argument("--compute", default=None)
    xs.add_argument("--run-root", type=Path, default=None)
    jm = sub.add_parser("judge-merges", help="judge the committed aliases of a maintenance run")
    jm.add_argument("--config", type=Path, default=CONFIG)
    jm.add_argument("--run", type=Path, required=True)
    jm.add_argument("--judge-url", required=True)
    jm.add_argument("--workers", type=int, default=8)
    jm.add_argument("--run-root", type=Path, default=None)
    an = sub.add_parser("analyse", help="summary over a runs manifest (not a run)")
    an.add_argument("--config", type=Path, default=CONFIG)
    an.add_argument("--manifest", type=Path, required=True)
    an.add_argument("--out", type=Path, required=True)
    rp = sub.add_parser("reports", help="report.yaml of every E015 run of a runs manifest")
    rp.add_argument("--config", type=Path, default=CONFIG)
    rp.add_argument("--manifest", type=Path, required=True)
    rp.add_argument("--summary", type=Path, required=True, help="summary.json of analyse")
    args = parser.parse_args(argv)
    config = load_experiment(args.config)
    if args.command == "reports":
        written = write_reports(yaml.safe_load(args.manifest.read_text(encoding="utf-8")),
                                json.loads(args.summary.read_text(encoding="utf-8")))
        print(f"{len(written)} reports written")
        return 0
    if args.command == "build-vocab":
        record = build_vocab(config)
        print(json.dumps({k: record[k] for k in ("states", "added_names", "frequent_names",
                                                 "seed_rule_aliases", "core_rule_aliases")},
                         indent=2))
        return 0
    if args.command == "score":
        from grace.cli import ablation_c
        run_dir = ablation_c.run_score(score_config(config), args.config, args.system,
                                       command=shlex.join(sys.argv),
                                       out_root=args.run_root or run_root(),
                                       experiment=EXPERIMENT)
        print(f"{run_dir.name}: score -> {run_dir}")
        return 0
    if args.command == "extract-sequences":
        return extract_sequences(config, args.arm, args.writer_url, workers=args.workers,
                                 out_root=args.run_root, compute=args.compute)
    if args.command == "judge-merges":
        run_dir = judge_merges(config, args.run, args.judge_url, out_root=args.run_root,
                               workers=args.workers)
        print(f"{run_dir.name}: probe -> {run_dir}")
        return 0
    if args.command == "analyse":
        manifest = yaml.safe_load(args.manifest.read_text(encoding="utf-8"))
        summary = analyse(config, manifest, args.out)
        print(json.dumps(summary["arms"], indent=1, default=str)[:4000])
        return 0
    client = _client(args, config)
    if args.command == "ingest":
        result = run_ingest(config, args.target, args.arm, client, workers=args.workers,
                            out_root=args.run_root, history_ids=args.history)
    elif args.command == "read":
        result = run_read(config, args.arm, args.upstream, args.budget, client,
                          workers=args.workers, out_root=args.run_root)
    else:
        result = run_system(config, args.arm, args.budget, client, out_root=args.run_root,
                            history_ids=args.history)
    print(f"{result.run_id}: {result.status} -> {result.run_dir}")
    if result.failure:
        print(f"failure: {result.failure}")
    return 0 if result.status == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
