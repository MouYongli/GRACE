"""The registered hypothesis analysis (preregistration protocol, sections 2 and 7).

    uv run python -m grace.cli.registered_analysis --scope registered --out <new directory> \\
        --h2a-gold <probe run, gold graphs> --h2-extracted <probe run, extracted graphs> \\
        --h2c-longmemeval <staleness probe run> --h2c-locomo <staleness probe run> \\
        --h1a-a <score run of GRACE> <score run of the slot table inside the assembly> \\
        --h1a-b <score run of GRACE> <score run of the slot table inside the assembly> \\
        --h1b-a <score run of GRACE> <score run of hybrid retrieval> \\
        --h1b-b <score run of GRACE> <score run of hybrid retrieval>

Not a run: it reads completed run directories and nothing else as data, calls no model, and
writes two files into `--out`, which must not exist:

- `result.json`: per hypothesis the registered interval, the mixed-model test, the verdict of
  the interval rule and the statement of agreement; the run directories read (run ID, code SHA,
  checksums of `run.json` and of every record file read); the registered constants; the numpy
  and scipy versions; the commit of this code, whether the worktree was dirty, and the commit of
  the tag `preregistration`;
- `table.md`: the table of the analyses.

Every input is optional; a hypothesis with a missing input is reported as not evaluated.
`--h2-extracted` serves H2a on extracted graphs and H2b. `-a` and `-b` are the model settings
of protocol section 3.

`--scope registered` applies the registered sizes (a run that covers fewer clusters is "not
tested") and refuses development runs and uncommitted code. `--scope development` accepts only
runs on development splits and applies no registered size; it reproduces the development table
of protocol section 7 and its result is labelled as development.

The analysis is `grace.eval.analysis.registered`; the bootstrap is the registered routine
`ratio_bootstrap` of `grace.eval.analysis.metrics.ablation_a`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

from grace.config.paths import REPO_ROOT
from grace.eval.analysis.registered import report
from grace.eval.runner.harness import rundir

TAG = "preregistration"


def tag_commit() -> str | None:
    """The commit of the preregistration tag, or None when the tag is not in this clone."""
    done = subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{TAG}^{{commit}}"],
                          cwd=REPO_ROOT, capture_output=True, text=True, check=False)
    return done.stdout.strip() or None


def run(args: argparse.Namespace) -> dict[str, Any]:
    code = rundir.code_state()
    if args.scope == "registered" and code.dirty:
        raise SystemExit("the worktree has uncommitted changes: commit before a registered "
                         "analysis")
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"{out} exists; results are never overwritten")
    inputs = {"h2a_gold": args.h2a_gold, "h2_extracted": args.h2_extracted,
              "h2c_longmemeval": args.h2c_longmemeval, "h2c_locomo": args.h2c_locomo,
              "h1a": {"a": args.h1a_a, "b": args.h1a_b},
              "h1b": {"a": args.h1b_a, "b": args.h1b_b}}
    result = {**report.analyse(inputs, args.scope),
              "code_sha": code.sha, "code_dirty": code.dirty, "tag": TAG,
              "tag_commit": tag_commit(), "command": shlex.join(sys.argv),
              "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}
    out.mkdir(parents=True)
    (out / "result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                                     encoding="utf-8")
    (out / "table.md").write_text(report.render_table(result), encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--scope", required=True, choices=report.SCOPES)
    parser.add_argument("--out", required=True, type=Path)
    for name in ("--h2a-gold", "--h2-extracted", "--h2c-longmemeval", "--h2c-locomo"):
        parser.add_argument(name, type=Path, metavar="RUN_DIR")
    for name in ("--h1a-a", "--h1a-b", "--h1b-a", "--h1b-b"):
        parser.add_argument(name, type=Path, nargs=2, metavar=("GRACE_RUN", "COMPARATOR_RUN"))
    args = parser.parse_args(argv)
    result = run(args)
    sys.stdout.write(report.render_table(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
