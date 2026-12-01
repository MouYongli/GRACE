"""T033: the manifest of frozen files and its check, on a synthetic repository."""

import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from grace.cli import preregistration as pre

FROZEN = (
    ("configs/a.yaml", "d012", "Writer"),
    ("configs/engines/", "d012", "Baselines"),
    ("resources/prompts/", "pinned", "Prompts"),
    ("configs/", "pinned", "Variants"),
)
FILES = {
    "configs/a.yaml": "a: 1\n",
    "configs/b.yaml": "b: 2\n",
    "configs/engines/x.yaml": "engine: x\n",
    "resources/prompts/p/system.txt": "Answer.\n",
    "other/free.txt": "not frozen\n",
}


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org",
                           "-c", "commit.gpgsign=false", *args], cwd=repo, check=True,
                          capture_output=True, text=True).stdout.strip()


class PreregistrationManifest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        git(self.repo, "init", "-q")
        self.write(FILES)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "lock")
        self.base = git(self.repo, "rev-parse", "HEAD")
        self.manifest = pre.build_manifest(self.repo, "HEAD", FROZEN, ())

    def write(self, files):
        for name, text in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def problems(self, deviations=None, rev=None):
        reader = pre.tree_reader(self.repo) if rev is None else pre.git_reader(self.repo, rev)
        return [(p.kind, p.path) for p in pre.check(self.manifest, *reader, deviations)]

    def test_manifest_lists_every_frozen_file_once_with_its_hash(self):
        entries = {e["path"]: e for e in self.manifest["files"]}
        self.assertEqual(sorted(entries), ["configs/a.yaml", "configs/b.yaml",
                                           "configs/engines/x.yaml",
                                           "resources/prompts/p/system.txt"])
        self.assertEqual(self.manifest["base_sha"], self.base)
        self.assertEqual(entries["configs/a.yaml"]["sha256"], pre.sha256(b"a: 1\n"))
        self.assertEqual(entries["configs/a.yaml"]["bytes"], 5)
        # the first entry that covers a file decides its group
        self.assertEqual([entries[p]["group"] for p in sorted(entries)],
                         ["d012", "pinned", "d012", "pinned"])
        self.assertEqual(entries["configs/engines/x.yaml"]["basis"], "Baselines")

    def test_manifest_is_read_from_the_commit_not_the_working_tree(self):
        self.write({"configs/a.yaml": "a: 99\n", "configs/new.yaml": "n: 1\n"})
        again = pre.build_manifest(self.repo, self.base, FROZEN, ())
        self.assertEqual(pre.dump_manifest(again), pre.dump_manifest(self.manifest))

    def test_manifest_has_no_absolute_path_and_round_trips(self):
        text = pre.dump_manifest(self.manifest)
        self.assertNotIn(str(self.repo), text)
        path = self.repo / "manifest.json"
        path.write_text(text, encoding="utf-8")
        self.assertEqual(pre.load_manifest(path), self.manifest)
        broken = json.loads(text)
        broken["files"][0]["path"] = "/etc/passwd"
        path.write_text(json.dumps(broken), encoding="utf-8")
        with self.assertRaises(pre.ManifestError):
            pre.load_manifest(path)

    def test_missing_frozen_path_or_unknown_commit_is_an_error(self):
        with self.assertRaises(pre.ManifestError):
            pre.build_manifest(self.repo, "HEAD", (*FROZEN, ("configs/absent.yaml", "d012", "x")),
                               ())
        with self.assertRaises(pre.ManifestError):
            pre.build_manifest(self.repo, "0" * 40, FROZEN, ())

    def test_file_added_after_the_lock_is_hashed_at_its_own_commit(self):
        added = (("splits/held-out.yaml", "split", "Generation config"),)
        with self.assertRaises(pre.ManifestError):      # not in the lock commit, no commit named
            pre.build_manifest(self.repo, self.base, FROZEN, added)
        self.write({"splits/held-out.yaml": "seed: 1\n", "configs/a.yaml": "a: 7\n"})
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "held-out config")
        head = git(self.repo, "rev-parse", "HEAD")
        manifest = pre.build_manifest(self.repo, self.base, FROZEN, added, "HEAD")
        entries = {e["path"]: e for e in manifest["files"]}
        self.assertEqual(manifest["added_rev"], head)
        self.assertEqual(entries["splits/held-out.yaml"]["rev"], head)
        self.assertEqual(entries["splits/held-out.yaml"]["sha256"], pre.sha256(b"seed: 1\n"))
        self.assertNotIn("rev", entries["configs/a.yaml"])               # still the lock commit
        self.assertEqual(entries["configs/a.yaml"]["sha256"], pre.sha256(b"a: 1\n"))
        self.assertEqual([e["path"] for e in manifest["files"]], sorted(entries))
        problems = [(p.kind, p.path) for p in pre.check(manifest, *pre.tree_reader(self.repo))]
        self.assertEqual(problems, [("changed", "configs/a.yaml")])
        self.write({"splits/held-out.yaml": "seed: 2\n"})
        problems = [(p.kind, p.path) for p in pre.check(manifest, *pre.tree_reader(self.repo))]
        self.assertEqual(problems, [("changed", "configs/a.yaml"),
                                    ("changed", "splits/held-out.yaml")])
        with self.assertRaises(pre.ManifestError):      # a file of the lock is not an addition
            pre.build_manifest(self.repo, self.base, FROZEN,
                               (("configs/b.yaml", "split", "x"),), "HEAD")

    def test_unchanged_tree_passes(self):
        self.assertEqual(self.problems(), [])
        self.assertEqual(self.problems(rev=self.base), [])
        self.write({"other/free.txt": "edited\n"})   # not frozen
        self.assertEqual(self.problems(), [])

    def test_changed_missing_and_unexpected_files_fail(self):
        self.write({"configs/a.yaml": "a: 2\n",                       # one byte differs
                    "configs/engines/y.yaml": "engine: y\n",          # added under a frozen dir
                    "resources/prompts/p/user.txt": "{question}\n"})
        (self.repo / "configs/b.yaml").unlink()
        self.assertEqual(self.problems(), [("changed", "configs/a.yaml"),
                                           ("missing", "configs/b.yaml"),
                                           ("unexpected", "configs/engines/y.yaml"),
                                           ("unexpected", "resources/prompts/p/user.txt")])

    def test_check_of_a_commit_sees_committed_changes_only(self):
        self.write({"configs/a.yaml": "a: 2\n"})
        self.assertEqual(self.problems(rev=self.base), [])
        git(self.repo, "commit", "-q", "-am", "tune")
        self.assertEqual(self.problems(rev="HEAD"), [("changed", "configs/a.yaml")])

    def test_recorded_deviation_passes_only_with_its_hash(self):
        self.write({"configs/a.yaml": "a: 2\n", "configs/engines/y.yaml": "engine: y\n"})
        (self.repo / "configs/b.yaml").unlink()
        path = self.repo / "deviations.yaml"
        entry = "  - {{path: {}, sha256: {}, date: 2026-12-02, reason: {}}}\n"
        path.write_text("version: 1\ndeviations:\n"
                        + entry.format("configs/a.yaml", "f" * 64, "superseded entry")
                        + entry.format("configs/a.yaml", pre.sha256(b"a: 2\n"), "fix")
                        + entry.format("configs/b.yaml", "null", "removed")
                        + entry.format("configs/engines/y.yaml", pre.sha256(b"engine: y\n"),
                                       "added arm"), encoding="utf-8")
        deviations = pre.load_deviations(path)
        self.assertEqual(self.problems(deviations), [])
        self.write({"configs/a.yaml": "a: 3\n"})                      # changed again, unrecorded
        self.assertEqual(self.problems(deviations), [("deviation", "configs/a.yaml")])

    def test_deviation_needs_a_reason(self):
        path = self.repo / "deviations.yaml"
        path.write_text("deviations:\n  - {path: configs/a.yaml, sha256: null, date: 2026-12-02,"
                        " reason: ''}\n", encoding="utf-8")
        with self.assertRaises(pre.ManifestError):
            pre.load_deviations(path)
        self.assertEqual(pre.load_deviations(self.repo / "absent.yaml"), {})

    def test_deviation_hash_date_and_path_are_validated(self):
        path = self.repo / "deviations.yaml"
        good = {"path": "configs/a.yaml", "sha256": "a" * 64, "date": "2026-12-02",
                "reason": "fix"}
        bad = [{"sha256": "abc"}, {"sha256": "A" * 64}, {"sha256": 12}, {"date": "2 Dec 2026"},
               {"date": "2026-13-40"}, {"date": 20261202}, {"path": "/etc/passwd"},
               {"path": "../x.yaml"}]
        for change in bad:
            with self.subTest(change=change):
                path.write_text(pre.yaml.safe_dump({"deviations": [{**good, **change}]}),
                                encoding="utf-8")
                with self.assertRaises(pre.ManifestError):
                    pre.load_deviations(path)
        for change in ({}, {"sha256": None}):
            path.write_text(pre.yaml.safe_dump({"deviations": [{**good, **change}]}),
                            encoding="utf-8")
            self.assertEqual(list(pre.load_deviations(path)), ["configs/a.yaml"])
        path.write_text("deviations:\n  - {path: configs/a.yaml, sha256: null, date: 2026-12-02,"
                        " reason: unquoted date}\n", encoding="utf-8")
        self.assertEqual(list(pre.load_deviations(path)), ["configs/a.yaml"])

    def test_symbolic_links_are_hashed_as_links_in_both_readers(self):
        (self.repo / "outside").mkdir()
        (self.repo / "outside" / "big.yaml").write_text("x: 1\n", encoding="utf-8")
        (self.repo / "configs" / "engines" / "link.yaml").symlink_to("x.yaml")
        (self.repo / "configs" / "engines" / "dir").symlink_to("../../outside")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "links")
        manifest = pre.build_manifest(self.repo, "HEAD", FROZEN, ())
        entries = {e["path"]: e for e in manifest["files"]}
        self.assertEqual(entries["configs/engines/link.yaml"]["sha256"], pre.sha256(b"x.yaml"))
        self.assertEqual(entries["configs/engines/dir"]["sha256"],
                         pre.sha256(b"../../outside"))
        self.assertNotIn("configs/engines/dir/big.yaml", entries)
        problems = [(p.kind, p.path) for p in pre.check(manifest, *pre.tree_reader(self.repo))]
        self.assertEqual(problems, [])                    # same view of the links in both readers
        self.write({"configs/engines/x.yaml": "engine: z\n"})   # the target changes: one problem
        problems = [(p.kind, p.path) for p in pre.check(manifest, *pre.tree_reader(self.repo))]
        self.assertEqual(problems, [("changed", "configs/engines/x.yaml")])
        (self.repo / "configs" / "engines" / "link.yaml").unlink()
        (self.repo / "configs" / "engines" / "link.yaml").symlink_to("../b.yaml")
        problems = [(p.kind, p.path) for p in pre.check(manifest, *pre.tree_reader(self.repo))]
        self.assertIn(("changed", "configs/engines/link.yaml"), problems)

    def test_after_the_tag_protocol_and_manifest_must_equal_the_tagged_versions(self):
        self.write({pre.PROTOCOL.as_posix(): "# Protocol\n",
                    pre.MANIFEST.as_posix(): pre.dump_manifest(self.manifest)})
        with mock.patch.object(pre, "FROZEN", FROZEN), mock.patch.object(pre, "ADDED", ()):
            self.assertEqual(pre.check_repo(self.repo), [])          # no tag: nothing to compare
            git(self.repo, "add", "-A")
            git(self.repo, "commit", "-q", "-m", "protocol")
            git(self.repo, "tag", "-a", pre.TAG, "-m", "preregistration")
            self.assertEqual(pre.check_repo(self.repo), [])
            self.assertEqual(pre.check_repo(self.repo, pre.TAG), [])
            self.write({pre.PROTOCOL.as_posix(): "# Protocol, edited\n"})
            problems = pre.check_repo(self.repo)
            self.assertEqual([(p.kind, p.path) for p in problems],
                             [("registered", pre.PROTOCOL.as_posix())])
            self.assertIn("differs from the version registered", str(problems[0]))
            git(self.repo, "commit", "-q", "-am", "edit after the tag")
            self.assertEqual([p.kind for p in pre.check_repo(self.repo, "HEAD")], ["registered"])
            # a regenerated manifest is refused as well
            self.write({pre.PROTOCOL.as_posix(): "# Protocol\n", "configs/a.yaml": "a: 5\n"})
            git(self.repo, "commit", "-q", "-am", "tune")
            rebuilt = pre.build_manifest(self.repo, "HEAD", FROZEN, ())
            self.write({pre.MANIFEST.as_posix(): pre.dump_manifest(rebuilt)})
            self.assertEqual([(p.kind, p.path) for p in pre.check_repo(self.repo)],
                             [("registered", pre.MANIFEST.as_posix())])

    def test_command_line_writes_checks_and_prints(self):
        target = self.repo / pre.MANIFEST
        with mock.patch.object(pre, "REPO_ROOT", self.repo), \
                mock.patch.object(pre, "FROZEN", FROZEN), \
                mock.patch.object(pre, "ADDED", ()), \
                redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            self.assertEqual(pre.main(["manifest", "--rev", "HEAD", "--out", str(target)]), 0)
            self.assertEqual(pre.main(["check"]), 0)
            self.assertEqual(pre.main(["check", "--rev", self.base]), 0)
            self.assertEqual(pre.main(["table"]), 0)
            self.write({"configs/a.yaml": "a: 2\n"})
            self.assertEqual(pre.main(["check"]), 1)
            target.write_text("{", encoding="utf-8")
            self.assertEqual(pre.main(["check"]), 2)
        self.assertIn(f"| `configs/a.yaml` | d012 | `{pre.sha256(b'a: 1' + bytes([10]))}` |",
                      out.getvalue())
        self.assertIn("changed: configs/a.yaml", err.getvalue())


if __name__ == "__main__":
    unittest.main()
