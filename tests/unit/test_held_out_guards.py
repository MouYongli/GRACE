"""The guards that were development-only before the preregistration tag (T033) and now follow the
rule of `splits.load_split`: development always, held-out only once the tag exists, nothing else.

Every guard is tested three ways: held-out refused without the tag, held-out let through with
it, development unchanged whatever the tag says. The tag is injected (`tag_exists=`) or patched
(`splits.preregistration_tag_exists`); the real tag of the checkout is never consulted.

No held-out benchmark content is read: benchmark sources are the synthetic releases of
tests/contracts/benchmark_sources.py, sequences are generated from a development family and only
their `meta.json` is relabelled, and the real configs are used for the kind of a split only (any
loader behind a guard is replaced by a stub).
"""

from __future__ import annotations

import contextlib
import io
import json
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
from grace.eval.datasets.changeseq.template_families import load_split as family_split
from grace.eval.runner.harness.inputs import load_dev
from grace.eval.runner.probes import retrieval_recall as recall_probe
from tests.analysis.test_sequence_audit import make_dataset
from tests.contracts.benchmark_sources import build

E003 = REPO_ROOT / "configs" / "experiments" / "E003-ablation-a-gold.yaml"
FAMILY = family_split().development[0]
SID = f"{FAMILY}-guard-test"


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

    def test_gold_graphs_of_the_retrieval_probe(self):
        with tag(False), self.assertRaisesRegex(ValueError, "preregistration tag"):
            recall_probe.load_gold_graphs(self.datasets["held-out"], [SID])
        with tag(True):
            held = recall_probe.load_gold_graphs(self.datasets["held-out"], [SID])
            with self.assertRaises(ValueError):
                recall_probe.load_gold_graphs(self.datasets["other"], [SID])
        dev = []
        for exists in (False, True):
            with tag(exists):
                dev.append(recall_probe.load_gold_graphs(self.datasets["development"], [SID]))
        self.assertEqual(dev[0][SID].predicates, dev[1][SID].predicates)
        self.assertEqual(held[SID].entities, dev[0][SID].entities)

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
            "ablation_b": lambda: ablation_b.cs_config(
                {"benchmarks": {"change-seq": {"config": dataset, "split": self.split}}}),
            "retrieval_recall": lambda: retrieval_recall.benchmark_config(
                {"slug": dataset["benchmark"], "split": self.split, "config": dataset}),
            "graph_quality": lambda: graph_quality._sequence_config(
                {"sequences": {"dataset": dataset, "split": self.split}})[1],
        }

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
        self.assertFalse(self.defaults[0].parent.exists())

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
