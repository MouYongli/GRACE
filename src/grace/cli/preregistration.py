"""Preregistration (task T033): the manifest of the files frozen by decision D012, and its check.

    uv run python -m grace.cli.preregistration manifest --rev <commit> --added-rev <commit>
    uv run python -m grace.cli.preregistration check                     # working tree
    uv run python -m grace.cli.preregistration check --rev <commit or tag>
    uv run python -m grace.cli.preregistration table                     # appendix of the protocol

`manifest` reads every file from the git object store at `--rev`, so the result does not depend on
the working tree; it records the full commit SHA, and for every frozen file its path relative to
the repository root, size and SHA-256. `FROZEN` below lists the frozen paths: the files named in
the Decision table of D012 (`docs/work/decisions/D012-configuration-lock.md`), the resources and
config variants those files pin, and the split files. `ADDED` lists the frozen files that
were committed after the lock and before the preregistration tag; they are read at `--added-rev`,
and each of their entries names that commit.

The research plan and the contracts document are not in the manifest (user decision of
2026-12-01): the protocol quotes the hypotheses and analysis rules it registers, and the two
documents may be edited later.

`check` fails (exit status 1) when a frozen file differs from the manifest, is missing, or when a
file that the manifest does not know appears under a frozen directory. Once the git tag
`preregistration` exists it also fails when the protocol or the manifest differs byte for byte
from the tagged version. A change after the lock is
a deviation (D012): it passes the check only when `deviations.yaml` records it with the new
SHA-256 (`null` for a removed file), a date and a reason. The manifest itself is never rewritten
after the preregistration tag.

`check --rev` reads the frozen files, and the protocol and manifest it compares with the tag, from
that commit; the manifest it checks against and `deviations.yaml` are always read from the working
tree.

No benchmark data is read. Paths in the manifest are relative; nothing absolute is written.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from grace.config.paths import REPO_ROOT

MANIFEST = Path("docs/research/preregistration/manifest.json")
DEVIATIONS = Path("docs/research/preregistration/deviations.yaml")
PROTOCOL = Path("docs/research/preregistration.md")
TAG = "preregistration"            # splits.PREREGISTRATION_TAG; the protocol names it
MANIFEST_VERSION = 1
SHA256 = re.compile(r"^[0-9a-f]{64}$")

# Groups: `d012` = named in the Decision table of D012 (a file, or a file of a named directory);
# `pinned` = pinned or referenced by a `d012` file; `split` = split and generator resources;
# `procedure` = development experiment configs whose procedure the protocol tells E016, E018 and
# E019 to repeat.
# (path, group, basis). A path ending in "/" is a directory, taken recursively. The first entry
# that covers a file decides its group and basis.
FROZEN: tuple[tuple[str, str, str], ...] = (
    ("configs/models/qwen3-32b.yaml", "d012", "Model settings"),
    ("configs/models/qwen3-8b.yaml", "d012", "Model settings"),
    ("configs/common/writer.yaml", "d012", "Writer"),
    ("configs/common/prompts.yaml", "d012", "Writer; prompt registry"),
    ("configs/common/planner.yaml", "d012", "Planner"),
    ("configs/retrieval/default.yaml", "d012", "Retrieval"),
    ("configs/assembly/default.yaml", "d012", "Assembly"),
    ("configs/views/default.yaml", "d012", "Views and staleness"),
    ("configs/engines/grace.yaml", "d012", "Views and staleness; main configuration"),
    ("src/grace/context/api.py", "d012", "Date rendering"),
    ("configs/engines/", "d012", "Baselines"),
    ("configs/common/budgets.yaml", "d012", "Budgets"),
    ("configs/benchmarks/", "d012", "Splits and exclusions"),
    ("configs/common/scorers.yaml", "d012", "Metrics and statistics"),
    ("configs/judges/blind.yaml", "d012", "Judge"),
    ("configs/judges/longmemeval-official.yaml", "d012", "Judge"),
    ("resources/prompts/", "pinned", "Prompts pinned in configs/common/prompts.yaml"),
    ("resources/schemas/llm/", "pinned", "Output schemas pinned in configs/common/prompts.yaml"),
    ("configs/models/deepseek-v4-flash-0731.yaml", "pinned",
     "Judge model pin (configs/judges/blind.yaml, model_config)"),
    ("configs/models/mistral-small-3.2-24b.yaml", "pinned",
     "Renderer of the controlled sequences (prompt render-changeseq)"),
    ("configs/models/qwen3.5-27b.yaml", "pinned",
     "Long-context answering model of the LongMemEval-S full-history baseline (D006)"),
    ("configs/models/gemma-4-31b-it.yaml", "pinned",
     "Long-context answering model of the LongMemEval-S full-history baseline (D006)"),
    ("configs/views/", "pinned", "Staleness arms compared in ablation A"),
    ("resources/views/", "pinned", "View templates named by configs/views/default.yaml"),
    ("resources/rdf/", "pinned", "Vocabulary and shapes of the claim graph"),
    ("configs/common/", "pinned", "Shared configs and writer variants named by engine configs"),
    ("configs/retrieval/", "pinned", "Retrieval variants named by engine configs"),
    ("configs/assembly/", "pinned", "Assembly variants named by engine configs"),
    ("resources/changeseq/", "split",
     "Scenario families, generator grammar and the development / held-out split"),
    ("configs/experiments/E003-ablation-a-gold.yaml", "procedure",
     "Development procedure of H2a (gold graphs) that E016 repeats"),
    ("configs/experiments/E008-ablation-a-extracted.yaml", "procedure",
     "Development procedure of H2a and H2b (extracted graphs) that E016 repeats"),
    ("configs/experiments/E009-natural-staleness-distribution.yaml", "procedure",
     "Development procedure of H2c (natural distribution of staleness)"),
    ("configs/experiments/E022-reader-scale.yaml", "procedure",
     "Development comparison behind H1b (systems, budget, comparison)"),
    ("configs/experiments/T037-date-rendering.yaml", "procedure",
     "Development comparison behind H1b after the shared date rendering (scored population)"),
)
# Frozen files committed after the configuration lock and before the tag (same fields).
ADDED: tuple[tuple[str, str, str], ...] = (
    ("configs/changeseq/held-out.yaml", "split",
     "Generation config and seed of the held-out controlled sequences"),
)
GROUPS = ("d012", "pinned", "split", "procedure")
IGNORED_PARTS = {"__pycache__", ".DS_Store"}


class ManifestError(Exception):
    """The manifest cannot be built or read."""


@dataclass(frozen=True)
class Problem:
    path: str
    kind: str          # changed | missing | unexpected | deviation | registered
    detail: str

    def __str__(self) -> str:
        return f"{self.kind}: {self.path}: {self.detail}"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def classify(path: str, frozen: Iterable[tuple[str, str, str]] = FROZEN) -> tuple[str, str] | None:
    """Group and basis of a frozen path, or None when no entry covers it."""
    for root, group, basis in frozen:
        if path == root or (root.endswith("/") and path.startswith(root)):
            return group, basis
    return None


def _git(repo: Path, *args: str) -> bytes:
    try:
        return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        stderr = getattr(exc, "stderr", b"") or b""
        raise ManifestError(f"git {' '.join(args)} failed: "
                            f"{stderr.decode('utf-8', 'replace').strip() or exc}") from exc


def resolve_rev(repo: Path, rev: str) -> str:
    return _git(repo, "rev-parse", "--verify", f"{rev}^{{commit}}").decode().strip()


def git_reader(repo: Path, rev: str) -> tuple[Callable[[str], list[str]], Callable[[str], bytes]]:
    """Listing and reading functions over the tree of one commit. A symbolic link is one entry
    whose content is the link target (the blob git stores), as in `tree_reader`."""
    def listing(root: str) -> list[str]:
        out = _git(repo, "ls-tree", "-r", "-z", "--name-only", rev, "--", root.rstrip("/"))
        return [name for name in out.decode("utf-8").split("\0") if name]

    def read(path: str) -> bytes:
        return _git(repo, "cat-file", "blob", f"{rev}:{path}")

    return listing, read


def tree_reader(repo: Path) -> tuple[Callable[[str], list[str]], Callable[[str], bytes]]:
    """Listing and reading functions over the working tree. A symbolic link is never followed:
    it is one entry whose content is the link target, which is what git stores for it, so a link
    cannot bring files from outside the frozen paths into the check or hide a changed target."""
    def listing(root: str) -> list[str]:
        target = repo / root.rstrip("/")
        if target.is_symlink() or target.is_file():
            return [root.rstrip("/")]
        if not target.is_dir():
            return []
        found = []
        for directory, names, files in os.walk(target, followlinks=False):
            links = [n for n in names if (Path(directory) / n).is_symlink()]
            names[:] = [n for n in names if n not in links and n not in IGNORED_PARTS]
            found += [(Path(directory) / n).relative_to(repo).as_posix()
                      for n in (*files, *links) if n not in IGNORED_PARTS]
        return sorted(found)

    def read(path: str) -> bytes:
        target = repo / path
        if target.is_symlink():
            return os.fsencode(os.readlink(target))
        return target.read_bytes()

    return listing, read


def frozen_paths(listing: Callable[[str], list[str]],
                 frozen: Iterable[tuple[str, str, str]] = FROZEN) -> list[str]:
    """Every file covered by the frozen entries, sorted, each once."""
    found: set[str] = set()
    for root, _, _ in frozen:
        files = listing(root)
        if not root.endswith("/") and files != [root]:
            files = []
        found.update(files)
    return sorted(found)


def build_manifest(repo: Path, rev: str,
                   frozen: Iterable[tuple[str, str, str]] | None = None,
                   added: Iterable[tuple[str, str, str]] | None = None,
                   added_rev: str | None = None) -> dict[str, Any]:
    """The manifest of the frozen files at commit `rev` of `repo` (default entries: `FROZEN`),
    plus the single files of `added` (default: `ADDED`) as they are at commit `added_rev`."""
    frozen = tuple(FROZEN if frozen is None else frozen)
    added = tuple(ADDED if added is None else added)
    if added and added_rev is None:
        raise ManifestError(f"--added-rev is required for {[path for path, _, _ in added]}")
    commit = resolve_rev(repo, rev)
    listing, read = git_reader(repo, commit)
    paths = frozen_paths(listing, frozen)
    missing = [root for root, _, _ in frozen if not listing(root)]
    if missing:
        raise ManifestError(f"frozen paths missing at {commit}: {missing}")
    files = []
    for path in paths:
        data = read(path)
        group, basis = classify(path, frozen)
        files.append({"path": path, "sha256": sha256(data), "bytes": len(data),
                      "group": group, "basis": basis})
    added_commit = resolve_rev(repo, added_rev) if added else None
    for path, group, basis in added:
        if classify(path, frozen) is not None or listing(path):
            raise ManifestError(f"{path} is already frozen at {commit}; it is not an addition")
        data = git_reader(repo, added_commit)[1](path)
        files.append({"path": path, "sha256": sha256(data), "bytes": len(data),
                      "group": group, "basis": basis, "rev": added_commit})
    files.sort(key=lambda entry: entry["path"])
    return {
        "version": MANIFEST_VERSION,
        "description": "Files frozen by decision D012 (configuration lock), with their SHA-256 "
                       "at base_sha; an entry with `rev` was committed after the lock and is "
                       "hashed at that commit. Generated by grace.cli.preregistration; do not "
                       "edit.",
        "base_sha": commit,
        "added_rev": added_commit,
        "algorithm": "sha256",
        "roots": [root for root, _, _ in (*frozen, *added)],
        "files": files,
    }


def dump_manifest(manifest: Mapping[str, Any]) -> str:
    return json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"


def load_manifest(path: Path) -> dict[str, Any]:
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ManifestError(f"cannot read the manifest {path}: {exc}") from exc
    if manifest.get("version") != MANIFEST_VERSION or manifest.get("algorithm") != "sha256":
        raise ManifestError(f"{path}: unsupported manifest version or algorithm")
    paths = [entry["path"] for entry in manifest["files"]]
    if paths != sorted(set(paths)):
        raise ManifestError(f"{path}: file entries must be sorted and unique")
    for entry in manifest["files"]:
        if Path(entry["path"]).is_absolute() or ".." in Path(entry["path"]).parts:
            raise ManifestError(f"{path}: {entry['path']!r} is not a relative repository path")
    return manifest


def load_deviations(path: Path) -> dict[str, dict[str, Any]]:
    """The last recorded deviation per path. A missing file means no deviation."""
    if not path.is_file():
        return {}
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    latest: dict[str, dict[str, Any]] = {}
    for number, entry in enumerate(raw.get("deviations") or [], start=1):
        if not isinstance(entry, Mapping):
            raise ManifestError(f"{path}: deviation {number} is not a mapping")
        absent = [key for key in ("path", "sha256", "date", "reason") if key not in entry]
        if absent or not str(entry.get("reason") or "").strip():
            raise ManifestError(f"{path}: deviation {number} lacks {absent or ['reason']}")
        target, digest, date = entry["path"], entry["sha256"], entry["date"]
        if (not isinstance(target, str) or Path(target).is_absolute()
                or ".." in Path(target).parts):
            raise ManifestError(f"{path}: deviation {number}: {target!r} is not a relative "
                                f"repository path")
        if digest is not None and not (isinstance(digest, str) and SHA256.match(digest)):
            raise ManifestError(f"{path}: deviation {number}: sha256 must be 64 lowercase hex "
                                f"digits or null, not {digest!r}")
        if isinstance(date, dt.datetime) or not isinstance(date, dt.date):
            try:
                if not (isinstance(date, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", date)):
                    raise ValueError
                dt.date.fromisoformat(date)
            except ValueError:
                raise ManifestError(f"{path}: deviation {number}: date must be YYYY-MM-DD, not "
                                    f"{date!r}") from None
        latest[entry["path"]] = entry
    return latest


def check(manifest: Mapping[str, Any], listing: Callable[[str], list[str]],
          read: Callable[[str], bytes],
          deviations: Mapping[str, Mapping[str, Any]] | None = None) -> list[Problem]:
    """Compare a tree with the manifest. An empty list means that nothing frozen has changed."""
    deviations = deviations or {}
    expected = {entry["path"]: entry["sha256"] for entry in manifest["files"]}
    present = set(frozen_paths(listing, [(root, "", "") for root in manifest["roots"]]))
    problems = []
    for path in sorted(set(expected) | present | set(deviations)):
        actual = sha256(read(path)) if path in present else None
        if path in deviations:
            recorded = deviations[path]["sha256"]
            if actual != recorded:
                problems.append(Problem(path, "deviation",
                                        f"recorded deviation says {recorded}, found {actual}"))
        elif path not in expected:
            problems.append(Problem(path, "unexpected",
                                    "not in the manifest and not recorded as a deviation"))
        elif actual is None:
            problems.append(Problem(path, "missing", f"expected {expected[path]}"))
        elif actual != expected[path]:
            problems.append(Problem(path, "changed", f"expected {expected[path]}, found {actual}"))
    return problems


def registered_problems(repo: Path, read: Callable[[str], bytes], tag: str = TAG
                        ) -> list[Problem]:
    """Once the preregistration tag exists, the protocol and the manifest are registered: both
    must equal the tagged versions byte for byte. No tag, no problem (and nothing to compare)."""
    try:
        tagged = resolve_rev(repo, f"refs/tags/{tag}")
    except ManifestError:
        return []
    _, read_tagged = git_reader(repo, tagged)
    problems = []
    for path in (PROTOCOL.as_posix(), MANIFEST.as_posix()):
        try:
            expected = read_tagged(path)
        except ManifestError:
            problems.append(Problem(path, "registered", f"not in the tagged commit {tagged}"))
            continue
        try:
            actual = read(path)
        except (OSError, ManifestError):
            actual = None
        if actual != expected:
            problems.append(Problem(
                path, "registered",
                f"differs from the version registered by tag {tag!r} ({tagged}): expected "
                f"{sha256(expected)}, found {sha256(actual) if actual is not None else None}"))
    return problems


def check_repo(repo: Path = REPO_ROOT, rev: str | None = None) -> list[Problem]:
    """Check the working tree of `repo`, or its commit `rev`, against the committed manifest,
    and against the tagged protocol and manifest once the preregistration tag exists."""
    manifest = load_manifest(repo / MANIFEST)
    listing, read = tree_reader(repo) if rev is None else git_reader(repo, resolve_rev(repo, rev))
    return (check(manifest, listing, read, load_deviations(repo / DEVIATIONS))
            + registered_problems(repo, read))


def table(manifest: Mapping[str, Any]) -> str:
    """The frozen files as the Markdown table of the protocol's appendix."""
    lines = ["| File | Group | SHA-256 |", "| --- | --- | --- |"]
    lines += [f"| `{e['path']}` | {e['group']} | `{e['sha256']}` |" for e in manifest["files"]]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    make = sub.add_parser("manifest", help="write the manifest of the frozen files at a commit")
    make.add_argument("--rev", required=True, help="commit whose files are hashed")
    make.add_argument("--added-rev", default=None,
                      help="commit at which the files of ADDED are hashed")
    make.add_argument("--out", type=Path, default=REPO_ROOT / MANIFEST)
    verify = sub.add_parser("check", help="fail when a frozen file differs from the manifest")
    verify.add_argument("--rev", default=None, help="commit or tag (default: the working tree)")
    sub.add_parser("table", help="print the frozen files as a Markdown table")
    args = parser.parse_args(argv)
    try:
        if args.command == "manifest":
            manifest = build_manifest(REPO_ROOT, args.rev, added_rev=args.added_rev)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(dump_manifest(manifest), encoding="utf-8")
            print(f"{len(manifest['files'])} frozen files at {manifest['base_sha']}")
            return 0
        if args.command == "table":
            sys.stdout.write(table(load_manifest(REPO_ROOT / MANIFEST)))
            return 0
        problems = check_repo(REPO_ROOT, args.rev)
    except ManifestError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for problem in problems:
        print(problem, file=sys.stderr)
    where = args.rev or "working tree"
    count = len(load_manifest(REPO_ROOT / MANIFEST)["files"])
    print(f"{where}: {len(problems)} problem(s) in {count} frozen files")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
