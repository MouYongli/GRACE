"""The registered hypothesis analysis (preregistration protocol, sections 2, 6, 7 and 10).

    uv run python -m grace.cli.registered_analysis --scope registered --out <new directory> \\
        --h2a-gold <probe run, gold graphs> --h2-extracted <probe run, extracted graphs> \\
        --h2c-longmemeval <staleness probe run> --longmemeval-histories <list of the 277 IDs> \\
        --h2c-locomo <staleness probe run> \\
        --h1a-a <score run of GRACE> <score run of the slot table inside the assembly> \\
        --h1a-b <score run of GRACE> <score run of the slot table inside the assembly> \\
        --h1b-a <score run of GRACE> <score run of hybrid retrieval> \\
        --h1b-b <score run of GRACE> <score run of hybrid retrieval>

Not a run: it reads completed run directories, the list files named below and, in registered
scope, two frozen configs for the registered populations; it calls no model. It writes two
files into `--out`, which must not exist:

- `result.json`: per hypothesis the registered interval, the mixed-model test, the verdict of
  the interval rule, the statement of agreement, the sensitivity analyses, strata and what is
  reported alongside; the run directories read (run ID, code SHA, checksums of `run.json` and
  of every record file read); every list file with its SHA-256; the registered constants and
  populations; the numpy and scipy versions; the commit of this code, whether the worktree was
  dirty, and the commit of the tag `preregistration`;
- `table.md`: the table of the analyses.

Every run input is optional; a hypothesis with a missing input is reported as not evaluated.
`--h2-extracted` serves H2a on extracted graphs and H2b. `-a` and `-b` are the model settings
of protocol section 3.

Further inputs:

- `--longmemeval-histories FILE`: the history IDs of the tested LongMemEval-S share, one per
  line (the 277 held-out histories of the three main-text strata; the list is fixed by the
  manager of E019 before E019 runs). Required with `--h2c-longmemeval` in registered scope.
  Other histories of the run are reported separately.
- `--excluded-families FILE`: the scenario families flagged by the audit of the controlled
  sequences, one per line; H2a, H2b and H1b are repeated without them (protocol section 6).
- `--locomo-audited FILE`: the IDs of the audited LoCoMo questions, one per line, in the form
  of a read ID without its read point (`conv-30:q12` for the read `conv-30:q12@<version>`);
  H1a is repeated without them (protocol section 6).
- `--h1a-a-standalone RUN`, `--h1a-b-standalone RUN`: score run of the standalone slot table
  (`configs/engines/slot-table.yaml`), reported alongside H1a.
- `--h1a-a-judge GRACE_RUN COMPARATOR_RUN` (and `-b-`): judge score runs
  (`grace.cli.judge_score`) of the two systems of H1a; blind-judge accuracy alongside.

In a list file, empty lines and lines that start with `#` are ignored.

`--scope registered` checks every population by identity (the LoCoMo held-out conversations of
`configs/benchmarks/locomo.yaml`, the held-out scenario families of
`configs/changeseq/held-out.yaml`, the list of LongMemEval-S histories), accepts only runs on
the split `held-out` with clean code, and refuses to start unless the worktree is clean and the
tag `preregistration` exists and is an ancestor of HEAD. `--scope development` accepts only
runs on development splits and applies no registered population; it reproduces the development
table of protocol section 7 and its result is labelled as development.

The analysis is `grace.eval.analysis.registered`; the bootstrap is the registered routine
`ratio_bootstrap` of `grace.eval.analysis.metrics.ablation_a`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

from grace.config.paths import REPO_ROOT
from grace.eval.analysis.registered import report
from grace.eval.runner.harness import rundir

TAG = "preregistration"
LOCOMO_CONFIG = "configs/benchmarks/locomo.yaml"
CHANGESEQ_CONFIG = "configs/changeseq/held-out.yaml"
SETTINGS = ("a", "b")


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True,
                          check=False)


def tag_commit() -> str | None:
    """The commit of the preregistration tag, or None when the tag is not in this clone."""
    return _git("rev-parse", "--verify", "--quiet", f"{TAG}^{{commit}}").stdout.strip() or None


def tag_is_ancestor() -> bool:
    return _git("merge-base", "--is-ancestor", TAG, "HEAD").returncode == 0


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def registered_populations() -> dict[str, Any]:
    """The populations the protocol registers by name, from the frozen configs: the LoCoMo
    held-out conversations and the held-out scenario families (the same in every cell)."""
    locomo = yaml.safe_load((REPO_ROOT / LOCOMO_CONFIG).read_text(encoding="utf-8"))
    changeseq = yaml.safe_load((REPO_ROOT / CHANGESEQ_CONFIG).read_text(encoding="utf-8"))
    families = [list(cell["families"]) for cell in changeseq["cells"]]
    if any(f != families[0] for f in families):
        raise SystemExit(f"{CHANGESEQ_CONFIG}: the cells name different families")
    return {"locomo_conversations": list(locomo["splits"]["held-out"]["histories"]),
            "families": families[0],
            "sources": {path: _sha256(REPO_ROOT / path)
                        for path in (LOCOMO_CONFIG, CHANGESEQ_CONFIG)}}


def read_list(path: Path | None, lists: dict[str, Any], name: str) -> list[str] | None:
    """The entries of a list file (one per line); the file is recorded with its SHA-256."""
    if path is None:
        return None
    path = Path(path).resolve()
    entries = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()
               if line.strip() and not line.lstrip().startswith("#")]
    lists[name] = {"path": path.as_posix(), "sha256": _sha256(path), "entries": len(entries)}
    return entries


def run(args: argparse.Namespace) -> dict[str, Any]:
    code = rundir.code_state()
    registered = None
    if args.scope == "registered":
        if code.dirty:
            raise SystemExit("the worktree has uncommitted changes: commit before a registered "
                             "analysis")
        if tag_commit() is None or not tag_is_ancestor():
            raise SystemExit(f"the tag {TAG!r} does not exist or is not an ancestor of HEAD")
        registered = registered_populations()
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"{out} exists; results are never overwritten")
    lists: dict[str, Any] = {}
    inputs = {
        "h2a_gold": args.h2a_gold, "h2_extracted": args.h2_extracted,
        "h2c_longmemeval": args.h2c_longmemeval, "h2c_locomo": args.h2c_locomo,
        "h1a": {s: getattr(args, f"h1a_{s}") for s in SETTINGS},
        "h1b": {s: getattr(args, f"h1b_{s}") for s in SETTINGS},
        "h1a_standalone": {s: getattr(args, f"h1a_{s}_standalone") for s in SETTINGS},
        "h1a_judge": {s: getattr(args, f"h1a_{s}_judge") for s in SETTINGS},
        "longmemeval_histories": read_list(args.longmemeval_histories, lists,
                                           "longmemeval_histories"),
        "excluded_families": read_list(args.excluded_families, lists, "excluded_families"),
        "locomo_audited": read_list(args.locomo_audited, lists, "locomo_audited")}
    result = {**report.analyse(inputs, args.scope, registered),
              "registered_populations": registered, "lists": lists,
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
    for name in ("--h2a-gold", "--h2-extracted", "--h2c-longmemeval", "--h2c-locomo",
                 "--h1a-a-standalone", "--h1a-b-standalone"):
        parser.add_argument(name, type=Path, metavar="RUN_DIR")
    for name in ("--h1a-a", "--h1a-b", "--h1b-a", "--h1b-b", "--h1a-a-judge", "--h1a-b-judge"):
        parser.add_argument(name, type=Path, nargs=2, metavar=("GRACE_RUN", "COMPARATOR_RUN"))
    for name in ("--longmemeval-histories", "--excluded-families", "--locomo-audited"):
        parser.add_argument(name, type=Path, metavar="FILE")
    args = parser.parse_args(argv)
    result = run(args)
    sys.stdout.write(report.render_table(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
