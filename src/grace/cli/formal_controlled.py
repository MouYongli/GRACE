"""E016, the formal run on the controlled sequences (preregistration protocol, section 8).

    uv run python -m grace.cli.formal_controlled gold-probe --schedule per_turn
    uv run python -m grace.cli.formal_controlled ingest --base-url <Qwen3-8B> \\
        --embed-url <embeddings> --writer-url <Qwen3-32B>
    uv run python -m grace.cli.formal_controlled extracted-probe --ingest <ingest run> \\
        --schedule per_turn --judge-url <Qwen3-8B> --compute "<reservation>"
    uv run python -m grace.cli.formal_controlled run --system grace --reader qwen3-8b
    uv run python -m grace.cli.formal_controlled score --run <system run>

An entry point only: it adds no measurement. Every command calls the function of the development
driver whose procedure the protocol tells E016 to repeat, with the E016 config of the same shape
under `configs/experiments/E016/`:

- `gold-probe`: `grace.cli.ablation_a.run_probe` (E003), config `gold.yaml`;
- `ingest`, `extracted-probe`: `grace.cli.ablation_a_extracted.run_ingest` and `run_probe`
  (E008), config `extracted.yaml`;
- `run`, `score`: `grace.cli.reader_scale.run` and `grace.cli.ablation_c.run_score` (the
  development comparison of T037 and E022), config `accuracy.yaml`.

So the records have the shape of the development runs (`run.json`, `resolved-config.yaml`,
`instances.jsonl`, `sequences.jsonl`, `metrics.json`, `scores.jsonl`), which is what the
registered analysis (`grace.cli.registered_analysis`) reads. Two things are done here, because
the development drivers fix them in module constants and in their config loaders:

- the experiment of every record and run directory is `E016` (the drivers' `EXPERIMENT`
  constants are set for the duration of one call, in this process only; worker processes do not
  read them);
- the benchmark binding a config names by path (`configs/benchmarks/change-seq.yaml`, the bound
  config) is read and passed as the inline benchmark config the drivers take, with the split the
  config names; `accuracy.yaml` names its histories by a rule (`{density: 10, expected: 300}`),
  which is resolved to the sequence IDs of that split (`<family>-rho10-L<length>-<index>`).

A formal run reads a held-out split and is written under `runs/E016/` (the run root the config
names). `--smoke-root DIR` is the dry run of the same code path on development data: the data
binding of the E016 config is replaced by the development binding of the frozen procedure config
(E003, E008 or T037), the run is written under `DIR`, which must lie outside `runs/E016/`, and a
file `SMOKE.txt` in the run directory says so. A smoke run is not a formal run and no result of
it is reported. Without `--smoke-root` a split that is not held-out is refused, and with it a
held-out split is.
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import re
import shlex
import sys
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import yaml

from grace.cli import ablation_a, ablation_a_extracted, ablation_c, reader_scale
from grace.config.paths import REPO_ROOT, shared_dir

EXPERIMENT = "E016"
CONFIG_DIR = REPO_ROOT / "configs" / "experiments" / "E016"
CONFIGS = {"gold": CONFIG_DIR / "gold.yaml", "extracted": CONFIG_DIR / "extracted.yaml",
           "accuracy": CONFIG_DIR / "accuracy.yaml"}
# The frozen procedure configs whose development binding a smoke run takes.
SMOKE_SOURCE = {"gold": "configs/experiments/E003-ablation-a-gold.yaml",
                "extracted": "configs/experiments/E008-ablation-a-extracted.yaml",
                "accuracy": "configs/experiments/T037-date-rendering.yaml"}
BINDING_KEYS = ("benchmark", "version", "data_root", "manifest_sha256", "extra_manifests",
                "adapter", "splits")
TARGET = "change-seq"
SEQUENCE_ID = re.compile(r"^(?P<family>.+)-rho(?P<density>\d+)-L\d+-\d+$")
SMOKE_NOTE = ("Smoke run of grace.cli.formal_controlled on development data (dry run of the E016 "
              "code path). Not a formal run; no result of it is reported.\n")


class FormalRunError(ValueError):
    """The config or the run root is not one a formal (or a smoke) run of E016 may use."""


def _yaml(path: Path) -> Any:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def binding(ref: Any) -> dict[str, Any]:
    """The inline benchmark config of a `config:` entry: a mapping as it stands, or the content
    of the benchmark config file a repository path names (binding keys only)."""
    if isinstance(ref, Mapping):
        return dict(ref)
    if not isinstance(ref, str):
        raise FormalRunError(f"benchmark config must be a mapping or a repository path: {ref!r}")
    raw = _yaml(REPO_ROOT / ref)
    return {k: raw[k] for k in BINDING_KEYS if raw.get(k) is not None}


def split_kind(inline: Mapping[str, Any], split: str) -> str:
    spec = (inline.get("splits") or {}).get(split)
    if spec is None:
        raise FormalRunError(f"the benchmark config has no split {split!r}")
    return spec["kind"]


def histories_by_rule(rule: Any, inline: Mapping[str, Any], split: str) -> list[str]:
    """`{density: D, expected: N}` -> the sorted sequence IDs of the split at revision density D;
    a list is returned as it stands. Any other count than N is an error."""
    if isinstance(rule, list):
        return list(rule)
    if not isinstance(rule, Mapping) or set(rule) != {"density", "expected"}:
        raise FormalRunError(f"histories must be a list or {{density, expected}}: {rule!r}")
    chosen = []
    for sid in sorted(inline["splits"][split]["histories"]):
        match = SEQUENCE_ID.match(sid)
        if match is None:
            raise FormalRunError(f"{sid!r} is not a sequence ID of the generator")
        if int(match["density"]) == int(rule["density"]):
            chosen.append(sid)
    if len(chosen) != int(rule["expected"]):
        raise FormalRunError(f"{len(chosen)} sequences at density {rule['density']}; "
                             f"the config expects {rule['expected']}")
    return chosen


def resolve(part: str, config: Mapping[str, Any], *, smoke: bool) -> dict[str, Any]:
    """The config the development driver takes: the binding inline, the histories listed.
    `smoke` replaces the data binding by the development binding of the frozen procedure
    config. The split kind must match the mode (held-out for a formal run, development for a
    smoke run)."""
    config = copy.deepcopy(dict(config))
    if config.get("experiment") != EXPERIMENT:
        raise FormalRunError(f"experiment must be {EXPERIMENT}")
    source = _yaml(REPO_ROOT / SMOKE_SOURCE[part]) if smoke else None
    if part == "accuracy":
        target = config["targets"][TARGET]
        if smoke:
            dev = source["targets"][TARGET]
            target.update(split=dev["split"], config=dev["config"], histories=dev["histories"])
        target["config"] = binding(target["config"])
        target["histories"] = histories_by_rule(target["histories"], target["config"],
                                                target["split"])
        inline, split = target["config"], target["split"]
    else:
        if smoke:
            config["benchmark"] = copy.deepcopy(source["benchmark"])
        config["benchmark"]["config"] = binding(config["benchmark"]["config"])
        inline, split = config["benchmark"]["config"], config["benchmark"]["split"]
    kind = split_kind(inline, split)
    if kind != ("development" if smoke else "held-out"):
        raise FormalRunError(f"a {'smoke' if smoke else 'formal'} run of {EXPERIMENT} does not "
                             f"read a split of kind {kind!r}")
    return config


def formal_root(sub: str) -> Path:
    return shared_dir("runs_root") / sub


def run_root(part: str, config: Mapping[str, Any], smoke_root: Path | None) -> Path:
    """Where the run directories go: the config's run root under `runs/E016/`, or the smoke
    root, which must lie outside `runs/E016/`."""
    home = (shared_dir("runs_root") / EXPERIMENT).resolve()
    if smoke_root is not None:
        root = Path(smoke_root).resolve()
        if root == home or home in root.parents:
            raise FormalRunError(f"a smoke run is not written under {home}")
        return root
    if part == "accuracy":
        root = formal_root(config["run_root"])
    else:
        root = home / "artifacts" / config["run_worker"]
    if home not in root.resolve().parents:
        raise FormalRunError(f"a formal run of {EXPERIMENT} is written under {home}, not {root}")
    return root


@contextlib.contextmanager
def as_e016(part: str, *, smoke: bool) -> Iterator[None]:
    """For the duration of one call: the development driver of `part` records the experiment
    E016 and its config loader returns the resolved config (`resolve`)."""
    module = {"gold": ablation_a, "extracted": ablation_a_extracted,
              "accuracy": reader_scale}[part]
    constant = "EXPERIMENTS" if part == "accuracy" else "EXPERIMENT"
    saved = getattr(module, constant), module.load_experiment
    setattr(module, constant, (EXPERIMENT,) if part == "accuracy" else EXPERIMENT)
    original = saved[1]

    def load_experiment(path: Path) -> dict[str, Any]:
        return resolve(part, original(path), smoke=smoke)

    module.load_experiment = load_experiment
    try:
        yield
    finally:
        setattr(module, constant, saved[0])
        module.load_experiment = saved[1]


def mark_smoke(run_dir: Path, smoke: bool) -> None:
    if smoke:
        (Path(run_dir) / "SMOKE.txt").write_text(SMOKE_NOTE, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grace.cli.formal_controlled",
                                     description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    def command(name: str, part: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name)
        p.set_defaults(part=part)
        p.add_argument("--config", type=Path, default=CONFIGS[part])
        p.add_argument("--smoke-root", type=Path, default=None,
                       help="dry run on development data, written under this directory")
        return p

    g = command("gold-probe", "gold")
    g.add_argument("--schedule", choices=ablation_a.SCHEDULES, required=True)
    g.add_argument("--processes", type=int, default=None)
    i = command("ingest", "extracted")
    i.add_argument("--base-url", required=True)
    i.add_argument("--embed-url", required=True)
    i.add_argument("--writer-url", required=True)
    i.add_argument("--workers", type=int, default=None)
    e = command("extracted-probe", "extracted")
    e.add_argument("--ingest", type=Path, required=True, help="the completed E016 ingest run")
    e.add_argument("--schedule", choices=ablation_a_extracted.SCHEDULES, required=True)
    e.add_argument("--judge-url", default=None)
    e.add_argument("--compute", default=None, help="reservation copied into run.json")
    e.add_argument("--processes", type=int, default=None)
    r = command("run", "accuracy")
    r.add_argument("--system", required=True)
    r.add_argument("--reader", required=True)
    s = command("score", "accuracy")
    s.add_argument("--run", type=Path, required=True, help="the completed E016 system run")
    args = parser.parse_args(argv)
    line = " ".join(["python", "-m", "grace.cli.formal_controlled",
                     *(shlex.quote(a) for a in (argv if argv is not None else sys.argv[1:]))])
    smoke = args.smoke_root is not None
    part = args.part
    with as_e016(part, smoke=smoke):
        module = {"gold": ablation_a, "extracted": ablation_a_extracted,
                  "accuracy": reader_scale}[part]
        config = module.load_experiment(args.config)
        root = run_root(part, config, args.smoke_root)
        if args.command == "gold-probe":
            run_dir, status = ablation_a.run_probe(args.config, args.schedule, root=root,
                                                   processes=args.processes, command=line)
        elif args.command == "ingest":
            result = ablation_a_extracted.run_ingest(
                args.config, base_url=args.base_url, embed_url=args.embed_url,
                writer_url=args.writer_url, workers=args.workers, command=line, root=root)
            run_dir, status = result.run_dir, result.status
        elif args.command == "extracted-probe":
            run_dir, status = ablation_a_extracted.run_probe(
                args.config, args.ingest, args.schedule, judge_url=args.judge_url, root=root,
                processes=args.processes, command=line, compute=args.compute)
        elif args.command == "run":
            saved, sys.argv = sys.argv, shlex.split(line)   # the harness records sys.argv
            try:
                result = reader_scale.run(config, TARGET, args.system, args.reader,
                                          out_root=root)
            finally:
                sys.argv = saved
            run_dir, status = result.run_dir, result.status
        else:
            run_dir = ablation_c.run_score(reader_scale.score_config(config), args.config,
                                           args.run, command=line, out_root=root,
                                           experiment=EXPERIMENT)
            status = "completed"
    mark_smoke(run_dir, smoke)
    print(f"{run_dir}: {status}" + (" (smoke run, not a formal run)" if smoke else ""))
    return 0 if status == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
