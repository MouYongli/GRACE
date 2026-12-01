"""T033: the guards that open held-out data only after the preregistration tag.

`splits.preregistration_tag_exists` on synthetic repositories, and the change-sequence generator's
refusal of a held-out config before the tag. No sequence is generated and no data is read.
"""

import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from grace.cli.data import changeseq as cli
from grace.eval.datasets.benchmarks.splits import (
    PREREGISTRATION_PROTOCOL,
    PREREGISTRATION_TAG,
    preregistration_tag_exists,
)

ROOT = Path(__file__).resolve().parents[2]


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org",
                           "-c", "commit.gpgsign=false", *args], cwd=repo, check=True,
                          capture_output=True, text=True).stdout.strip()


class TagCheck(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        git(self.repo, "init", "-q", "-b", "main")
        self.commit("README.md", "start")

    def commit(self, name: str, text: str) -> str:
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", name)
        return git(self.repo, "rev-parse", "HEAD")

    def exists(self) -> bool:
        return preregistration_tag_exists(repo=self.repo)

    def test_no_tag_and_no_repository(self):
        self.assertFalse(self.exists())
        with tempfile.TemporaryDirectory() as empty:
            self.assertFalse(preregistration_tag_exists(repo=Path(empty)))

    def test_tag_on_a_commit_without_the_protocol_does_not_count(self):
        git(self.repo, "tag", PREREGISTRATION_TAG)
        self.assertFalse(self.exists())
        self.commit(PREREGISTRATION_PROTOCOL, "# Protocol")       # added after the tagged commit
        self.assertFalse(self.exists())

    def test_tag_on_the_protocol_commit_counts_here_and_in_descendants(self):
        self.commit(PREREGISTRATION_PROTOCOL, "# Protocol")
        git(self.repo, "tag", "-a", PREREGISTRATION_TAG, "-m", "preregistration")
        self.assertTrue(self.exists())
        self.commit("later.txt", "formal run code")
        self.assertTrue(self.exists())

    def test_tag_that_head_does_not_descend_from_does_not_count(self):
        base = git(self.repo, "rev-parse", "HEAD")
        self.commit(PREREGISTRATION_PROTOCOL, "# Protocol")
        git(self.repo, "tag", PREREGISTRATION_TAG)
        git(self.repo, "checkout", "-q", "-b", "other", base)
        self.assertFalse(self.exists())                           # tag is not an ancestor
        self.commit(PREREGISTRATION_PROTOCOL, "# Another protocol")
        self.assertFalse(self.exists())                           # sibling branch with the file
        git(self.repo, "checkout", "-q", "main")
        self.assertTrue(self.exists())


class GeneratorGuard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.runs = Path(tmp.name) / "runs"
        self.runs.mkdir()
        patch = mock.patch.object(cli, "shared_dir", return_value=self.runs)
        patch.start()
        self.addCleanup(patch.stop)

    def run_cli(self, config: Path, out: Path, *extra: str, tag: bool) -> tuple[int, str]:
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            try:
                code = cli.main([str(config), "--out", str(out), "--allow-dirty", *extra],
                                tag_exists=lambda: tag)
            except SystemExit as exc:
                code = exc.code
        return code, err.getvalue()

    def test_held_out_config_is_refused_before_the_tag(self):
        out = self.runs / "E016" / "artifacts" / "held-out"
        code, err = self.run_cli(ROOT / "configs" / "changeseq" / "held-out.yaml", out, tag=False)
        self.assertEqual(code, 2)
        self.assertIn("only after the preregistration tag", err)
        self.assertFalse(out.exists())                            # nothing written, no sequence

    def test_held_out_config_passes_the_guard_after_the_tag(self):
        # With the tag the next check is reached (the model renderer needs --base-url): the guard
        # itself no longer refuses. Still nothing is generated.
        out = self.runs / "E016" / "artifacts" / "held-out"
        code, err = self.run_cli(ROOT / "configs" / "changeseq" / "held-out.yaml", out, tag=True)
        self.assertEqual(code, 2)
        self.assertIn("--base-url", err)
        self.assertNotIn("preregistration tag", err)
        self.assertFalse(out.exists())

    def test_development_run_records_task_and_config_file_hash(self):
        config = self.runs / "tiny.yaml"
        raw = {"dataset": "tiny", "seed": 1, "renderer": "template-v1",
               "cells": [{"families": ["train-travel"], "density": [10], "length": 50,
                          "schedules": ["U2"], "sequences_per_family": 1}]}
        config.write_text("# a comment the resolved config loses\n" + yaml.safe_dump(raw),
                          encoding="utf-8")
        out = self.runs / "T015" / "artifacts" / "tiny-run"
        code, err = self.run_cli(config, out, tag=False)          # development: no tag needed
        self.assertEqual(code, 0, err)
        run = yaml.safe_load((out / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(run["task"], "T015")
        self.assertEqual(run["config_file_sha256"], cli.file_sha256(config))
        self.assertNotEqual(run["config_file_sha256"], run["config_sha256"])
        self.assertEqual(run["held_out_access"], "none")
        other = self.runs / "E016" / "artifacts" / "tiny-run"
        code, _ = self.run_cli(config, other, "--task", "E016", tag=False)
        self.assertEqual(code, 0)
        self.assertEqual(yaml.safe_load((other / "run.json").read_text("utf-8"))["task"], "E016")

    def test_build_dataset_itself_refuses_held_out_families_before_the_tag(self):
        from grace.eval.datasets.changeseq.build import DatasetConfig, build_dataset
        from grace.eval.datasets.changeseq.template_families import FamilyError
        config = DatasetConfig.from_dict({
            "dataset": "tiny", "seed": 1, "allow_held_out": True, "renderer": "template-v1",
            "cells": [{"families": ["restaurant-booking"], "density": [10], "length": 50,
                       "schedules": ["U2"], "sequences_per_family": 1}]})
        out = self.runs / "dataset"
        with self.assertRaises(FamilyError) as caught:
            build_dataset(config, out, "0" * 40, tag_exists=lambda: False)
        self.assertIn("preregistration tag", str(caught.exception))
        self.assertFalse(out.exists())                            # nothing generated or written

    def test_task_is_the_node_directory_or_the_explicit_one(self):
        self.assertEqual(cli.task_of(self.runs / "E016" / "artifacts" / "x", self.runs), "E016")
        self.assertEqual(cli.task_of(self.runs / "scratch" / "x", self.runs, "T015"), "T015")
        with self.assertRaises(ValueError):
            cli.task_of(self.runs / "scratch" / "x", self.runs)


if __name__ == "__main__":
    unittest.main()
