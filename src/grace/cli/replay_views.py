"""Re-derive the resident views of a completed GRACE ingest run after a view-code change (stage
`ingest`, CPU only, no model call; `grace.eval.runner.harness.stages.run_view_replay`).

    uv run python -m grace.cli.replay_views --upstream <ingest run dir> --experiment E009 \\
        --run-worker <session> [--workers N]

The new run's snapshot equals the source's except `views/`, which `GraceEngine.replay_views`
rebuilds from the committed change sets; read runs can name it as their upstream ingest.
Run directory: `runs/<experiment>/artifacts/<run-worker>/<experiment>/<run-id>`.
"""

from __future__ import annotations

import argparse
import shlex
import sys
from collections.abc import Sequence
from pathlib import Path

from grace.config.paths import shared_dir
from grace.eval.runner.harness import stages


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grace.cli.replay_views",
                                     description=__doc__.split("\n\n")[0])
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--experiment", required=True)
    parser.add_argument("--run-worker", required=True)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--history", action="append", help="subset of histories")
    args = parser.parse_args(argv)
    command = " ".join(shlex.quote(a) for a in ["python", "-m", "grace.cli.replay_views",
                                                *(argv if argv is not None else sys.argv[1:])])
    root = shared_dir("runs_root") / args.experiment / "artifacts" / args.run_worker
    run = stages.run_view_replay(upstream=args.upstream, experiment=args.experiment,
                                 run_root=root, workers=args.workers,
                                 history_ids=args.history, command=command)
    print(f"{run.run_dir}: {run.status}" + (f" ({run.failure})" if run.failure else ""))
    return 0 if run.status == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
