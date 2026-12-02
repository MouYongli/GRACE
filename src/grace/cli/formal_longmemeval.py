"""E019, the formal run on LongMemEval-S, part A (preregistration protocol, sections 2, 7, 8).

    uv run python -m grace.cli.formal_longmemeval lists --check
    uv run python -m grace.cli.formal_longmemeval ingest --shard 1 --base-url <Qwen3-8B> \\
        --embed-url <embeddings> --writer-url <Qwen3-32B> --compute "<reservation>"
    uv run python -m grace.cli.formal_longmemeval probe --ingest <ingest run> [--ingest ...]

Part A is what H2c needs on LongMemEval-S: the writer pass of the main configuration over the
held-out histories of the three main-text strata, and the natural-staleness measurement on the
graphs it extracts. No question is answered and no judge is called. Part B of E019 (reads,
baselines, judges, full history on the long-context models) has its own entry point later.

An entry point only: it adds no measurement. Every command calls the function that produced the
development evidence, with the E019 config `configs/experiments/E019/natural-staleness.yaml`,
which has the shape and the values of the frozen procedure config of E009:

- `ingest`: `grace.eval.runner.harness.stages.run_ingest` (stage `ingest` of the harness, the
  call behind the development ingests `E007-20261128T174321Z-ac51` and `-8bf2`), engine
  `configs/engines/grace.yaml`;
- `probe`: `grace.cli.staleness.measure` (E009), stage `probe`, CPU only, no model call.

So the records have the shape of the development runs (`run.json`, `resolved-config.yaml`,
`changesets.jsonl`, `snapshot/`; `events.jsonl`, `histories.jsonl`, `distribution.json`), which
is what the registered analysis (`grace.cli.registered_analysis --h2c-longmemeval`) reads.
Known properties of the probe records, from the tagged code this entry point does not change:
`distribution.json` carries the intervals of the E009 procedure (2,000 resamples, seed 0) and
the decision rule of E002; the registered interval (10,000 resamples, seed 20261129) is computed
by the registered analysis from `events.jsonl` and does not read `distribution.json`.
`audit-sample.tsv` of a probe run holds message text of the sampled events.

Three things are done here, because the development driver fixes them in module constants:

- the experiment of every record and run directory is `E019` (`grace.cli.staleness` accepts
  the experiments of its table `EXPERIMENTS`; for the duration of one call the table also holds
  `E019` with the entry of E009, in this process only; worker processes get the experiment with
  their job);
- the run root of the probe is the one computed here (`staleness.run_root` is replaced for the
  call), so that a smoke run can be written elsewhere;
- the histories of the ingest are those of the committed list
  `configs/experiments/E019/main-strata-histories.txt` (the 277 held-out histories of the
  knowledge-update, temporal-reasoning and multi-session strata; made from the data after the
  tag by `lists`), split into the shards the config names: shard k of n holds the IDs at the
  positions k-1, k-1+n, ... of the sorted list. One ingest run per shard; the probe takes all
  of them.

`lists` makes the two planned additions from the data, IDs and question types only (no question,
answer or message text is used): the list above and `configs/experiments/E019/sessions.json`
(history ID -> the session IDs of the source, for the session-cluster sensitivity analysis of
protocol section 7; D012 Log reading 24d). `--check` compares what the data gives with the
committed files and with the SHA-256 the config records; `--write` writes the files.

A formal run reads the held-out split of `configs/benchmarks/longmemeval-s.yaml` and is written
under `runs/E019/`. Before anything is created, a formal command

- refuses a worktree with uncommitted or untracked files, and a `--config` other than the
  committed `configs/experiments/E019/natural-staleness.yaml` (its SHA-256 goes into
  `formal-run.json`); a formal ingest takes the workers of the config (`--workers` is refused);
- checks the two list files against the SHA-256 of the config, the list against the held-out
  IDs of the benchmark config, and the mapping against the list;
- requires `--compute` for `ingest` (the reservation of `runs/compute.yaml`; the probe is CPU
  only and may omit it) and the three server URLs; the fake backend is refused;
- lists the earlier runs of the same cell in the run root (ingest: the shard; probe: the one
  measurement) and refuses when one exists, unless `--another-attempt "<reason>"` is given. A
  run is repeated only after an infrastructure failure (protocol section 7); the first completed
  run is the registered one, and an ingest that the post-run counts mark as an infrastructure
  failure (below) is not registered. A run directory of the root without `formal-run.json` is
  an error;
- for `ingest`, asks every server the run names for its model list (`GET <url>/models`, no
  model call): the run's model, the writer and the embedding server must each serve exactly the
  `served_name` of `configs/models/qwen3-8b.yaml`, `configs/models/qwen3-32b.yaml` and the
  `embedding` block of `configs/engines/grace.yaml`, and the writer's window (vLLM's
  `max_model_len`) must be at least 32,768 tokens (D012 Log reading 26); the responses go into
  `formal-run.json`;
- for `probe`, checks every ingest run given: experiment E019, stage `ingest`, completed,
  committed code, the held-out data of the benchmark config, engine `configs/engines/grace.yaml`,
  writer `configs/models/qwen3-32b.yaml`, not a smoke run, a run directory of the formal run root
  and the first registered (completed, not an infrastructure failure) run of its cell; together
  they must hold exactly the histories of the list, each once.

Every formal run directory gets, when it is created, `formal-run.json` (the command, the cell,
the compute reservation, the config and its SHA-256, the workers, the earlier attempts found, the
reason of another attempt, the paths and SHA-256 of the two list files, the server check) and
copies of the two list files (`longmemeval-histories.txt`, `longmemeval-sessions.json`), which
are the files handed to the registered analysis. The harness records are not altered.

After an ingest returns, `formal-run-counts.json` is written next to `formal-run.json` and
printed (D012 Log reading 26): the call records of `calls.jsonl` by model and status, the writer
and embedding calls that failed all their transport attempts, the extraction units given up
(`failures` of `snapshot/<history>/writer/writer.json` at or above the writer's
`max_unit_failures`, information only) and the invalid outputs. Only statuses and failure
counts are read, no result. The ingest is an infrastructure failure if and only if a writer or
embedding call failed all its transport attempts (an embedding call that does so also ends the
run): it is not registered, and the cell is run again with `--another-attempt`. Invalid
outputs are part of the registered procedure and never a ground for a rerun. A run that did not
complete without such a failure is not registered and not marked for a rerun; the integration
owner decides.

`--smoke-root DIR` is the dry run of the same code path on development data: the split is the
development split of the frozen procedure config (E009), the run is written under `DIR`, which
must lie outside `runs/E019/`, and a file `SMOKE.txt`, written when the run directory is
created, says so. A smoke ingest takes its histories from `--history` and may use the fake
backend (`--backend fake`: record shapes only, no model); a smoke probe takes development ingest
runs. A smoke run is not a formal run and no result of it is reported. Without `--smoke-root` a
split that is not held-out is refused, and with it a held-out split is.
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import hashlib
import json
import re
import shlex
import shutil
import sys
import urllib.request
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml

from grace.cli import staleness
from grace.config.paths import REPO_ROOT, shared_dir
from grace.eval.runner.harness import drive, rundir, stages
from grace.eval.runner.harness.drive import ClientSettings

EXPERIMENT = "E019"
BENCHMARK = "longmemeval-s"
CONFIG = REPO_ROOT / "configs" / "experiments" / "E019" / "natural-staleness.yaml"
# The frozen procedure config whose development split a smoke run takes.
SMOKE_SOURCE = "configs/experiments/E009-natural-staleness-distribution.yaml"
BOUND_CONFIG = "configs/benchmarks/longmemeval-s.yaml"
MAIN_STRATA = {"knowledge-update": 63, "temporal-reasoning": 107, "multi-session": 107}
SIDECAR = "formal-run.json"
COUNTS = "formal-run-counts.json"       # post-run counts of an ingest (D012 Log reading 26)
# The writer server's window must hold the largest writer input of the development ingests
# (12,752 tokens) plus the writer's `max_tokens` (12,288, configs/common/writer.yaml); 32,768 is
# the native window of Qwen3-32B (configs/models/qwen3-32b.yaml) and the lower bound required.
WRITER_WINDOW_MIN = 32_768
SMOKE_FILE = "SMOKE.txt"
HISTORIES_COPY = "longmemeval-histories.txt"
SESSIONS_COPY = "longmemeval-sessions.json"
RENAMED_COPY = re.compile(r"#\d+$")     # the adapter's name of a repeated session: `<id>#<n>`
SMOKE_NOTE = ("Smoke run of grace.cli.formal_longmemeval on development data (dry run of the "
              "E019 code path). Not a formal run; no result of it is reported.\n")
LIST_HEADER = (
    "# E019: the held-out LongMemEval-S histories of the three main-text strata\n"
    "# (knowledge-update 63, temporal-reasoning 107, multi-session 107; preregistration\n"
    "# section 6). Planned addition, made from the data after the tag: question IDs and\n"
    "# question types only. One history ID per line, sorted. Written by\n"
    "# `python -m grace.cli.formal_longmemeval lists --write`; do not edit.\n")


class FormalRunError(ValueError):
    """The config, the lists or the run root are not ones a formal (or smoke) run may use."""


def _yaml(path: Path) -> Any:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _run_json(run_dir: Path) -> dict[str, Any] | None:
    path = Path(run_dir) / "run.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


# ---------------------------------------------------------------------------------------------
# The two lists (planned additions)


def read_list(path: Path) -> list[str]:
    """The entries of a list file, as `grace.cli.registered_analysis` reads it."""
    return [line.strip() for line in Path(path).read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")]


def list_text(histories: Sequence[str]) -> str:
    return LIST_HEADER + "".join(f"{h}\n" for h in sorted(histories))


def sessions_text(sessions: Mapping[str, Sequence[str]]) -> str:
    """One line per history, sorted by history ID; the session IDs in the order of the file."""
    rows = [f"{json.dumps(h)}: {json.dumps(list(sessions[h]))}" for h in sorted(sessions)]
    return "{\n" + ",\n".join(rows) + "\n}\n"


def lists_from_data() -> tuple[list[str], dict[str, list[str]], dict[str, int]]:
    """From the held-out split, through `load_split`: the histories of the three main-text
    strata (question type of the gold label), their session IDs in the order of the file, and
    the count per stratum. Only IDs and question types are used.

    The session IDs are those of the source: the adapter renames the n-th occurrence of a
    session inside one history to `<id>#<n>`; the copy is listed once under the ID of the
    source, so that histories that share the session are joined by it."""
    from grace.eval.datasets.benchmarks.splits import load_split

    records = load_split(BENCHMARK, "held-out")
    strata = {g.history_id: g.labels["question_type"] for g in records.gold}
    chosen = sorted(h for h, t in strata.items() if t in MAIN_STRATA)
    sessions: dict[str, list[str]] = {}
    for info in records.histories:
        if info.history_id not in strata or strata[info.history_id] not in MAIN_STRATA:
            continue
        seen = [s.segment_id for s in info.segments]
        ids: list[str] = []
        for segment in seen:
            base = RENAMED_COPY.sub("", segment)
            source = base if base != segment and base in seen else segment
            if source not in ids:
                ids.append(source)
        sessions[info.history_id] = ids
    return chosen, sessions, dict(Counter(strata[h] for h in chosen))


def check_lists(config: Mapping[str, Any]) -> tuple[list[str], dict[str, list[str]], dict]:
    """The committed list and mapping, checked against the config and the frozen benchmark
    config (no data file is opened): SHA-256, 277 distinct held-out IDs, sorted; the mapping
    holds exactly the listed histories, each with a non-empty list of distinct session IDs.
    Returns them with the record written into `formal-run.json`."""
    population = config["population"]
    record = {}
    for key in ("histories", "sessions"):
        path = REPO_ROOT / population[key]
        digest = _sha256(path)
        if digest != population[f"{key}_sha256"]:
            raise FormalRunError(f"{population[key]}: SHA-256 {digest} is not the one of the "
                                 f"config ({population[f'{key}_sha256']})")
        record[key] = {"path": population[key], "sha256": digest}
    histories = read_list(REPO_ROOT / population["histories"])
    held_out = set(_yaml(REPO_ROOT / BOUND_CONFIG)["splits"]["held-out"]["histories"])
    expected = int(population["expected"])
    if expected != sum(MAIN_STRATA.values()) or population["strata"] != MAIN_STRATA:
        raise FormalRunError("the config does not name the registered strata and their counts")
    if len(histories) != expected or len(set(histories)) != expected:
        raise FormalRunError(f"{population['histories']}: {len(histories)} IDs, "
                             f"{len(set(histories))} distinct; {expected} are registered")
    if histories != sorted(histories):
        raise FormalRunError(f"{population['histories']}: the IDs are not sorted")
    if foreign := sorted(set(histories) - held_out):
        raise FormalRunError(f"{len(foreign)} listed histories are not held-out histories of "
                             f"{BOUND_CONFIG}, for example {foreign[:3]}")
    sessions = json.loads((REPO_ROOT / population["sessions"]).read_text(encoding="utf-8"))
    if sorted(sessions) != histories:
        raise FormalRunError(f"{population['sessions']}: its histories are not those of the list")
    for h, ids in sessions.items():
        if not isinstance(ids, list) or not ids or len(set(ids)) != len(ids) or any(
                not isinstance(s, str) or not s for s in ids):
            raise FormalRunError(f"{population['sessions']}: {h} does not have a non-empty list "
                                 "of distinct session IDs")
    return histories, sessions, record


def shard_of(histories: Sequence[str], shard: int, shards: int) -> list[str]:
    """Shard k of n (k from 1): the IDs at the positions k-1, k-1+n, ... of the sorted list."""
    if not 1 <= shard <= shards:
        raise FormalRunError(f"shard {shard} is not one of 1..{shards}")
    return sorted(histories)[shard - 1::shards]


def run_lists(config: Mapping[str, Any], write: bool) -> int:
    histories, sessions, strata = lists_from_data()
    print(f"strata of the list: {json.dumps(strata, sort_keys=True)}; {len(histories)} histories, "
          f"{sum(len(v) for v in sessions.values())} session entries")
    if strata != MAIN_STRATA:
        raise FormalRunError(f"the data gives {strata}; registered: {MAIN_STRATA}")
    population = config["population"]
    texts = {"histories": list_text(histories), "sessions": sessions_text(sessions)}
    status = 0
    for key, text in texts.items():
        path = REPO_ROOT / population[key]
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if write:
            path.write_text(text, encoding="utf-8")
        same = path.is_file() and path.read_text(encoding="utf-8") == text
        bound = digest == population[f"{key}_sha256"]
        print(f"{population[key]}: sha256 {digest}; file {'equal' if same else 'DIFFERS'}; "
              f"config {'equal' if bound else 'DIFFERS'}")
        status |= 0 if same and bound else 1
    return status


# ---------------------------------------------------------------------------------------------
# Config, run root, cells and attempts


def resolve(config: Mapping[str, Any], *, smoke: bool) -> dict[str, Any]:
    """The config `grace.cli.staleness` takes. `smoke` replaces the split by the development
    split of the frozen procedure config. The split kind must match the mode."""
    config = copy.deepcopy(dict(config))
    if config.get("experiment") != EXPERIMENT:
        raise FormalRunError(f"experiment must be {EXPERIMENT}")
    if list(config["benchmarks"]) != [BENCHMARK]:
        raise FormalRunError(f"{EXPERIMENT} measures {BENCHMARK} only")
    if smoke:
        source = _yaml(REPO_ROOT / SMOKE_SOURCE)["benchmarks"][BENCHMARK]
        config["benchmarks"][BENCHMARK]["split"] = source["split"]
    split = config["benchmarks"][BENCHMARK]["split"]
    spec = (_yaml(REPO_ROOT / BOUND_CONFIG)["splits"]).get(split)
    kind = spec["kind"] if spec else None
    if kind != ("development" if smoke else "held-out"):
        raise FormalRunError(f"a {'smoke' if smoke else 'formal'} run of {EXPERIMENT} does not "
                             f"read a split of kind {kind!r}")
    return config


def run_root(config: Mapping[str, Any], smoke_root: Path | None) -> Path:
    """Where the run directories go (`<root>/E019/<run-id>`): `runs/E019/artifacts/<worker>`,
    or the smoke root, which must lie outside `runs/E019/`."""
    home = (shared_dir("runs_root") / EXPERIMENT).resolve()
    if smoke_root is not None:
        root = Path(smoke_root).resolve()
        if root == home or home in root.parents:
            raise FormalRunError(f"a smoke run is not written under {home}")
        return root
    return home / "artifacts" / config["run_worker"]


def _counts(run_dir: Path) -> dict[str, Any] | None:
    path = Path(run_dir) / COUNTS
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _registered(attempt: Mapping[str, Any]) -> bool:
    """A completed run that the post-run counts do not mark as an infrastructure failure. An
    ingest without counts is not registered; a probe has none."""
    if attempt["status"] != "completed":
        return False
    if attempt["cell"].get("stage") != "ingest":
        return True
    return attempt["infrastructure_failure"] is False


def attempts(root: Path, cell: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The runs of `cell` under the run root, oldest first: run ID, start, status, failure and,
    for an ingest, whether its post-run counts mark it as an infrastructure failure (None when
    it has none). The cell of a run is the one its `formal-run.json` records."""
    found = []
    home = Path(root) / EXPERIMENT
    for run_dir in sorted(p for p in home.iterdir() if p.is_dir()) if home.is_dir() else []:
        sidecar = run_dir / SIDECAR
        if not sidecar.is_file():
            raise FormalRunError(f"{run_dir}: a run directory of the formal run root without "
                                 f"{SIDECAR}; it cannot be assigned to a cell")
        if json.loads(sidecar.read_text(encoding="utf-8")).get("cell") != dict(cell):
            continue
        run = _run_json(run_dir) or {}
        counts = _counts(run_dir)
        found.append({"run_id": run.get("run_id", run_dir.name),
                      "started_at": run.get("started_at"), "status": run.get("status"),
                      "failure": run.get("failure"), "cell": dict(cell),
                      "infrastructure_failure": (counts or {}).get("infrastructure_failure")})
    return sorted(found, key=lambda a: (a["started_at"] or "", a["run_id"] or ""))


def check_attempts(earlier: list[dict[str, Any]], reason: str | None) -> None:
    for a in earlier:
        infra = (" (infrastructure failure, D012 Log reading 26)"
                 if a.get("infrastructure_failure") else "")
        print(f"earlier attempt: {a['run_id']} started {a['started_at']} status {a['status']}"
              + (f" ({a['failure']})" if a.get("failure") else "") + infra)
    if any(_registered(a) for a in earlier) and not reason:
        raise FormalRunError("a completed run of this cell exists; the first completed run is "
                             "the registered one. A further run needs --another-attempt "
                             "\"<reason>\" and is reported as additional")
    if earlier and not reason:
        raise FormalRunError("earlier attempts of this cell exist and none is registered; a "
                             "rerun is allowed only after an infrastructure failure (D012 Log "
                             "reading 26) or as the integration owner decides: pass "
                             "--another-attempt \"<reason>\"")


def check_ingest_runs(ingests: Sequence[Path], config: Mapping[str, Any],
                      histories: Sequence[str], root: Path) -> None:
    """A formal probe takes formal ingest runs of E019 that together hold exactly the listed
    histories, each once; each is a run directory of the formal run root `root` and the first
    registered run of its cell (completed, not an infrastructure failure by its post-run
    counts)."""
    bound = _yaml(REPO_ROOT / BOUND_CONFIG)
    expected = [(BENCHMARK, "held-out", bound["manifest_sha256"])]
    home = (Path(root) / EXPERIMENT).resolve()
    held: list[str] = []
    for ingest in ingests:
        ingest = Path(ingest)
        run = _run_json(ingest)
        if run is None or not (ingest / "resolved-config.yaml").is_file():
            raise FormalRunError(f"{ingest}: not a run directory")
        resolved = _yaml(ingest / "resolved-config.yaml") or {}
        data = [(d.get("benchmark"), d.get("split"), d.get("manifest_sha256"))
                for d in run.get("data") or []]
        writer = ((resolved.get("model") or {}).get("writer") or {}).get("model_config")
        sidecar = (json.loads((ingest / SIDECAR).read_text(encoding="utf-8"))
                   if (ingest / SIDECAR).is_file() else {})
        cell = sidecar.get("cell") or {}
        counts = _counts(ingest)
        inside = ingest.resolve().parent == home
        first: list[str] = []
        if inside and cell.get("stage") == "ingest":
            first = [a["run_id"] for a in attempts(root, cell) if _registered(a)][:1]
        problems = [name for name, ok in (
            (f"not a run directory of the formal run root {home}", inside),
            (f"the cell of its {SIDECAR} is not an ingest cell: {cell}",
             cell.get("stage") == "ingest"),
            (f"no {COUNTS}", counts is not None),
            (f"an infrastructure failure by its {COUNTS} (D012 Log reading 26)",
             counts is None or counts.get("infrastructure_failure") is False),
            (f"not the first registered run of its cell, which is {first}: the first completed "
             "run is the registered one",
             not (inside and cell.get("stage") == "ingest") or first == [run.get("run_id")]),
        ) if not ok]
        problems += [name for name, ok in (
            ("a smoke run", not (ingest / SMOKE_FILE).exists()),
            (f"no {SIDECAR}", (ingest / SIDECAR).is_file()),
            (f"experiment is not {EXPERIMENT}", run.get("experiment") == EXPERIMENT),
            ("stage is not ingest", run.get("stage") == "ingest"),
            ("status is not completed", run.get("status") == "completed"),
            ("code_dirty is not false", run.get("code_dirty") is False),
            (f"data {data} is not the held-out data {expected}", data == expected),
            (f"engine_config is {resolved.get('engine_config')!r}",
             resolved.get("engine_config") == config["ingest"]["engine"]),
            (f"writer model is {writer!r}", writer == config["ingest"]["models"]["writer"]),
        ) if not ok]
        if problems:
            raise FormalRunError(f"{ingest}: " + "; ".join(problems))
        held += list(resolved.get("histories") or [])
    if repeated := sorted(h for h, n in Counter(held).items() if n > 1):
        raise FormalRunError(f"{len(repeated)} histories are in more than one ingest run, for "
                             f"example {repeated[:3]}")
    if set(held) != set(histories):
        raise FormalRunError(
            f"the ingest runs hold {len(held)} histories; {len(set(histories) - set(held))} of "
            f"the {len(histories)} listed ones are missing and {len(set(held) - set(histories))} "
            "are not on the list")


# ---------------------------------------------------------------------------------------------
# Servers (before a formal ingest) and post-run counts (after it); D012 Log reading 26


def served_models(base_url: str, timeout: float = 10.0) -> Any:
    """The reply of an OpenAI-compatible server to `GET <base_url>/models`. Not a model call:
    nothing is generated."""
    with urllib.request.urlopen(base_url.rstrip("/") + "/models", timeout=timeout) as reply:
        return json.loads(reply.read().decode("utf-8"))


def ingest_endpoints(config: Mapping[str, Any], urls: Mapping[str, str]
                     ) -> list[tuple[str, str, str]]:
    """(role, base URL, served name) of every server an ingest names: the run's model (named,
    no call), the writer and the embedding server of the engine."""
    models = config["ingest"]["models"]
    engine = _yaml(REPO_ROOT / config["ingest"]["engine"])
    return [("run model", urls["base"], _yaml(REPO_ROOT / models["answer"])["served_name"]),
            ("writer", urls["writer"], _yaml(REPO_ROOT / models["writer"])["served_name"]),
            ("embedding", urls["embed"], engine["embedding"]["served_name"])]


def check_servers(wanted: Sequence[tuple[str, str, str]]) -> list[dict[str, Any]]:
    """Every server answers `GET /models` and serves exactly the expected name, and the writer's
    window (`max_model_len`) is at least `WRITER_WINDOW_MIN`; otherwise the command is refused
    before a run directory exists. Returns the replies, for `formal-run.json`."""
    found, problems = [], []
    for role, url, name in wanted:
        try:
            reply = served_models(url)
        except (OSError, ValueError) as error:          # URLError is an OSError
            problems.append(f"the {role} server at {url} does not answer ({error})")
            continue
        data = reply.get("data") if isinstance(reply, dict) else None
        entries = [m for m in data or [] if isinstance(m, dict)]
        ids = [m.get("id") for m in entries]
        windows = [m.get("max_model_len") for m in entries]
        if ids != [name]:
            problems.append(f"the {role} server at {url} serves {ids}, not [{name!r}]")
        elif role == "writer" and not (isinstance(windows[0], int)
                                       and windows[0] >= WRITER_WINDOW_MIN):
            problems.append(f"the writer server at {url} has max_model_len {windows[0]!r}; at "
                            f"least {WRITER_WINDOW_MIN} is required")
        found.append({"role": role, "base_url": url, "served_name": name, "served": ids,
                      "max_model_len": windows, "reply": reply})
    if problems:
        raise FormalRunError("; ".join(problems))
    return found


def ingest_counts(run_dir: Path, config: Mapping[str, Any]) -> dict[str, Any]:
    """The post-run counts of an ingest run (D012 Log reading 26), from the statuses of
    `calls.jsonl` and the `failures` of the writer states only; no result is read.

    A write-side call (writer or embedding) failed all its transport attempts when a record of
    it has status `failed` at the last attempt (`pipeline.transport_attempts` of
    configs/common/budgets.yaml); that, and only that, makes the run an infrastructure failure.
    An embedding call that fails all its attempts is raised by the harness and ends the run; its
    records are in the ledger before it raises, so it is counted here as well. Units given up
    (a count in `failures` at or above the writer's `max_unit_failures`) and invalid outputs are
    information: invalid outputs are part of the registered procedure."""
    run_dir = Path(run_dir)
    engine = _yaml(REPO_ROOT / config["ingest"]["engine"])
    writer = _yaml(REPO_ROOT / config["ingest"]["models"]["writer"])
    labels = {f"{writer['hf_repo']}@{writer['revision']}": "writer",
              f"{engine['embedding']['hf_repo']}@{engine['embedding']['revision']}":
                  "embedding"}
    last = int(drive.budgets()["pipeline"]["transport_attempts"])
    limit = int(_yaml(REPO_ROOT / engine["params"]["writer"])["max_unit_failures"])
    statuses: dict[str, Counter] = {}
    exhausted: Counter = Counter()
    transport_failed_by_history: Counter = Counter()    # writer records `failed`, any attempt
    calls = run_dir / "calls.jsonl"
    if calls.is_file():
        with calls.open(encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                record = json.loads(line)
                model = record.get("model")
                role = labels.get(model, "other")
                statuses.setdefault(model, Counter())[record.get("status")] += 1
                if record.get("status") != "failed":
                    continue
                if int(record.get("attempt", 0)) >= last:
                    exhausted[role] += 1
                if role == "writer":
                    transport_failed_by_history[record.get("history_id")] += 1
    given_up: list[tuple[str, int]] = []           # (history, failures) of every unit given up
    failures_sum = 0
    states = sorted(run_dir.glob("snapshot/*/writer/writer.json"))
    for path in states:
        state = json.loads(path.read_text(encoding="utf-8"))
        history = state.get("history_id") or path.parent.parent.name
        for value in (state.get("failures") or {}).values():
            failures_sum += int(value)
            if int(value) >= limit:
                given_up.append((history, int(value)))
    by_role = {role: dict(statuses.get(label, {})) for label, role in labels.items()}
    other = {m: dict(c) for m, c in statuses.items() if m not in labels}
    counts = {
        "calls_jsonl": calls.is_file(), "writer_states": len(states),
        "transport_attempts": last, "max_unit_failures": limit,
        "records_by_role_and_status": by_role, "records_of_other_models": other,
        "writer_transport_failed_records": by_role["writer"].get("failed", 0),
        "writer_calls_failed_all_attempts": exhausted["writer"],
        "writer_calls_failed_all_attempts_by_writer_state": failures_sum,
        "embedding_transport_failed_records": by_role["embedding"].get("failed", 0),
        "embedding_calls_failed_all_attempts": exhausted["embedding"],
        "other_calls_failed_all_attempts": exhausted["other"],
        "writer_invalid_outputs": by_role["writer"].get("invalid_output", 0),
        "units_given_up": len(given_up),
        "units_given_up_in_a_history_with_a_transport_failed_writer_call": sum(
            1 for h, _ in given_up if transport_failed_by_history[h]),
        "units_given_up_attribution": (
            "by history only: a writer call record carries the history and the last version "
            "of its unit, the writer state keys a unit by its first version, and the unit "
            "bounds are not in the records this count reads, so a transport-failed call is "
            "not attributed to a unit. In the tagged updater (updater.py, `_unit`) a unit's "
            "count in `failures` grows only when its extraction call failed all transport "
            "attempts; invalid outputs split the unit or commit it empty without counting."),
    }
    reasons = [f"{n} {text}" for n, text in (
        (counts["writer_calls_failed_all_attempts"],
         f"writer calls failed all {last} transport attempts"),
        (counts["embedding_calls_failed_all_attempts"],
         f"embedding calls failed all {last} transport attempts"),
    ) if n]
    run = _run_json(run_dir) or {}
    status = run.get("status")
    counts.update({"run_status": status, "run_failure": run.get("failure"),
                   "infrastructure_failure": bool(reasons),
                   "infrastructure_failure_reasons": reasons,
                   "registered": status == "completed" and not reasons})
    if status != "completed" and not reasons:
        counts["decision"] = ("not completed and not an infrastructure failure under D012 Log "
                              "reading 26: not registered and not marked for a rerun; the "
                              "integration owner decides")
    return counts


def print_counts(counts: Mapping[str, Any]) -> None:
    print(f"post-run counts ({COUNTS}): writer records by status "
          f"{json.dumps(counts['records_by_role_and_status']['writer'], sort_keys=True)}; "
          f"embedding records by status "
          f"{json.dumps(counts['records_by_role_and_status']['embedding'], sort_keys=True)}; "
          f"records of other models {json.dumps(counts['records_of_other_models'])}")
    print(f"writer calls failed in transport (records): "
          f"{counts['writer_transport_failed_records']}; failed all attempts: "
          f"{counts['writer_calls_failed_all_attempts']} (writer states: "
          f"{counts['writer_calls_failed_all_attempts_by_writer_state']}); "
          f"embedding calls failed all attempts: {counts['embedding_calls_failed_all_attempts']}; "
          f"invalid outputs: {counts['writer_invalid_outputs']}; units given up (information): "
          f"{counts['units_given_up']}, of which in a history with a transport-failed writer "
          f"call: {counts['units_given_up_in_a_history_with_a_transport_failed_writer_call']}")
    if counts["infrastructure_failure"]:
        print("INFRASTRUCTURE FAILURE under D012 Log reading 26: "
              + "; ".join(counts["infrastructure_failure_reasons"])
              + ". This ingest is not registered; remove the cause and run the cell again with "
              "--another-attempt \"<reason>\".")
    elif counts["run_status"] != "completed":
        print(f"the run is {counts['run_status']}, not completed. It is not an infrastructure "
              "failure under D012 Log reading 26 (no write-side call failed all its transport "
              "attempts); it is not registered and not marked for a rerun: the integration "
              "owner decides.")
    else:
        print("no infrastructure failure under D012 Log reading 26 (no writer or embedding "
              "call failed all its transport attempts); invalid outputs are part of the "
              "registered procedure, and units given up are reported as information.")


@contextlib.contextmanager
def as_e019(config: Mapping[str, Any], root: Path) -> Iterator[None]:
    """For the duration of one call: `grace.cli.staleness` accepts and records the experiment
    E019 (with the config keys and upstream kinds of E009), its config loader returns `config`
    and its runs go under `root`."""
    saved = staleness.load_experiment, staleness.run_root
    had = EXPERIMENT in staleness.EXPERIMENTS
    staleness.EXPERIMENTS.setdefault(EXPERIMENT, staleness.EXPERIMENTS["E009"])
    staleness.load_experiment = lambda path: copy.deepcopy(dict(config))
    staleness.run_root = lambda _config=None: root
    try:
        yield
    finally:
        staleness.load_experiment, staleness.run_root = saved
        if not had:
            del staleness.EXPERIMENTS[EXPERIMENT]


@contextlib.contextmanager
def marked_run_dirs(smoke: bool, sidecar: Mapping[str, Any] | None,
                    copies: Mapping[str, Path]) -> Iterator[list[Path]]:
    """Every run directory created during the call gets its marker at creation: `SMOKE.txt`
    for a smoke run; `formal-run.json` and the copies of the list files for a formal run."""
    created: list[Path] = []
    original = rundir.create

    def create(parent: Path, experiment: str, run_id: str | None = None) -> Path:
        path = original(parent, experiment, run_id)
        if smoke:
            (path / SMOKE_FILE).write_text(SMOKE_NOTE, encoding="utf-8")
        else:
            (path / SIDECAR).write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")
            for name, source in copies.items():
                shutil.copyfile(source, path / name)
        created.append(path)
        return path

    rundir.create = create
    try:
        yield created
    finally:
        rundir.create = original


# ---------------------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grace.cli.formal_longmemeval",
                                     description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    def command(name: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name)
        p.add_argument("--config", type=Path, default=CONFIG)
        if name != "lists":
            p.add_argument("--smoke-root", type=Path, default=None,
                           help="dry run on development data, written under this directory")
            p.add_argument("--compute", default=None,
                           help="reservation of runs/compute.yaml used by the run")
            p.add_argument("--another-attempt", default=None, metavar="REASON",
                           help="why this cell is run again (infrastructure failure only)")
        return p

    lists = command("lists")
    mode = lists.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true",
                      help="compare the data with the committed files and the config")
    mode.add_argument("--write", action="store_true", help="write the two files from the data")
    i = command("ingest")
    i.add_argument("--shard", type=int, default=None, help="1..n, n = ingest.shards of the config")
    i.add_argument("--history", action="append", default=None,
                   help="smoke runs only: the development histories to ingest")
    i.add_argument("--backend", choices=["client", "fake"], default="client",
                   help="fake: smoke runs only (record shapes, no model)")
    i.add_argument("--base-url", default=None, help="the run's model (Qwen3-8B); an ingest "
                   "makes no planner or answer call")
    i.add_argument("--embed-url", default=None)
    i.add_argument("--writer-url", default=None, help="the writer (Qwen3-32B)")
    i.add_argument("--workers", type=int, default=None)
    p = command("probe")
    p.add_argument("--ingest", type=Path, action="append", required=True,
                   help="a completed E019 ingest run; repeat for every shard")
    p.add_argument("--processes", type=int, default=None)
    args = parser.parse_args(argv)
    line = " ".join(["python", "-m", "grace.cli.formal_longmemeval",
                     *(shlex.quote(a) for a in (argv if argv is not None else sys.argv[1:]))])
    raw = _yaml(args.config)
    if args.command == "lists":
        return run_lists(raw, args.write)

    smoke = args.smoke_root is not None
    config = resolve(raw, smoke=smoke)
    root = run_root(config, args.smoke_root)
    split = config["benchmarks"][BENCHMARK]["split"]
    compute = args.compute or ("none (CPU only)" if args.command == "probe" else None)
    sidecar, copies, history_ids = None, {}, None
    if args.command == "ingest":
        if smoke:
            if not args.history or args.shard is not None:
                raise FormalRunError("a smoke ingest takes --history and no --shard")
        elif args.history or args.shard is None or args.backend != "client":
            raise FormalRunError("a formal ingest takes --shard, no --history and the client "
                                 "backend")
        elif args.workers is not None:
            raise FormalRunError("a formal ingest takes the workers of the config; --workers "
                                 "is for smoke runs")
        if args.backend == "client" and not (args.base_url and args.embed_url
                                             and args.writer_url):
            raise FormalRunError("the client backend needs --base-url, --embed-url and "
                                 "--writer-url")
        history_ids = list(args.history or [])
    if not smoke:
        code = rundir.code_state()
        if code.dirty:
            raise FormalRunError("the worktree has uncommitted or untracked files; a formal "
                                 "run is made from committed code")
        if Path(args.config).resolve() != CONFIG.resolve():
            raise FormalRunError(f"{args.config}: a formal run reads the committed config "
                                 f"{drive.repo_relative(CONFIG)} only")
        if compute is None:
            raise FormalRunError(f"a formal {args.command} needs --compute, the reservation of "
                                 "runs/compute.yaml it uses")
        histories, _, lists_record = check_lists(config)
        population = config["population"]
        copies = {HISTORIES_COPY: REPO_ROOT / population["histories"],
                  SESSIONS_COPY: REPO_ROOT / population["sessions"]}
        if args.command == "ingest":
            shards = int(config["ingest"]["shards"])
            history_ids = shard_of(histories, args.shard, shards)
            cell = {"stage": "ingest", "engine_config": config["ingest"]["engine"],
                    "shard": f"{args.shard}/{shards}"}
        else:
            check_ingest_runs(args.ingest, config, histories, root)
            cell = {"stage": "probe", "measurement": "natural-staleness", "benchmark": BENCHMARK}
        earlier = attempts(root, cell)
        check_attempts(earlier, args.another_attempt)
        servers = None
        if args.command == "ingest":
            servers = check_servers(ingest_endpoints(config, {
                "base": args.base_url, "writer": args.writer_url, "embed": args.embed_url}))
            for s in servers:
                print(f"server check: {s['role']} at {s['base_url']} serves {s['served']}, "
                      f"max_model_len {s['max_model_len']}")
        sidecar = {"experiment": EXPERIMENT, "command": line, "cell": cell, "compute": compute,
                   "code_sha": code.sha,
                   "config": {"path": drive.repo_relative(args.config),
                              "sha256": _sha256(args.config)},
                   "workers": (int(config["ingest"]["workers"]) if args.command == "ingest"
                               else None),
                   "servers": servers, "earlier_attempts": earlier,
                   "another_attempt_reason": args.another_attempt, "lists": lists_record,
                   "histories": len(history_ids) if history_ids is not None else len(histories)}
    failure, infrastructure = None, False
    with marked_run_dirs(smoke, sidecar, copies) as created:
        if args.command == "ingest":
            models = config["ingest"]["models"]
            client = None
            if args.backend == "client":
                client = ClientSettings(args.base_url, REPO_ROOT / models["answer"],
                                        args.embed_url, writer_url=args.writer_url)
            try:
                result = stages.run_ingest(
                    engine_config=REPO_ROOT / config["ingest"]["engine"], benchmark=BENCHMARK,
                    split=split, experiment=EXPERIMENT, run_root=root,
                    seed=int(config["seed"]), history_ids=history_ids, client=client,
                    command=line, workers=args.workers or int(config["ingest"]["workers"]))
                run_dir, status, failure = result.run_dir, result.status, result.failure
            except Exception:
                if not created:
                    raise
                run_dir = created[-1]       # the harness recorded the failure before raising
                written = _run_json(run_dir) or {}
                status, failure = written.get("status"), written.get("failure")
            counts = ingest_counts(run_dir, config)
            (Path(run_dir) / COUNTS).write_text(json.dumps(counts, indent=2) + "\n",
                                                encoding="utf-8")
            print_counts(counts)
            infrastructure = counts["infrastructure_failure"]
        else:
            with as_e019(config, root):
                run_dir = staleness.measure(
                    args.config, [Path(d) for d in args.ingest], processes=args.processes,
                    command=line, label="LongMemEval-S, " + (
                        "development histories (smoke run)" if smoke else
                        "held-out histories of the three main-text strata"))
            written = _run_json(run_dir) or {}
            status, failure = written.get("status"), written.get("failure")
    print(f"{run_dir}: {status}" + (f" ({failure})" if failure else "")
          + (" (infrastructure failure: not registered)" if infrastructure else "")
          + (" (smoke run, not a formal run)" if smoke else ""))
    return 0 if status == "completed" and not infrastructure else 1


if __name__ == "__main__":
    raise SystemExit(main())
