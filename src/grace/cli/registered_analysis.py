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

- `--longmemeval-sessions FILE`: a JSON object, history ID -> list of its session IDs, produced
  from the data after the tag by the manager of E019; for the H2c interval over clusters of
  histories that share a session.
- `--soundness-explanation FILE`: the written explanation of a soundness miss (not empty). A
  miss of a sound strategy in the gold or in the extracted run withholds every H2a and H2b
  number in registered scope; with the file they are released and labelled.

In a list file, empty lines and lines that start with `#` are ignored. Every input file is
recorded with its SHA-256.

An error in the inputs of one analysis (a record of the wrong shape, a population that is not
the registered one, a run that fails the verification) ends that analysis with the status
`error` and its message; the other analyses are still written, and the exit status is 1.

`--scope registered` checks every population by identity (the LoCoMo held-out conversations of
`configs/benchmarks/locomo.yaml`, the held-out scenario families and their composition by
revision density of `configs/changeseq/held-out.yaml`, the held-out histories of
`configs/benchmarks/longmemeval-s.yaml`), verifies every run and its whole upstream graph
against the frozen engine configs, `configs/views/staleness.yaml`, `configs/judges/blind.yaml`
and the data manifests the benchmark configs bind, accepts only runs on the split `held-out`
with clean code, and refuses to start unless the worktree is clean, the tag `preregistration`
is the registered commit and an ancestor of HEAD, and the registered check
`grace.cli.preregistration check` reports no problem (every frozen file has the SHA-256 of
`docs/research/preregistration/manifest.json` or, when it has an entry in
`docs/research/preregistration/deviations.yaml`, the SHA-256 of its last entry; manifest and
protocol are those of the tag; the planned binding of `configs/benchmarks/change-seq.yaml` is
such an entry). A file read under a deviation entry is listed in `result.json`
(`frozen_files`) and in `table.md` with the entry's date, reason and record.

Upstream requirements of registered scope (details and record shapes:
`grace.eval.analysis.registered.provenance`). Every run given and every run in its upstream
graph (score -> system or read -> ingest; judge) must be completed, of committed code, on the
split `held-out` and on the benchmark of the input; each `upstream` entry of a `run.json` must
name the run ID found at its path and the SHA-256 of that run's `run.json`. Every system or
read run must record the engine config of the input, a resolved engine block equal to the
frozen engine config, the memory budget 1,024 and the answering model of the model setting;
an engine with a writer records the writer model `configs/models/qwen3-32b.yaml`; a judge run
records the blind-judge config. `engine_settings` are recorded as not compared; `table.md`
says per analysis whether the two paired runs record the same ones (information only). All
runs of an analysis name one data manifest, the one the
benchmark config binds. Probe runs record the staleness arms config, the read schedule
`per_turn` (H2a, H2b) and the state speaker of the views; an extracted-graph or H2c probe run
names its ingest runs. A run without these records, or with any other value, is refused.

`--scope development` accepts only runs on development splits and applies no registered
population; what it cannot verify is listed per run; it reproduces the development table of
protocol section 7 and its result is labelled as development.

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

from grace.cli import preregistration
from grace.config.paths import REPO_ROOT
from grace.eval.analysis.registered import provenance, report
from grace.eval.runner.harness import rundir

TAG = "preregistration"
TAG_COMMIT = "075d8a10ade63e0b3e05ae9457ce5b60ab76f2ab"
MANIFEST = "docs/research/preregistration/manifest.json"
LOCOMO_CONFIG = "configs/benchmarks/locomo.yaml"
LONGMEMEVAL_CONFIG = "configs/benchmarks/longmemeval-s.yaml"
CHANGESEQ_CONFIG = "configs/changeseq/held-out.yaml"
CHANGESEQ_BINDING = "configs/benchmarks/change-seq.yaml"     # frozen unbound; bound later
DEVIATIONS = "docs/research/preregistration/deviations.yaml"
ENGINE_DIR = "configs/engines"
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


def _yaml(path: str) -> Any:
    return yaml.safe_load((REPO_ROOT / path).read_text(encoding="utf-8"))


def frozen_files() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """The registered populations and the frozen contents the analysis compares runs with, read
    from the frozen configs, and for every file read its SHA-256 and whether it is the one of
    the preregistration manifest.

    A file is as frozen when its SHA-256 is that of its last entry in `deviations.yaml` (read
    with `grace.cli.preregistration.load_deviations`) or, without an entry, that of the
    manifest.

    Populations: the LoCoMo held-out conversations; the held-out scenario families (the same in
    every cell of the generation config) and their composition, revision density -> sequences
    per family; the LongMemEval-S held-out histories. Frozen contents: every engine config of
    the manifest, the staleness arms, the blind-judge config, and the data manifest each
    benchmark config binds."""
    manifest = {f["path"]: f["sha256"]
                for f in json.loads((REPO_ROOT / MANIFEST).read_text("utf-8"))["files"]}
    deviations = preregistration.load_deviations(REPO_ROOT / DEVIATIONS)
    files: dict[str, Any] = {}

    def read(path: str) -> Any:
        """The rule of `grace.cli.preregistration check`: a frozen file with an entry in
        `deviations.yaml` must have the SHA-256 of its last entry (also when it is back at the
        manifest value); a file without an entry must have the SHA-256 of the manifest."""
        digest = _sha256(REPO_ROOT / path)
        entry = deviations.get(path)
        record = files[path] = {"sha256": digest, "manifest_sha256": manifest.get(path)}
        if entry is None:
            record.update(as_frozen=manifest.get(path) == digest, basis="manifest")
        else:
            record.update(as_frozen=entry["sha256"] == digest, basis="deviation", deviation={
                "sha256": entry["sha256"], "date": str(entry.get("date")),
                "reason": entry.get("reason"), "record": entry.get("record")})
        return _yaml(path)

    locomo, longmemeval, changeseq = read(LOCOMO_CONFIG), read(LONGMEMEVAL_CONFIG), read(
        CHANGESEQ_CONFIG)
    families = [list(cell["families"]) for cell in changeseq["cells"]]
    if any(f != families[0] for f in families):
        raise SystemExit(f"{CHANGESEQ_CONFIG}: the cells name different families")
    composition: dict[str, int] = {}
    for cell in changeseq["cells"]:
        for density in cell["density"]:
            if f"{density:g}" in composition:
                raise SystemExit(f"{CHANGESEQ_CONFIG}: density {density} in two cells")
            composition[f"{density:g}"] = int(cell["sequences_per_family"])
    registered = {"locomo_conversations": list(locomo["splits"]["held-out"]["histories"]),
                  "families": families[0], "composition": composition,
                  "longmemeval_held_out": list(longmemeval["splits"]["held-out"]["histories"])}
    engines = {path: read(path) for path in sorted(manifest)
               if path.startswith(f"{ENGINE_DIR}/") and (REPO_ROOT / path).is_file()}
    judge = read(provenance.JUDGE_CONFIG)
    binding = read(CHANGESEQ_BINDING)
    frozen = {"engines": engines, "staleness_arms": read(provenance.ARMS_CONFIG)["arms"],
              "judge": {"sha256": files[provenance.JUDGE_CONFIG]["sha256"], "content": judge},
              "manifests": {"locomo": locomo.get("manifest_sha256"),
                            "longmemeval-s": longmemeval.get("manifest_sha256"),
                            "change-seq": binding.get("manifest_sha256")}}
    return registered, frozen, files


def read_file(path: Path | None, files: dict[str, Any], name: str, kind: str = "list") -> Any:
    """An input file, recorded with its SHA-256: the entries of a list file (one per line), the
    object of a JSON file, or nothing but the record (`kind` "text")."""
    if path is None:
        return None
    path = Path(path).resolve()
    record = files[name] = {"path": path.as_posix(), "sha256": _sha256(path)}
    if kind == "text":
        if not path.read_text(encoding="utf-8").strip():
            raise SystemExit(f"{path}: the file is empty")
        return dict(record)
    if kind == "json":
        return json.loads(path.read_text(encoding="utf-8"))
    entries = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()
               if line.strip() and not line.lstrip().startswith("#")]
    record["entries"] = len(entries)
    return entries


def run(args: argparse.Namespace) -> dict[str, Any]:
    code = rundir.code_state()
    registered, frozen, frozen_record = frozen_files()
    if args.scope == "registered":
        if code.dirty:
            raise SystemExit("the worktree has uncommitted changes: commit before a registered "
                             "analysis")
        if tag_commit() != TAG_COMMIT or not tag_is_ancestor():
            raise SystemExit(f"the tag {TAG!r} is not the registered commit {TAG_COMMIT} or is "
                             "not an ancestor of HEAD")
        problems = [str(problem) for problem in preregistration.check_repo()]
        if problems:
            raise SystemExit("the preregistration check reports problems: "
                             + "; ".join(problems[:5]))
        changed = sorted(p for p, f in frozen_record.items() if not f["as_frozen"])
        if changed:
            raise SystemExit(f"frozen files that have neither the SHA-256 of {MANIFEST} nor "
                             f"that of their last entry in {DEVIATIONS}: {changed}")
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"{out} exists; results are never overwritten")
    files: dict[str, Any] = {}
    inputs = {
        "h2a_gold": args.h2a_gold, "h2_extracted": args.h2_extracted,
        "h2c_longmemeval": args.h2c_longmemeval, "h2c_locomo": args.h2c_locomo,
        "h1a": {s: getattr(args, f"h1a_{s}") for s in SETTINGS},
        "h1b": {s: getattr(args, f"h1b_{s}") for s in SETTINGS},
        "h1a_standalone": {s: getattr(args, f"h1a_{s}_standalone") for s in SETTINGS},
        "h1a_judge": {s: getattr(args, f"h1a_{s}_judge") for s in SETTINGS},
        "longmemeval_histories": read_file(args.longmemeval_histories, files,
                                           "longmemeval_histories"),
        "longmemeval_sessions": read_file(args.longmemeval_sessions, files,
                                          "longmemeval_sessions", "json"),
        "excluded_families": read_file(args.excluded_families, files, "excluded_families"),
        "locomo_audited": read_file(args.locomo_audited, files, "locomo_audited"),
        "soundness_explanation": read_file(args.soundness_explanation, files,
                                           "soundness_explanation", "text")}
    result = {**report.analyse(inputs, args.scope, registered, frozen),
              "registered_populations": registered if args.scope == "registered" else None,
              "frozen_files": frozen_record, "input_files": files,
              "code_sha": code.sha, "code_dirty": code.dirty, "tag": TAG,
              "tag_commit": tag_commit(), "registered_tag_commit": TAG_COMMIT,
              "command": shlex.join(sys.argv),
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
    for name in ("--longmemeval-histories", "--longmemeval-sessions", "--excluded-families",
                 "--locomo-audited", "--soundness-explanation"):
        parser.add_argument(name, type=Path, metavar="FILE")
    args = parser.parse_args(argv)
    result = run(args)
    sys.stdout.write(report.render_table(result))
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
