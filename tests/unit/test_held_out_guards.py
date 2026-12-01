"""The guards that were development-only before the preregistration tag (T033) and now follow the
rule of `splits.load_split`: development always, held-out only once the tag exists, nothing else.

Every guard is tested three ways: held-out refused without the tag, held-out let through with
it, development unchanged whatever the tag says. The development tools that have no registered
held-out use stay development-only whatever the tag says. The tag is injected (`tag_exists=`) or
patched (`splits.preregistration_tag_exists`); the real tag of the checkout is never consulted.

No held-out benchmark content is read: benchmark sources are the synthetic releases of
tests/contracts/benchmark_sources.py, sequences are generated from a development family and only
their `meta.json` is relabelled, and the real configs are used for the kind of a split only (any
loader behind a guard is replaced by a stub).
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from grace.cli import (
    ablation_a,
    ablation_a_extracted,
    ablation_b,
    ablation_c,
    channel_ablation,
    evidence_score,
    graph_quality,
    judge_score,
    locomo_score,
    retrieval_recall,
    staleness,
    streaming,
    writer_ablation,
    writer_smoke,
)
from grace.cli.annotate import sequence as sequence_cli
from grace.cli.data import changeseq_crosscheck
from grace.cli.run import judge
from grace.config.paths import REPO_ROOT
from grace.eval.analysis.annotation import sequence_sheet
from grace.eval.datasets.benchmarks import splits
from grace.eval.datasets.changeseq.build import generate_sequence, write_manifest, write_sequence
from grace.eval.datasets.changeseq.gold_sequence import GoldSequenceError, load_gold_sequence
from grace.eval.datasets.changeseq.template_families import CellConfig, ScheduleSpec
from grace.eval.runner.harness.inputs import load_dev
from grace.eval.runner.probes import retrieval_recall as recall_probe
from tests.analysis.test_sequence_audit import make_dataset
from tests.contracts.benchmark_sources import build
from tests.unit.test_ablation_a import FAMILY, SID, write_e005
from tests.unit.test_ablation_a_extracted import write_ingest

E003 = REPO_ROOT / "configs" / "experiments" / "E003-ablation-a-gold.yaml"
E008 = REPO_ROOT / "configs" / "experiments" / "E008-ablation-a-extracted.yaml"


class Reached(Exception):
    """Raised by a stub placed right behind a guard: the guard let the call through."""


def tag(exists: bool):
    """Patch the one tag check that `splits.split_open` consults."""
    return mock.patch.object(splits, "preregistration_tag_exists", return_value=exists)


def write_dataset(root: Path, split: str) -> Path:
    """A generated dataset with one sequence of a development family; `split` is what its
    meta.json says (the sequence itself is never one of a held-out family)."""
    cell = CellConfig(family=FAMILY, length=60, density=30.0, mention_rate=20.0,
                      schedules=(ScheduleSpec("U", m=5),))
    bundle = generate_sequence(FAMILY, cell, 7, SID, validate=None)
    dataset = root / split / "dataset"
    write_sequence(bundle, dataset / "sequences" / SID, split=split, code_sha="0" * 40,
                   master_seed=7)
    (dataset / "dataset.json").write_text(json.dumps(
        {"sequences": [{"sequence_id": SID, "path": f"sequences/{SID}"}]}), encoding="utf-8")
    write_manifest(dataset)
    return dataset


class RuleTest(unittest.TestCase):
    def test_development_is_open_and_held_out_follows_the_tag(self):
        for exists in (False, True):
            self.assertTrue(splits.split_open("development", lambda exists=exists: exists))
            self.assertEqual(splits.split_open("held-out", lambda exists=exists: exists), exists)
            for kind in ("fixture", "test", "", None):
                self.assertFalse(splits.split_open(kind, lambda exists=exists: exists), kind)

    def test_default_is_the_one_tag_check(self):
        for exists in (False, True):
            with tag(exists) as check:
                self.assertEqual(splits.split_open("held-out"), exists)
                self.assertTrue(splits.split_open("development"))
                check.assert_called_once_with()               # development never asks

    def test_run_record_entry(self):
        self.assertEqual(splits.held_out_access("development"), "none")
        self.assertEqual(splits.held_out_access("development", "fixture"), "none")
        self.assertIn("after the preregistration tag",
                      splits.held_out_access("development", "held-out"))


class HarnessInputsTest(unittest.TestCase):
    """`load_dev`, through which every system, ingest and read stage loads benchmark data."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def load(self, slug: str, split: str, exists: bool):
        return load_dev(slug, split, config=build(slug, self.root / slug / str(exists)),
                        data_root=self.root / slug / str(exists), tag_exists=lambda: exists)

    def test_held_out_is_refused_without_the_tag_and_loaded_with_it(self):
        for slug in ("locomo", "longmemeval-s", "multiwoz"):
            with self.subTest(slug=slug):
                with self.assertRaisesRegex(ValueError, "preregistration tag"):
                    self.load(slug, "held-out", False)
                inputs = self.load(slug, "held-out", True)
                self.assertEqual((inputs.benchmark, inputs.split), (slug, "held-out"))
                self.assertTrue(inputs.histories)
                self.assertTrue(all(h.history.split == "held-out" for h in inputs.histories))

    def test_development_does_not_depend_on_the_tag(self):
        for slug in ("locomo", "longmemeval-s", "multiwoz"):
            with self.subTest(slug=slug):
                before, after = self.load(slug, "dev", False), self.load(slug, "dev", True)
                self.assertEqual(before.histories, after.histories)
                self.assertEqual((before.split, before.schedule, before.manifest_sha256),
                                 (after.split, after.schedule, after.manifest_sha256))

    def test_default_tag_check_fails_closed_in_a_repository_without_the_tag(self):
        # No `tag_exists` argument: the default is `preregistration_tag_exists`, pointed here at a
        # temporary repository instead of this checkout.
        repo = self.root / "repo"
        repo.mkdir()

        def git(*args: str) -> None:
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org",
                            "-c", "commit.gpgsign=false", *args], cwd=repo, check=True,
                           capture_output=True)

        def commit(name: str) -> None:
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_text(name, encoding="utf-8")
            git("add", "-A")
            git("commit", "-q", "-m", name)

        git("init", "-q", "-b", "main")
        commit("README.md")
        config = build("locomo", self.root / "data")
        check = splits.preregistration_tag_exists
        with mock.patch.object(check, "__defaults__", (splits.PREREGISTRATION_TAG, repo)):
            with self.assertRaisesRegex(ValueError, "preregistration tag"):
                load_dev("locomo", "held-out", config=config, data_root=self.root / "data")
            git("tag", splits.PREREGISTRATION_TAG)                # a tag without the protocol
            with self.assertRaisesRegex(ValueError, "preregistration tag"):
                load_dev("locomo", "held-out", config=config, data_root=self.root / "data")
            self.assertEqual(load_dev("locomo", "dev", config=config,
                                      data_root=self.root / "data").split, "dev")
            git("tag", "-d", splits.PREREGISTRATION_TAG)
            commit(splits.PREREGISTRATION_PROTOCOL)
            git("tag", splits.PREREGISTRATION_TAG)
            inputs = load_dev("locomo", "held-out", config=config, data_root=self.root / "data")
            self.assertEqual(inputs.split, "held-out")

    def test_other_kinds_and_unknown_splits_stay_refused(self):
        config = build("locomo", self.root)
        spec = config.splits["dev"]
        fixture = type(config)(**{**config.__dict__, "splits": {
            "dev": type(spec)(**{**spec.__dict__, "kind": "fixture"})}})
        for exists in (False, True):
            with self.assertRaises(ValueError):
                load_dev("locomo", "dev", config=fixture, data_root=self.root,
                         tag_exists=lambda exists=exists: exists)
            with self.assertRaises(ValueError):
                load_dev("locomo", "test", config=config, data_root=self.root,
                         tag_exists=lambda exists=exists: exists)


class SequenceLoadersTest(unittest.TestCase):
    """Loaders of generated sequences that check the split in `meta.json`."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.datasets = {s: write_dataset(root, s) for s in ("development", "held-out", "other")}
        cls.out = root / "out"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def seq_dir(self, split: str) -> Path:
        return self.datasets[split] / "sequences" / SID

    def test_gold_sequence(self):
        with self.assertRaisesRegex(GoldSequenceError, "preregistration tag"):
            load_gold_sequence(self.seq_dir("held-out"), tag_exists=lambda: False)
        with tag(False), self.assertRaises(GoldSequenceError):
            load_gold_sequence(self.seq_dir("held-out"))          # the default is the tag check
        held = load_gold_sequence(self.seq_dir("held-out"), tag_exists=lambda: True)
        dev = [load_gold_sequence(self.seq_dir("development"), tag_exists=lambda e=e: e)
               for e in (False, True)]
        self.assertEqual(dev[0].labels, dev[1].labels)
        self.assertEqual(dev[0].log, dev[1].log)
        self.assertEqual(held.labels, dev[0].labels)              # the split changes nothing else
        for exists in (False, True):
            with self.assertRaises(GoldSequenceError):
                load_gold_sequence(self.seq_dir("other"), tag_exists=lambda e=exists: e)

    def test_gold_graphs_of_the_retrieval_probe_stay_development_only(self):
        for exists in (False, True):
            with tag(exists) as check:
                for split in ("held-out", "other"):
                    with self.assertRaisesRegex(ValueError, "no registered held-out use"):
                        recall_probe.load_gold_graphs(self.datasets[split], [SID])
                graphs = recall_probe.load_gold_graphs(self.datasets["development"], [SID])
                self.assertTrue(graphs[SID].predicates)
                check.assert_not_called()

    def test_surface_labels_of_ablation_c(self):
        with tag(False), self.assertRaisesRegex(ValueError, "preregistration tag"):
            ablation_c.surface_labels(self.seq_dir("held-out"))
        with tag(True):
            held = ablation_c.surface_labels(self.seq_dir("held-out"))
            with self.assertRaises(ValueError):
                ablation_c.surface_labels(self.seq_dir("other"))
        for exists in (False, True):
            with tag(exists):
                self.assertEqual(ablation_c.surface_labels(self.seq_dir("development")), held)

    def crosscheck(self, split: str, exists: bool) -> dict:
        out = self.out / f"{split}-{exists}"
        out.mkdir(parents=True)
        with tag(exists):
            return changeseq_crosscheck.run_check(self.datasets[split], out, ["rdf11"])

    def test_crosscheck(self):
        with self.assertRaisesRegex(ValueError, "preregistration tag"):
            self.crosscheck("held-out", False)
        with self.assertRaises(ValueError):
            self.crosscheck("other", True)
        held = self.crosscheck("held-out", True)
        dev = [self.crosscheck("development", exists) for exists in (False, True)]
        self.assertEqual(dev[0], dev[1])
        self.assertEqual(held["totals"], dev[0]["totals"])


class DriverConfigTest(unittest.TestCase):
    """Drivers that check the kind of the split named in their experiment config."""

    def setUp(self):
        self.dataset = yaml.safe_load(E003.read_text(encoding="utf-8"))["benchmark"]["config"]
        (self.split,) = self.dataset["splits"]

    def of_kind(self, kind: str) -> dict:
        dataset = json.loads(json.dumps(self.dataset))
        dataset["splits"][self.split]["kind"] = kind
        return dataset

    def guards(self, kind: str):
        dataset = self.of_kind(kind)
        nested = {"benchmark": {"config": dataset, "split": self.split}}
        return {
            "ablation_a": lambda: ablation_a.benchmark_config(nested),
            "ablation_a_extracted": lambda: ablation_a_extracted.benchmark_config(nested),
            "ablation_c": lambda: ablation_c.benchmark_config(nested),
        }

    def development_only(self, kind: str):
        """Tools with no registered held-out use (writer and retrieval measurements of
        development; `retrieval_recall.benchmark_config` is also the guard of
        `graph_quality extract`, `writer_smoke` and `writer_ablation`)."""
        dataset = self.of_kind(kind)
        return {
            "ablation_b": lambda: ablation_b.cs_config(
                {"benchmarks": {"change-seq": {"config": dataset, "split": self.split}}}),
            "retrieval_recall": lambda: retrieval_recall.benchmark_config(
                {"slug": dataset["benchmark"], "split": self.split, "config": dataset}),
            "graph_quality": lambda: graph_quality._sequence_config(
                {"sequences": {"dataset": dataset, "split": self.split}})[1],
        }

    def test_development_only_tools_refuse_held_out_whatever_the_tag(self):
        self.assertIs(writer_smoke.benchmark_config, retrieval_recall.benchmark_config)
        self.assertIs(writer_ablation.benchmark_config, retrieval_recall.benchmark_config)
        for name in self.development_only("development"):
            with self.subTest(driver=name):
                for exists in (False, True):
                    with tag(exists) as check:
                        for kind in ("held-out", "fixture"):
                            with self.assertRaisesRegex((ValueError, SystemExit),
                                                        "no registered held-out use"):
                                self.development_only(kind)[name]()
                        config = self.development_only("development")[name]()
                        self.assertEqual(config.splits[self.split].kind, "development")
                        check.assert_not_called()

    def test_held_out_follows_the_tag_and_development_does_not(self):
        for name in self.guards("development"):
            with self.subTest(driver=name):
                with tag(False), self.assertRaisesRegex((ValueError, SystemExit),
                                                        "preregistration tag"):
                    self.guards("held-out")[name]()
                with tag(True):
                    held = self.guards("held-out")[name]()
                    self.assertEqual(held.splits[self.split].kind, "held-out")
                    with self.assertRaises((ValueError, SystemExit)):
                        self.guards("fixture")[name]()
                configs = []
                for exists in (False, True):
                    with tag(exists):
                        configs.append(self.guards("development")[name]())
                self.assertEqual(configs[0], configs[1])
                self.assertEqual(configs[0].splits[self.split].kind, "development")


class StageGuardTest(unittest.TestCase):
    """Judge, score and measurement stages that read the split of an upstream run. The real
    benchmark configs give the kind of `dev` and `held-out`; what follows the guard is a stub or
    a check that fails first, so no benchmark file is opened."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def upstream(self, split: str, **extra) -> Path:
        run = self.root / f"run-{split}"
        run.mkdir(exist_ok=True)
        (run / "run.json").write_text(json.dumps(
            {"run_id": f"X-{split}", "status": "completed", "stage": "system", "data": []}),
            encoding="utf-8")
        (run / "resolved-config.yaml").write_text(yaml.safe_dump(
            {"benchmark": "locomo", "split": split, "histories": [], **extra}), encoding="utf-8")
        return run

    def cli(self, main, argv: list[str]) -> str:
        """stderr of a command that must stop with an argument error."""
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()), \
                self.assertRaises(SystemExit) as caught:
            main(argv)
        self.assertEqual(caught.exception.code, 2)
        return err.getvalue()

    def check_cli(self, main, extra: list[str]):
        # Behind the guard the next check refuses a --run-root outside runs_root.
        def run(split: str, exists: bool) -> str:
            with tag(exists):
                return self.cli(main, ["--run", str(self.upstream(split)),
                                       "--run-root", str(self.root / "elsewhere"), *extra])
        self.assertIn("preregistration tag", run("held-out", False))
        for split, exists in (("held-out", True), ("dev", False), ("dev", True)):
            err = run(split, exists)
            self.assertIn("--run-root must be under runs_root", err)
            self.assertNotIn("preregistration tag", err)
        self.assertFalse((self.root / "elsewhere").exists())

    def test_locomo_score(self):
        self.check_cli(locomo_score.main, ["--experiment", "E000"])

    def test_evidence_score(self):
        self.check_cli(evidence_score.main, ["--experiment", "E000"])

    def test_judge_score(self):
        self.check_cli(judge_score.main, [])

    def test_channel_ablation(self):
        def run(split: str, exists: bool):
            argv = ["--arm", f"a={self.upstream(split)}", "--experiment", "E000",
                    "--run-root", str(self.root / "runs")]
            with tag(exists), \
                    mock.patch.object(channel_ablation, "shared_dir", return_value=self.root), \
                    mock.patch.object(channel_ablation.rundir, "create", side_effect=Reached):
                return channel_ablation.main(argv)
        self.assertIn("preregistration tag", self.cli(lambda argv: run("held-out", False), []))
        for split, exists in (("held-out", True), ("dev", False), ("dev", True)):
            with self.assertRaises(Reached):
                run(split, exists)

    def test_judge_stage(self):
        # Behind the guard: only the native schedule is judged.
        def run(split: str, exists: bool):
            with tag(exists):
                judge.upstream_inputs(self.upstream(split, read_tasks="other.jsonl"), "none")
        with self.assertRaisesRegex(ValueError, "preregistration tag"):
            run("held-out", False)
        for split, exists in (("held-out", True), ("dev", False), ("dev", True)):
            with self.assertRaisesRegex(ValueError, "native schedule only"):
                run(split, exists)

    def test_streaming(self):
        def run(split: str, exists: bool):
            resolved = {"benchmark": "locomo", "split": split, "histories": [],
                        "read_tasks": streaming.STREAMING_SCHEDULE}
            with tag(exists), mock.patch.object(streaming, "load_split", side_effect=Reached):
                streaming.copy_records(self.root, resolved, self.root / "out")
        with self.assertRaisesRegex(SystemExit, "preregistration tag"):
            run("held-out", False)
        for split, exists in (("held-out", True), ("dev", False), ("dev", True)):
            with self.assertRaises(Reached):
                run(split, exists)

    def test_staleness(self):
        def run(split: str, exists: bool):
            config = {"experiment": "E000", "benchmarks": {"locomo": {"split": split}}}
            with tag(exists), mock.patch.object(staleness, "load_split", side_effect=Reached):
                staleness.load_records(config, "locomo")
        with self.assertRaisesRegex(ValueError, "preregistration tag"):
            run("held-out", False)
        for split, exists in (("held-out", True), ("dev", False), ("dev", True)):
            with self.assertRaises(Reached):
                run(split, exists)


    def test_graph_quality_coverage_stays_development_only(self):
        def run(split: str, exists: bool):
            ingest = self.upstream(split)
            record = json.loads((ingest / "run.json").read_text(encoding="utf-8"))
            (ingest / "run.json").write_text(json.dumps({**record, "stage": "ingest"}),
                                             encoding="utf-8")
            args = argparse.Namespace(config=E003, ingest_run=ingest)
            with tag(exists) as check, \
                    mock.patch.object(graph_quality, "_Run", side_effect=Reached):
                try:
                    graph_quality.coverage(args)
                finally:
                    check.assert_not_called()
        for exists in (False, True):
            with self.assertRaisesRegex(SystemExit, "no registered held-out use"):
                run("held-out", exists)
            with self.assertRaises(Reached):
                run("dev", exists)


class RunRecordTest(unittest.TestCase):
    """`held_out_access` in the run records that a held-out run can reach: not `none` for a
    held-out split, `none` for development. The record is captured where it is created and the
    run stops there; nothing behind it is executed."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def upstream(self, split: str) -> Path:
        run = self.root / f"run-{split}"
        run.mkdir(exist_ok=True)
        (run / "run.json").write_text(json.dumps(
            {"run_id": f"X-{split}", "status": "completed", "stage": "system", "data": [],
             "seed": 0, "experiment": "E000", "config_path": "x.yaml"}), encoding="utf-8")
        (run / "resolved-config.yaml").write_text(yaml.safe_dump(
            {"benchmark": "locomo", "split": split, "histories": [],
             "read_tasks": "read_tasks.jsonl", "budget_tokens": 1}), encoding="utf-8")
        return run

    def captured(self, module, call) -> dict:
        """The data of the first run record `call` creates through `module.rundir.RunJson`."""
        seen = []

        def capture(run_dir, data):
            seen.append(data)
            raise Reached

        with tag(True), mock.patch.object(module.rundir, "RunJson", side_effect=capture), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(Reached):
            call()
        return seen[0]

    def check(self, module, call):
        self.assertIn("after the preregistration tag",
                      self.captured(module, lambda: call("held-out"))["held_out_access"])
        self.assertEqual(self.captured(module, lambda: call("dev"))["held_out_access"], "none")

    def score_cli(self, module, option: str, extra: list[str]):
        def call(split: str):
            argv = [option, str(self.upstream(split)) if option == "--run"
                    else f"a={self.upstream(split)}", "--experiment", "E000",
                    "--run-root", str(self.root / "runs" / module.__name__ / split), *extra]
            with mock.patch.object(module, "shared_dir", return_value=self.root / "runs"):
                module.main(argv)
        self.check(module, call)

    def test_locomo_score(self):
        self.score_cli(locomo_score, "--run", [])

    def test_evidence_score(self):
        self.score_cli(evidence_score, "--run", [])

    def test_judge_score(self):
        self.score_cli(judge_score, "--run", [])

    def test_channel_ablation(self):
        self.score_cli(channel_ablation, "--arm", [])

    def test_ablation_a_extracted_probe(self):
        from grace.eval.runner.harness.rundir import CodeState

        def call(split: str):
            kind = "held-out" if split == "held-out" else "development"
            root = self.root / "e008" / split
            dataset = write_dataset(root, kind)
            seq = load_gold_sequence(dataset / "sequences" / SID, tag_exists=lambda: True)
            config = yaml.safe_load(E008.read_text(encoding="utf-8"))
            bench = config["benchmark"]["config"]
            bench["data_root"] = kind
            bench["manifest_sha256"] = hashlib.sha256(
                (dataset / "MANIFEST.sha256").read_bytes()).hexdigest()
            bench["splits"]["dev"]["histories"] = [SID]
            bench["splits"]["dev"]["kind"] = kind
            path = root / "config.yaml"
            path.write_text(yaml.safe_dump(config), encoding="utf-8")
            ablation_a_extracted.run_probe(
                path, write_ingest(root, seq, bench), "per_turn", root=root / "runs",
                data_root=root, code=CodeState("a" * 40, False), command="test", processes=1,
                e005_dir=write_e005(root))
        self.check(ablation_a_extracted, call)

    def test_changeseq_crosscheck(self):
        # The record is a plain dict written to run.json before the check starts; the splits come
        # from dataset.json and every meta.json, read before the run directory is created.
        def record(split: str, exists: bool) -> tuple[int, Path]:
            upstream = self.root / "up" / f"{split}-{exists}"
            dataset = write_dataset(upstream.parent / f"tmp-{split}-{exists}", split)
            upstream.mkdir(parents=True)
            dataset.rename(upstream / "dataset")
            (upstream / "run.json").write_text(json.dumps({
                "run_id": upstream.name, "status": "completed", "config_path": "x.yaml",
                "config_sha256": "0" * 64, "seed": 7, "code_sha": "0" * 40,
                "manifest_sha256": hashlib.sha256(
                    (upstream / "dataset" / "MANIFEST.sha256").read_bytes()).hexdigest()}),
                encoding="utf-8")
            out = self.root / "runs" / "T000" / f"{split}-{exists}"
            with tag(exists), contextlib.redirect_stdout(io.StringIO()), \
                    mock.patch.object(changeseq_crosscheck, "shared_dir",
                                      return_value=self.root / "runs"):
                try:
                    code = changeseq_crosscheck.main([str(upstream), "--out", str(out),
                                                      "--allow-dirty"])
                except ValueError:
                    code = 1
            return code, out / "run.json"

        code, path = record("held-out", True)
        run = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual((code, run["status"]), (0, "completed"))
        self.assertIn("after the preregistration tag", run["held_out_access"])
        code, path = record("development", False)
        run = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual((code, run["status"], run["held_out_access"]), (0, "completed", "none"))
        code, path = record("held-out", False)                    # refused: a failed run that
        run = json.loads(path.read_text(encoding="utf-8"))        # still names what it opened
        self.assertEqual((code, run["status"]), (1, "failed"))
        self.assertIn("after the preregistration tag", run["held_out_access"])


class SequenceAuditTest(unittest.TestCase):
    """The sampler of the sequence audit and its command line, on synthetic datasets."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dev = make_dataset(self.root / "dev")
        self.held = make_dataset(self.root / "held", split="held-out")
        self.defaults = (self.root / "default" / "sheet.csv", self.root / "default" / "sample.json")
        for name, path in zip(("SHEET", "RECORD"), self.defaults, strict=True):
            patch = mock.patch.object(sequence_cli, name, path)
            patch.start()
            self.addCleanup(patch.stop)

    def sheet(self, dataset: Path, *paths: str, exists: bool) -> tuple[int, str]:
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            try:
                code = sequence_cli.main(["sheet", "--dataset", str(dataset), *paths],
                                         tag_exists=lambda: exists)
            except SystemExit as exc:
                code = exc.code
        return code, err.getvalue()

    def explicit(self, name: str) -> tuple[str, ...]:
        return ("--out", str(self.root / name / "sheet.csv"),
                "--record", str(self.root / name / "sample.json"))

    def test_sampler_refuses_held_out_unless_the_caller_opens_it(self):
        dev = sequence_sheet.load_dataset(self.dev).sequences
        held = sequence_sheet.load_dataset(self.held).sequences
        with self.assertRaises(sequence_sheet.SampleError):
            sequence_sheet.select_sequences(held)
        self.assertEqual(sequence_sheet.select_sequences(held, held_out_open=True),
                         sequence_sheet.select_sequences(dev))    # same IDs: same seeded sample
        self.assertEqual(sequence_sheet.select_sequences(dev, held_out_open=True),
                         sequence_sheet.select_sequences(dev))
        mixed = dict(dev)
        first = next(iter(held))
        mixed["extra"] = held[first]
        for opened in (False, True):
            with self.assertRaises(sequence_sheet.SampleError):
                sequence_sheet.select_sequences(mixed, held_out_open=opened)
            with self.assertRaises(sequence_sheet.SampleError):
                sequence_sheet.select_sequences(
                    make_unsplit(held), held_out_open=opened)

    def test_held_out_dataset_needs_the_tag(self):
        code, err = self.sheet(self.held, *self.explicit("a"), exists=False)
        self.assertEqual(code, 2)
        self.assertIn("preregistration tag", err)
        self.assertFalse((self.root / "a").exists())

    def test_held_out_dataset_never_writes_to_the_default_paths(self):
        cases = [(), ("--out", str(self.root / "b" / "sheet.csv")),
                 ("--record", str(self.root / "b" / "sample.json")),
                 ("--out", str(self.defaults[0]), "--record", str(self.root / "b" / "s.json")),
                 ("--out", str(self.root / "b" / "s.csv"), "--record", str(self.defaults[1]))]
        for paths in cases:
            with self.subTest(paths=paths):
                code, err = self.sheet(self.held, *paths, exists=True)
                self.assertEqual(code, 2)
                self.assertIn("pass --out and --record", err)
        self.assertFalse(self.defaults[0].parent.exists())
        self.assertFalse((self.root / "b").exists())

    def test_held_out_dataset_with_the_tag_and_explicit_paths(self):
        code, err = self.sheet(self.held, *self.explicit("c"), exists=True)
        self.assertEqual(code, 0, err)
        record = json.loads((self.root / "c" / "sample.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(record["sequences"]), ["fam-a", "fam-b"])
        self.assertEqual(record["split"], "held-out")
        self.assertFalse(self.defaults[0].parent.exists())

    def test_held_out_dataset_needs_two_different_new_files(self):
        same = str(self.root / "e" / "one.file")
        code, err = self.sheet(self.held, "--out", same, "--record", same, exists=True)
        self.assertEqual(code, 2)
        self.assertIn("two different files", err)
        self.assertFalse((self.root / "e").exists())
        for existing in ("--out", "--record"):
            with self.subTest(existing=existing):
                paths = dict(zip(("--out", "--record"), self.explicit(existing)[1::2],
                                 strict=True))
                Path(paths[existing]).parent.mkdir(parents=True)
                Path(paths[existing]).write_text("kept", encoding="utf-8")
                code, err = self.sheet(self.held, *(x for kv in paths.items() for x in kv),
                                       exists=True)
                self.assertEqual(code, 2)
                self.assertIn("never replaces a file", err)
                self.assertEqual(Path(paths[existing]).read_text(encoding="utf-8"), "kept")
                self.assertEqual(len(list(Path(paths[existing]).parent.iterdir())), 1)

    def test_held_out_dataset_is_not_written_among_tracked_annotations(self):
        # The annotation directory of any checkout, not only of this one.
        other = self.root / "other-checkout" / "docs" / "research" / "annotations" / "audit-2"
        outside = self.root / "f"
        cases = [(other / "sheet.csv", outside / "sample.json"),
                 (outside / "sheet.csv", other / "sample.json"),
                 (other / "sheet.csv", other / "sample.json")]
        for out, record in cases:
            with self.subTest(out=out, record=record):
                code, err = self.sheet(self.held, "--out", str(out), "--record", str(record),
                                       exists=True)
                self.assertEqual(code, 2)
                self.assertIn("docs/research/annotations/", err)
        self.assertFalse(other.exists())
        self.assertFalse(outside.exists())
        code, err = self.sheet(self.dev, "--out", str(other / "sheet.csv"),
                               "--record", str(other / "sample.json"), exists=False)
        self.assertEqual(code, 0, err)                            # development is not restricted

    def test_development_record_has_no_split_key(self):
        _, record = sequence_sheet.build_sheet(sequence_sheet.load_dataset(self.dev))
        self.assertNotIn("split", record)
        _, held = sequence_sheet.build_sheet(sequence_sheet.load_dataset(self.held),
                                             held_out_open=True)
        self.assertEqual({k: v for k, v in held.items() if k not in ("split", "manifest_sha256")},
                         {k: v for k, v in record.items() if k != "manifest_sha256"})

    def test_development_sheet_is_the_same_with_and_without_the_tag(self):
        outputs = []
        for exists in (False, True):
            code, err = self.sheet(self.dev, exists=exists)       # default paths
            self.assertEqual(code, 0, err)
            outputs.append(tuple(p.read_bytes() for p in self.defaults))
        self.assertEqual(outputs[0], outputs[1])
        code, err = self.sheet(self.dev, *self.explicit("d"), exists=False)
        self.assertEqual(code, 0, err)
        self.assertEqual((self.root / "d" / "sheet.csv").read_bytes(), outputs[0][0])
        rows, record = sequence_sheet.build_sheet(sequence_sheet.load_dataset(self.dev))
        self.assertEqual(record["sequences"],
                         json.loads(outputs[0][1].decode("utf-8"))["sequences"])


def make_unsplit(sequences):
    """The same pool with the split missing from every meta."""
    return {sid: type(seq)(seq.sequence_id, {k: v for k, v in seq.meta.items() if k != "split"},
                           seq.messages, seq.events, seq.questions)
            for sid, seq in sequences.items()}


if __name__ == "__main__":
    unittest.main()
