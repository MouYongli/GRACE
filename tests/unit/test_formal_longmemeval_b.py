"""E019 part B driver (`grace.cli.formal_longmemeval_b`): the config it reads, the cells it runs,
what it refuses, the full-history window of D012 decision (29) and the official judge stage.
No data file is opened, no model is called and no server is contacted."""

import argparse
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from grace.cli import formal_longmemeval as part_a
from grace.cli import formal_longmemeval_b as fb
from grace.cli import preregistration
from grace.cli.run import judge as judge_stage
from grace.config.paths import REPO_ROOT
from grace.eval.runner.harness import drive, rundir, stages
from grace.eval.runner.harness.rundir import CodeState
from tests.llm.fakes import WordCounter, completion

ENV = {"AZURE_OPENAI_ENDPOINT": "http://judge.invalid/openai/v1",
       "AZURE_OPENAI_DEPLOYMENT": "judge-deployment", "AZURE_OPENAI_API_KEY": "not-a-key"}
PRICES = {"input": 0.484, "cached_input": 0.121, "output": 1.936}
ORIGINAL_CREATE = rundir.create


def load(path: str) -> dict:
    return yaml.safe_load((REPO_ROOT / path).read_text(encoding="utf-8"))


def quiet(function, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        result = function(*args, **kwargs)
    return result, out.getvalue()


class ConfigFollowsTheDecisions(unittest.TestCase):
    def setUp(self):
        self.config = fb.load_accuracy()

    def test_every_file_the_config_names_is_frozen_or_a_planned_addition(self):
        frozen = {f["path"] for f in json.loads(
            (REPO_ROOT / "docs/research/preregistration/manifest.json").read_text())["files"]}
        named = {s["engine"] for s in self.config["systems"].values()}
        named |= {r["model"] for r in self.config["readers"].values()}
        named |= {self.config["judge"]["config"], self.config["official_judge"]["config"],
                  self.config["benchmark"]["config"], self.config["official_judge"]
                  ["proxy_counter"]}
        self.assertEqual(named - frozen, set())

    def test_readers_and_servers_are_those_of_the_development_comparison(self):
        t037 = load("configs/experiments/T037-date-rendering.yaml")
        for reader in ("qwen3-8b", "qwen3-32b"):
            self.assertEqual(self.config["readers"][reader], t037["readers"][reader])
        self.assertEqual(self.config["servers"], t037["servers"])
        self.assertEqual(self.config["seed"], 0)

    def test_the_population_is_that_of_part_a(self):
        a = load("configs/experiments/E019/natural-staleness.yaml")["population"]
        for key in ("histories", "histories_sha256", "expected"):
            self.assertEqual(self.config["population"][key], a[key])
        self.assertEqual(len(fb.population(self.config)), 277)
        self.assertEqual(self.config["part_a"]["run"].split("/")[-1],
                         "E019-20261202T012058Z-66b4")

    def test_the_scope_of_decision_31(self):
        systems = self.config["systems"]
        budgeted = {"grace", "grace-slots", "grace-append-only", "grace-template", "rrf",
                    "slot-table", "summary-reuse", "summary-rewrite", "mem0"}
        self.assertEqual(set(systems), budgeted | {"full-history-cached"})
        for name in budgeted:
            self.assertEqual(systems[name]["budgets"], [256, 512, 1024], name)   # no `full`
            self.assertEqual(systems[name]["readers"], ["qwen3-8b"] if name == "summary-rewrite"
                             else ["qwen3-8b", "qwen3-32b"], name)
        self.assertEqual((systems["grace"]["ingest"], systems["grace-template"]["ingest"]),
                         ("part-a", "part-a"))
        full = systems["full-history-cached"]
        self.assertEqual((full["readers"], full["budgets"], full["stage"]),
                         (["qwen3.5-27b", "gemma-4-31b-it"], ["full"], "system"))

    def test_decision_29_sets_the_window_of_the_long_context_model(self):
        full = self.config["systems"]["full-history-cached"]
        self.assertEqual(full["engine_params"],
                         {"window_tokens": 262144, "prompt_reserve_tokens": 1024})
        for model in ("qwen3.5-27b", "gemma-4-31b-it"):
            self.assertEqual(load(f"configs/models/{model}.yaml")
                             ["config_max_position_embeddings"], 262144)
        frozen = drive.load_engine_config(REPO_ROOT / full["engine"])
        self.assertEqual(frozen["params"]["window_tokens"], 32768)           # file unchanged

    def test_engine_params_are_refused_outside_decision_29(self):
        bad = load("configs/experiments/E019/accuracy.yaml")
        bad["systems"]["grace"]["engine_params"] = {"window_tokens": 1}
        bad2 = load("configs/experiments/E019/accuracy.yaml")
        bad2["systems"]["full-history-cached"]["engine_params"]["last_k"] = 3
        bad3 = load("configs/experiments/E019/accuracy.yaml")
        bad3["population"]["histories_sha256"] = "0" * 64
        for config in (bad, bad2, bad3):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "a.yaml"
                path.write_text(yaml.safe_dump(config))
                with self.assertRaises(fb.FormalRunError):
                    fb.load_accuracy(path)

    def test_the_override_applies_to_one_engine_for_one_call(self):
        full = REPO_ROOT / "configs/engines/full-history-cached.yaml"
        plain = REPO_ROOT / "configs/engines/full-history.yaml"
        with fb.engine_overrides(self.config, "full-history-cached"):
            self.assertEqual(drive.load_engine_config(full)["params"]["window_tokens"], 262144)
            self.assertEqual(stages.load_engine_config(full)["params"]["window_tokens"], 262144)
            self.assertEqual(drive.load_engine_config(plain)["params"]["window_tokens"], 32768)
        self.assertEqual(drive.load_engine_config(full)["params"]["window_tokens"], 32768)
        with fb.engine_overrides(self.config, "rrf"):
            self.assertEqual(drive.load_engine_config(full)["params"]["window_tokens"], 32768)


class Cells(unittest.TestCase):
    def setUp(self):
        self.config = fb.load_accuracy()

    def args(self, **values):
        return argparse.Namespace(**{"reader": None, **values})

    def test_readers_and_budgets_of_each_system(self):
        self.assertEqual(fb.budget_of(self.config, "grace", "512"), 512)
        self.assertIsNone(fb.budget_of(self.config, "full-history-cached", "full"))
        for system, budget in (("grace", "full"), ("full-history-cached", "1024")):
            with self.assertRaisesRegex(fb.FormalRunError, "decision 31"):
                fb.budget_of(self.config, system, budget)
        with self.assertRaisesRegex(fb.FormalRunError, "decision 31"):
            fb.check_reader(self.config, "summary-rewrite", "qwen3-32b")
        with self.assertRaisesRegex(fb.FormalRunError, "decision 31"):
            fb.check_reader(self.config, "grace", "qwen3.5-27b")
        with self.assertRaisesRegex(fb.FormalRunError, "decision 31"):
            fb.wanted_cell(self.args(command="run", system="full-history-cached",
                                     reader="qwen3-8b", budget="full"), self.config)

    def test_ingest_cells(self):
        cell = fb.wanted_cell(self.args(command="ingest", system="grace-slots"), self.config)
        self.assertEqual(cell, {"stage": "ingest", "engine_config": "configs/engines/"
                                "grace-slots.yaml", "model_config": "configs/models/qwen3-8b.yaml"})
        cell = fb.wanted_cell(self.args(command="ingest", system="mem0", reader="qwen3-32b"),
                              self.config)
        self.assertEqual(cell["model_config"], "configs/models/qwen3-32b.yaml")
        for system, reader, message in (("grace", None, "part A"),
                                        ("grace-template", None, "part A"),
                                        ("rrf", None, "no ingest run"),
                                        ("mem0", None, "give --reader"),
                                        ("summary-rewrite", "qwen3-32b", "decision 31"),
                                        ("grace-slots", "qwen3-32b", "omit --reader")):
            with self.assertRaisesRegex(fb.FormalRunError, message, msg=system):
                fb.wanted_cell(self.args(command="ingest", system=system, reader=reader),
                               self.config)

    def test_the_mapping_for_the_development_driver(self):
        mapping = fb.reader_scale_config(self.config, "grace", "qwen3-8b", 256, "held-out",
                                         Path("/x/ingest"), {})
        entry = mapping["systems"]["grace"]["targets"]["longmemeval-s"]
        self.assertEqual((entry["stage"], entry["upstream"], entry["workers"]),
                         ("read", "/x/ingest", 2))
        self.assertEqual((mapping["experiment"], mapping["budget"], mapping["run_root"]),
                         ("E019", 256, "E019/artifacts/m02-E019"))
        with self.assertRaisesRegex(fb.FormalRunError, "--reader-url"):
            fb.reader_scale_config(self.config, "full-history-cached", "qwen3.5-27b", None,
                                   "held-out", None, {})
        mapping = fb.reader_scale_config(self.config, "full-history-cached", "qwen3.5-27b",
                                         None, "held-out", None, {"reader": "http://h:9/v1"})
        self.assertEqual((mapping["budget"], mapping["readers"]["qwen3.5-27b"]["base_url"]),
                         ("full", "http://h:9/v1"))

    def test_run_roots(self):
        runs = fb.shared_dir("runs_root").resolve()
        self.assertEqual(fb.run_root(self.config, None),
                         runs / "E019" / "artifacts" / "m02-E019")
        for ok in (runs / "scratch" / "x", runs / "E019" / "artifacts" / "m02-E019-dev",
                   Path(tempfile.gettempdir()) / "smoke"):
            fb.run_root(self.config, ok)
        for bad in (runs, runs / "E019" / "artifacts" / "m02-E019", runs / "E018" / "x-dev",
                    runs / "E019" / "artifacts" / "m01-E019"):
            with self.assertRaises(fb.FormalRunError, msg=bad):
                fb.run_root(self.config, bad)

    def test_a_cell_is_read_back_from_the_records(self):
        cases = (("judge", {"judge": "longmemeval-official", "upstream_run": "r"},
                  {"stage": "judge", "judge": "longmemeval-official", "system_run": "r"}),
                 ("score", {"judge": "longmemeval-official", "system_run": "r",
                            "judge_run": "j"},
                  {"stage": "score", "metric": "official-judge-accuracy", "system_run": "r",
                   "judge_run": "j"}),
                 ("score", {"judge": "blind", "system_run": "r", "judge_run": "j"},
                  {"stage": "score", "metric": "judge-accuracy", "system_run": "r",
                   "judge_run": "j"}),
                 ("system", {"engine_config": "e", "model": {"model_config": "m"},
                             "budget_tokens": None},
                  {"stage": "system", "engine_config": "e", "model_config": "m",
                   "budget_tokens": None}))
        with tempfile.TemporaryDirectory() as tmp:
            for i, (stage, resolved, cell) in enumerate(cases):
                d = Path(tmp) / str(i)
                d.mkdir()
                (d / "run.json").write_text(json.dumps({"stage": stage}))
                (d / "resolved-config.yaml").write_text(yaml.safe_dump(resolved))
                self.assertEqual(fb.cell_of(d), cell)


def write_run(root: Path, name: str, *, stage: str, resolved: dict | None = None,
              formal: bool = True, postrun: dict | None = None, **changes) -> Path:
    bound = load(fb.BOUND_CONFIG)
    run = {"run_id": name, "experiment": "E019", "stage": stage, "status": "completed",
           "code_dirty": False, "upstream": [], "started_at": name,
           "data": [{"benchmark": "longmemeval-s", "split": "held-out",
                     "manifest_sha256": bound["manifest_sha256"]}]}
    run.update(changes)
    path = Path(root) / "E019" / name
    path.mkdir(parents=True)
    (path / "run.json").write_text(json.dumps(run))
    (path / "resolved-config.yaml").write_text(yaml.safe_dump(resolved or {}))
    if formal:
        (path / fb.SIDECAR).write_text("{}")
    if postrun is not None:
        (path / fb.POSTRUN).write_text(json.dumps(postrun))
    return path


class UpstreamChecks(unittest.TestCase):
    def setUp(self):
        self.config = fb.load_accuracy()
        self.histories = fb.population(self.config)

    def ingest(self, root, name, system, reader, **changes):
        engine = self.config["systems"][system]["engine"]
        resolved = {"engine_config": engine, "histories": self.histories,
                    "write_side": stages.write_side(drive.load_engine_config(REPO_ROOT / engine)),
                    "model": {"model_config": self.config["readers"][reader]["model"],
                              "label": "run-model"}}
        resolved.update(changes)
        return write_run(root, name, stage="ingest", resolved=resolved,
                         postrun={"infrastructure_failure": False})

    def test_a_read_sits_on_the_first_registered_ingest_of_its_cell_with_the_277(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad = self.ingest(root, "E019-20261203T000000Z-0001", "grace-slots", "qwen3-8b")
            (bad / fb.POSTRUN).write_text(json.dumps({"infrastructure_failure": True}))
            good = self.ingest(root, "E019-20261203T000001Z-0002", "grace-slots", "qwen3-8b")
            later = self.ingest(root, "E019-20261203T000002Z-0003", "grace-slots", "qwen3-8b")
            for reader in ("qwen3-8b", "qwen3-32b"):
                fb.check_ingest(good, self.config, "grace-slots", reader, smoke=False, root=root,
                                histories=self.histories)
            for run_dir, message in ((bad, "first registered"), (later, "first registered")):
                with self.assertRaisesRegex(fb.FormalRunError, message):
                    fb.check_ingest(run_dir, self.config, "grace-slots", "qwen3-8b",
                                    smoke=False, root=root, histories=self.histories)
            with self.assertRaisesRegex(fb.FormalRunError, "engine config"):
                fb.check_ingest(good, self.config, "grace-append-only", "qwen3-8b",
                                smoke=False, root=root, histories=self.histories)
            few = self.ingest(Path(tmp) / "b", "E019-1", "mem0", "qwen3-8b",
                              histories=self.histories[:5])
            with self.assertRaisesRegex(fb.FormalRunError, "histories"):
                fb.check_ingest(few, self.config, "mem0", "qwen3-8b", smoke=False,
                                root=Path(tmp) / "b", histories=self.histories)
            own = self.ingest(Path(tmp) / "c", "E019-1", "mem0", "qwen3-8b")
            fb.check_ingest(own, self.config, "mem0", "qwen3-8b", smoke=False,
                            root=Path(tmp) / "c", histories=self.histories)
            with self.assertRaisesRegex(fb.FormalRunError, "calls the run's model"):
                fb.check_ingest(own, self.config, "mem0", "qwen3-32b", smoke=False,
                                root=Path(tmp) / "c", histories=self.histories)

    def test_a_shared_ingest_made_no_call_on_the_runs_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = self.ingest(Path(tmp), "E019-1", "grace-slots", "qwen3-8b")
            (run_dir / "calls.jsonl").write_text(json.dumps({"model": "run-model"}) + "\n")
            with self.assertRaisesRegex(fb.FormalRunError, "1 of its calls"):
                fb.check_ingest(run_dir, self.config, "grace-slots", "qwen3-32b", smoke=False,
                                root=Path(tmp), histories=self.histories)

    def test_grace_and_grace_template_read_the_ingest_of_part_a(self):
        with tempfile.TemporaryDirectory() as tmp:
            elsewhere = self.ingest(Path(tmp), "E019-1", "grace-slots", "qwen3-8b")
            for system in ("grace", "grace-template"):
                with self.assertRaisesRegex(fb.FormalRunError, "ingest A-1 of part A"):
                    fb.check_ingest(elsewhere, self.config, system, "qwen3-8b", smoke=False,
                                    root=Path(tmp), histories=self.histories)
            a1 = self.ingest(Path(tmp) / "a", "E019-A1", "grace", "qwen3-8b")
            seen = []

            def checked(ingests, config, histories, root):
                seen.append((list(ingests), config["experiment"], len(histories), root))

            with mock.patch.object(fb, "part_a_run", lambda c: a1.resolve()), \
                    mock.patch.object(part_a, "check_ingest_runs", checked):
                for system in ("grace", "grace-template"):
                    fb.check_ingest(a1, self.config, system, "qwen3-32b", smoke=False,
                                    root=Path(tmp), histories=self.histories)
            self.assertEqual(seen[0], ([a1], "E019", 277, a1.parents[1]))

            def refused(*a):
                raise part_a.FormalRunError("not the first registered run")

            with mock.patch.object(fb, "part_a_run", lambda c: a1.resolve()), \
                    mock.patch.object(part_a, "check_ingest_runs", refused), \
                    self.assertRaisesRegex(fb.FormalRunError, "ingest of part A"):
                fb.check_ingest(a1, self.config, "grace", "qwen3-8b", smoke=False,
                                root=Path(tmp), histories=self.histories)

    def test_judge_and_score_build_on_formal_runs_of_the_277(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            resolved = {"engine_config": "e", "model": {"model_config": "m"},
                        "budget_tokens": 1024, "histories": self.histories}
            run = write_run(root, "E019-1", stage="read", resolved=resolved,
                            postrun={"infrastructure_failure": False})
            fb.check_upstream(run, ("read",), smoke=False, root=root, histories=self.histories)
            for changes in ({"experiment": "E018"}, {"code_dirty": True},
                            {"status": "failed"}):
                other = write_run(Path(tmp) / "x", "E019-2", stage="read", resolved=resolved,
                                  postrun={"infrastructure_failure": False}, **changes)
                with self.assertRaises(fb.FormalRunError, msg=changes):
                    fb.check_upstream(other, ("read",), smoke=False, root=Path(tmp) / "x",
                                      histories=self.histories)
                for p in sorted((Path(tmp) / "x" / "E019").iterdir()):
                    for f in p.iterdir():
                        f.unlink()
                    p.rmdir()
            infra = write_run(Path(tmp) / "y", "E019-3", stage="read", resolved=resolved,
                              postrun={"infrastructure_failure": True})
            with self.assertRaisesRegex(fb.FormalRunError, "first registered"):
                fb.check_upstream(infra, ("read",), smoke=False, root=Path(tmp) / "y",
                                  histories=self.histories)
            entry = {"run_id": "E019-1", "run_json_sha256": rundir.file_sha256(run / "run.json")}
            judged = write_run(root, "E019-4", stage="judge", upstream=[entry],
                               resolved={"judge": "blind", "upstream_run": "E019-1"})
            fb.check_judge_run(judged, run, smoke=False, root=root)
            official = write_run(root, "E019-5", stage="judge", upstream=[entry],
                                 resolved={"judge": "longmemeval-official",
                                           "upstream_run": "E019-1"})
            with self.assertRaisesRegex(fb.FormalRunError, "pre-flight"):
                fb.check_judge_run(official, run, smoke=False, root=root)


class Servers(unittest.TestCase):
    def setUp(self):
        self.config = fb.load_accuracy()

    def endpoints(self, **values):
        args = argparse.Namespace(**{"reader": None, "reader_url": None, "writer_url": None,
                                     "embed_url": None, **values})
        return [(r, u.rsplit(":", 1)[1][:4], w) for r, u, _, w in fb.endpoints(args, self.config)]

    def test_the_endpoints_and_windows_of_each_command(self):
        self.assertEqual(self.endpoints(command="ingest", system="grace-slots"),
                         [("reader", "8252", None), ("writer", "8253", 32768),
                          ("embedding", "8251", None)])
        self.assertEqual(self.endpoints(command="read", system="grace", reader="qwen3-32b"),
                         [("reader", "8253", None), ("embedding", "8251", None)])
        self.assertEqual(self.endpoints(command="run", system="full-history-cached",
                                        reader="gemma-4-31b-it", reader_url="http://h:8257/v1"),
                         [("reader", "8257", 262144)])

    def test_a_server_must_serve_the_name_and_the_window(self):
        replies = {"http://a/v1": [{"id": "google/gemma-4-31B-it", "max_model_len": 262144}],
                   "http://b/v1": [{"id": "google/gemma-4-31B-it", "max_model_len": 131072}],
                   "http://c/v1": [{"id": "other", "max_model_len": 262144}]}

        def served(url):
            if url not in replies:
                raise OSError("refused")
            return replies[url]

        name = "google/gemma-4-31B-it"
        with mock.patch.object(fb, "served_models", served):
            fb.check_servers([("reader", "http://a/v1", name, 262144)])
            for url, message in (("http://b/v1", "max_model_len 131072"),
                                 ("http://c/v1", "serves"), ("http://d/v1", "does not answer")):
                with self.assertRaisesRegex(fb.FormalRunError, message):
                    fb.check_servers([("reader", url, name, 262144)])


class OfficialJudge(unittest.TestCase):
    def setUp(self):
        self.config = fb.load_accuracy()

    def test_the_config_and_its_pinned_templates(self):
        jc, prompts = fb.official_config(self.config)
        self.assertEqual(set(prompts), {"default", "temporal-reasoning", "knowledge-update",
                                        "single-session-preference", "abstention"})
        self.assertEqual(jc["model"]["provider"], "azure-openai")

    def test_only_presence_of_the_credentials_is_tested(self):
        jc, _ = fb.official_config(self.config)
        self.assertEqual(fb.credentials_present(jc, ENV), [])
        self.assertEqual(fb.credentials_present(jc, {}),
                         ["AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_DEPLOYMENT",
                          "AZURE_OPENAI_API_KEY"])

    def test_prices_and_cap_are_finite(self):
        self.assertEqual(fb.parse_prices("0.484,0.121,1.936"), PRICES)
        for bad in ("1,2", "1,-2,3", "nan,1,1", "1,inf,1", "x,1,1"):
            with self.assertRaises(fb.FormalRunError, msg=bad):
                fb.parse_prices(bad)
        self.assertEqual(fb.check_max_usd(10.0), 10.0)
        for bad in (float("nan"), float("inf"), 0.0, -1.0):
            with self.assertRaises(fb.FormalRunError):
                fb.check_max_usd(bad)

    def test_the_expected_model_is_matched_as_azure_reports_it(self):
        jc, _ = fb.official_config(self.config)
        self.assertEqual(fb.expected_model(jc), "gpt-4.1-mini-2025-04-14")
        self.assertTrue(fb.model_matches("gpt-4.1-mini-2025-04-14", fb.expected_model(jc)))
        for other in ("gpt-4.1-mini", "gpt-4o-2024-08-06", None, "gpt-4.1-2025-04-14"):
            self.assertFalse(fb.model_matches(other, fb.expected_model(jc)), other)

    def upstream(self, tmp: Path) -> tuple[Path, dict, dict]:
        run = write_run(tmp, "E019-20261203T000000Z-aaaa", stage="read",
                        resolved={"benchmark": "longmemeval-s", "split": "held-out"},
                        formal=False)
        types = {"h1": ("temporal-reasoning", False), "h2": ("multi-session", False),
                 "h3_abs": ("knowledge-update", True), "h4": ("knowledge-update", False)}
        tasks, gold, predictions = {}, {}, []
        for h, (qtype, abstention) in types.items():
            tasks[f"r-{h}"] = {"read_id": f"r-{h}", "task_id": h, "history_id": h,
                               "version": 1, "kind": "question", "question": f"question {h}"}
            gold[h] = {"task_id": h, "reference": f"reference {h}", "annotation": "98d7416",
                       "labels": {"question_type": qtype, "abstention": abstention}}
            predictions.append({"read_id": f"r-{h}", "task_id": h,
                                "output": "unknown" if h == "h4" else "answer",
                                "prediction": f"response {h}"})
        (run / "predictions.jsonl").write_text("".join(json.dumps(p) + "\n"
                                                       for p in predictions))
        return run, tasks, gold

    @contextlib.contextmanager
    def patched(self, tasks, gold, data):
        with mock.patch.dict(os.environ, ENV), \
                mock.patch.object(judge_stage, "upstream_inputs",
                                  lambda d, a: (tasks, gold, data, "longmemeval-s")), \
                mock.patch("grace.llm.tokens.HFTokenCounter.from_model_config",
                           lambda path: WordCounter()), \
                mock.patch.object(rundir, "code_state", lambda: CodeState("c" * 40, False)):
            yield

    def judge(self, tmp: Path, post, *, cap=1.0):
        run, tasks, gold = self.upstream(tmp)
        data = json.loads((run / "run.json").read_text())["data"]
        with self.patched(tasks, gold, data):
            checked = fb.preflight(self.config, ENV, post)
            (result, guard), _ = quiet(
                fb.run_official_judge, run, self.config, tmp / "root", prices=PRICES,
                cap_usd=cap, price_source="Azure retail page, 2026-12-03", max_usd=10.0,
                spent_before=0.25, command="test", environ=ENV, post=post, checked=checked)
        return run, result, guard, checked

    @staticmethod
    def reply(model="gpt-4.1-mini-2025-04-14", prompt_tokens=300):
        posted = []

        def post(url, payload, headers, timeout):
            posted.append((url, payload, headers))
            m = model(len(posted)) if callable(model) else model
            return dict(completion("Yes.", 2, prompt_tokens=prompt_tokens, cached=0), model=m)

        return post, posted

    def test_one_run_judges_each_answer_with_its_template_and_records_spend(self):
        post, posted = self.reply()
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            run, result, guard, checked = self.judge(tmp, post)
            self.assertEqual(result.status, "completed", result.failure)
            self.assertEqual(checked["server_model"], "gpt-4.1-mini-2025-04-14")
            judgements = judge_stage.read_jsonl(result.run_dir / "judgements.jsonl")
            self.assertEqual([(j["read_id"], j["verdict"], j["judge"]) for j in judgements],
                             [(f"r-{h}", "correct", "longmemeval-official")
                              for h in ("h1", "h2", "h3_abs")])
            texts = [p["messages"][-1]["content"] for _, p, _ in posted[1:]]
            self.assertTrue(any("abstention" in t.lower() or "unanswerable" in t.lower()
                                for t in texts))
            self.assertEqual({p["model"] for _, p, _ in posted}, {"judge-deployment"})
            self.assertEqual({h["api-key"] for _, _, h in posted}, {"not-a-key"})
            resolved = yaml.safe_load((result.run_dir / "resolved-config.yaml").read_text())
            self.assertEqual((resolved["judge"], resolved["annotation"], resolved["cap_usd"],
                              resolved["price_usd_per_mtok"],
                              resolved["preflight"]["server_model"]),
                             ("longmemeval-official", "98d7416", 1.0, PRICES,
                              "gpt-4.1-mini-2025-04-14"))
            self.assertTrue((result.run_dir / fb.PREFLIGHT_FILE).is_file())
            self.assertEqual(len(judge_stage.read_jsonl(result.run_dir / fb.ATTEMPTS_FILE)), 3)
            for path in result.run_dir.rglob("*"):
                if path.is_file():
                    self.assertNotIn("not-a-key", path.read_text(encoding="utf-8"))
            per_call = (300 * 0.484 + 2 * 1.936) / 1e6
            self.assertAlmostEqual(guard.spent, 3 * per_call)
            with mock.patch.object(fb, "spend_roots", lambda c, r: [tmp / "root"]):
                self.assertAlmostEqual(fb.official_spend(self.config, tmp / "root"),
                                       4 * per_call)                # with the pre-flight
            fb.check_official_models(result.run_dir)
            self.assertEqual(fb.cell_of(result.run_dir),
                             {"stage": "judge", "judge": "longmemeval-official",
                              "system_run": run.name})

    def test_another_model_refuses_the_preflight_and_fails_the_run(self):
        post, _ = self.reply(model="gpt-4o-2024-08-06")
        with mock.patch("grace.llm.tokens.HFTokenCounter.from_model_config",
                        lambda path: WordCounter()), mock.patch.dict(os.environ, ENV), \
                self.assertRaisesRegex(fb.FormalRunError, "gpt-4o-2024-08-06"):
            fb.preflight(self.config, ENV, post)
        # the pre-flight passes, a later reply reports another model: the run fails
        post, _ = self.reply(model=lambda n: "gpt-4.1-mini-2025-04-14" if n < 3 else "gpt-4o")
        with tempfile.TemporaryDirectory() as tmp:
            _, result, _, _ = self.judge(Path(tmp), post)
            self.assertEqual(result.status, "failed")
            self.assertIn("gpt-4o", result.failure)
            with self.assertRaisesRegex(fb.FormalRunError, "gpt-4o"):
                fb.check_official_models(result.run_dir)

    def test_the_spend_cap_stops_the_run(self):
        post, _ = self.reply(prompt_tokens=10**6)
        with tempfile.TemporaryDirectory() as tmp:
            _, result, _, _ = self.judge(Path(tmp), post, cap=1.0)
            self.assertEqual(result.status, "failed")
            self.assertIn("spend", result.failure)

    def test_spend_of_a_killed_run_and_of_every_attempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prices = {"input": 1.0, "cached_input": 0.5, "output": 2.0}
            killed = write_run(root, "E019-1", stage="judge", resolved={
                "stage": "judge", "judge": "longmemeval-official",
                "price_usd_per_mtok": prices})
            (killed / "calls.jsonl").write_text("".join(json.dumps(r) + "\n" for r in (
                {"input_tokens": 100, "output_tokens": 2, "status": "failed"},
                {"input_tokens": 100, "output_tokens": 2, "status": "ok"})))
            self.assertAlmostEqual(fb.run_spend(killed), 2 * (100 + 4) / 1e6)
            logged = write_run(root, "E019-2", stage="judge", resolved={
                "stage": "judge", "judge": "longmemeval-official",
                "price_usd_per_mtok": prices, "preflight": {"prompt_tokens": 10,
                                                            "completion_tokens": 1}})
            (logged / "calls.jsonl").write_text(json.dumps({"input_tokens": 90}) + "\n")
            (logged / fb.ATTEMPTS_FILE).write_text("".join(json.dumps(r) + "\n" for r in (
                {"replied": True, "prompt_tokens": 100, "cached_tokens": 40,
                 "completion_tokens": 2},
                {"replied": True, "prompt_tokens": 100, "completion_tokens": 2},  # a retry
                {"replied": False, "error": "timeout"})))
            expected = (10 + 2) + (60 + 40 * 0.5 + 4) + (100 + 4) + 90
            self.assertAlmostEqual(fb.run_spend(logged), expected / 1e6)
            write_run(root, "E019-3", stage="judge", resolved={"stage": "judge",
                                                                "judge": "blind"})
            with mock.patch.object(fb, "spend_roots", lambda c, r: [root]):
                self.assertAlmostEqual(fb.official_spend(self.config, root),
                                       (2 * 104 + expected) / 1e6)
        runs = fb.shared_dir("runs_root").resolve()
        roots = fb.spend_roots(self.config, Path(tempfile.gettempdir()) / "x")
        self.assertIn(runs / "E019" / "artifacts" / "m02-E019", roots)
        self.assertIn(runs / "scratch" / "m02-E019", roots)

    def test_an_interrupted_judge_run_writes_its_records(self):
        post, _ = self.reply()
        calls = {"n": 0}

        def interrupting(url, payload, headers, timeout):
            calls["n"] += 1
            if calls["n"] == 3:
                raise KeyboardInterrupt
            return post(url, payload, headers, timeout)

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            run, tasks, gold = self.upstream(tmp)
            data = json.loads((run / "run.json").read_text())["data"]
            with self.patched(tasks, gold, data):
                checked = fb.preflight(self.config, ENV, post)
                with self.assertRaises(KeyboardInterrupt):
                    quiet(fb.run_official_judge, run, self.config, tmp / "root",
                          prices=PRICES, cap_usd=1.0, price_source="x", max_usd=10.0,
                          spent_before=0.0, command="test", environ=ENV, post=interrupting,
                          checked=checked)
            (judge_dir,) = (tmp / "root" / "E019").iterdir()
            run_json = json.loads((judge_dir / "run.json").read_text())
            self.assertEqual(run_json["status"], "failed")
            self.assertTrue((judge_dir / judge_stage.USAGE_FILE).is_file())
            self.assertGreaterEqual(len(judge_stage.read_jsonl(judge_dir / fb.ATTEMPTS_FILE)),
                                    1)


class ReadSideFailures(unittest.TestCase):
    """D012 reading (32): a read-side call that fails all its transport attempts makes a read or
    system run an infrastructure failure; invalid outputs do not."""

    def run_dir(self, tmp, rows):
        run_dir = Path(tmp) / "E019" / "E019-20261203T000000Z-abcd"
        run_dir.mkdir(parents=True)
        (run_dir / "run.json").write_text(json.dumps({"run_id": run_dir.name,
                                                      "status": "completed"}))
        (run_dir / "resolved-config.yaml").write_text(yaml.safe_dump({"engine": {}}))
        (run_dir / "calls.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        return run_dir

    @staticmethod
    def row(call_type, status, attempt=1, trigger="read"):
        return {"history_id": "h", "read_id": "q", "call_type": call_type, "trigger": trigger,
                "category": {"answer": "A", "plan": "U", "embed": "embedding"}[call_type],
                "model": "m", "attempt": attempt, "status": status}

    def test_read_side_transport_failures(self):
        failed = [self.row("answer", "failed", a) for a in (1, 2, 3)]
        invalid = [self.row("plan", "invalid_output"), self.row("answer", "ok")]
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = self.run_dir(tmp, failed)
            for stage in ("read", "system"):
                counts = fb.postrun_counts(run_dir, stage)
                self.assertTrue(counts["infrastructure_failure"], stage)
                self.assertIn("reading 32", counts["reasons"][-1])
            self.assertFalse(fb.postrun_counts(run_dir, "ingest")["infrastructure_failure"])
            self.assertFalse(fb.formal_locomo.postrun_counts(run_dir)["infrastructure_failure"])
            clean = self.run_dir(Path(tmp) / "b", invalid)
            with contextlib.redirect_stdout(io.StringIO()) as out:
                counts = fb.report_postrun(clean, "read")
            self.assertFalse(counts["infrastructure_failure"])
            self.assertIn("readings (26) and (32): no", out.getvalue())
            self.assertEqual(json.loads((clean / fb.POSTRUN).read_text()), counts)

    def test_a_completed_attempt_without_counts_is_refused(self):
        attempt = {"run_id": "E019-1", "started_at": None, "status": "completed",
                   "failure": None, "stage": "read", "path": "/x",
                   "infrastructure_failure": None}
        with contextlib.redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(fb.FormalRunError, "postrun --run"):
            fb.check_attempts([attempt], "server fault")
        with contextlib.redirect_stdout(io.StringIO()):
            fb.check_attempts([{**attempt, "infrastructure_failure": True}], "server fault")
            fb.check_attempts([{**attempt, "stage": "judge"}], "again")


class Main(unittest.TestCase):
    COMPUTE = ["--compute", "gpu 6, port 8255"]

    def formal(self, tmp, argv, *, dirty=False, problems=()):
        with mock.patch.object(fb, "run_root", lambda *a: Path(tmp)), \
                mock.patch.object(preregistration, "check_repo", lambda: list(problems)), \
                mock.patch.object(fb, "served_models", lambda url: []), \
                mock.patch.object(rundir, "code_state", lambda: CodeState("c" * 40, dirty)):
            return quiet(fb.main, argv)

    def test_what_a_formal_run_refuses_before_anything_is_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(fb.FormalRunError, "uncommitted"):
                self.formal(tmp, ["ingest", "--system", "grace-slots", *self.COMPUTE],
                            dirty=True)
            with self.assertRaisesRegex(fb.FormalRunError, "preregistration check"):
                self.formal(tmp, ["ingest", "--system", "grace-slots", *self.COMPUTE],
                            problems=["x"])
            for argv, message in (
                    (["ingest", "--system", "grace-slots"], "--compute"),
                    (["ingest", "--system", "grace-slots", *self.COMPUTE, "--fake-backend"],
                     "smoke runs"),
                    (["ingest", "--system", "grace-slots", *self.COMPUTE, "--history", "x"],
                     "smoke runs"),
                    (["ingest", "--system", "grace", *self.COMPUTE], "part A"),
                    (["run", "--system", "full-history-cached", "--reader", "qwen3.5-27b",
                      "--budget", "full", *self.COMPUTE], "--reader-url"),
                    (["run", "--system", "rrf", "--reader", "qwen3-8b", "--budget", "full",
                      *self.COMPUTE], "decision 31"),
                    (["read", "--system", "grace", "--reader", "qwen3-8b", "--budget", "1024",
                      "--ingest", tmp, *self.COMPUTE], "part A"),
                    (["ingest", "--system", "grace-slots", *self.COMPUTE], "serves \\[\\]"),
                    (["judge-score", "--run", tmp, "--judge-run", tmp], "not a run directory"),
                    (["official-judge", "--run", tmp, "--price", "1,1,1", "--price-source", "x",
                      "--max-usd", "5"], "not a run directory")):
                with self.assertRaisesRegex(fb.FormalRunError, message, msg=argv):
                    self.formal(tmp, argv)
            copy = Path(tmp) / "accuracy-copy.yaml"
            copy.write_text(fb.CONFIG.read_text())
            with self.assertRaisesRegex(fb.FormalRunError, "committed config"):
                self.formal(tmp, ["ingest", "--system", "grace-slots", *self.COMPUTE,
                                  "--config", str(copy)])
            copy.unlink()
            self.assertEqual(list(Path(tmp).iterdir()), [])
        self.assertIs(rundir.create, ORIGINAL_CREATE)

    def test_the_official_judge_refuses_without_credentials_or_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            bound = load(fb.BOUND_CONFIG)
            hist = fb.population(fb.load_accuracy())
            run = write_run(Path(tmp), "E019-1", stage="read", postrun={
                "infrastructure_failure": False}, resolved={
                "engine_config": "e", "model": {"model_config": "m"}, "budget_tokens": 1,
                "histories": hist}, data=[{"benchmark": "longmemeval-s", "split": "held-out",
                                           "manifest_sha256": bound["manifest_sha256"]}])
            argv = ["official-judge", "--run", str(run), "--price", "1,1,1",
                    "--price-source", "x", "--max-usd", "10"]
            with mock.patch.dict(os.environ, {}, clear=False):
                for key in ENV:
                    os.environ.pop(key, None)
                with self.assertRaisesRegex(fb.FormalRunError, "AZURE_OPENAI_API_KEY"):
                    self.formal(tmp, argv)
            with mock.patch.dict(os.environ, ENV), \
                    mock.patch.object(fb, "official_spend", lambda config, root: 10.0), \
                    self.assertRaisesRegex(fb.FormalRunError, "cap"):
                self.formal(tmp, argv)


if __name__ == "__main__":
    unittest.main()
