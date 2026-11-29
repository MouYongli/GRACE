"""E008, ablation A on extracted graphs: stale content reaching the answering LLM per strategy, and
how much of it is due to extraction rather than detection.

    uv run python -m grace.cli.ablation_a_extracted ingest \\
        --config configs/experiments/E008-ablation-a-extracted.yaml \\
        --base-url <8B url> --embed-url <embedding url> --writer-url <32B url>

- `ingest` (stage `ingest`): one shared harness ingest (`stages.run_ingest`) of the config's
  development sequences with the engine of `ingest.engine` (GRACE's main configuration); every
  message is written, then `finish()`, and the snapshot is saved.

Development data only (the config's split must be of kind `development`).
"""

from __future__ import annotations

import argparse
import shlex
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from grace.config.paths import REPO_ROOT, shared_dir
from grace.eval.datasets.benchmarks.base import BenchmarkConfig
from grace.eval.runner.harness import stages
from grace.eval.runner.harness.drive import ClientSettings

EXPERIMENT = "E008"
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
    return config


def benchmark_config(config: Mapping[str, Any]) -> BenchmarkConfig:
    bc = BenchmarkConfig.from_dict(config["benchmark"]["config"])
    if bc.splits[config["benchmark"]["split"]].kind != "development":
        raise ValueError("E008 reads development splits only")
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
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
