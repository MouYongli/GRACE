"""T033: the files frozen by decision D012 equal the preregistration manifest.

A frozen config, prompt, schema, split or scorer file that changes after the lock fails here
until the change is recorded in docs/research/preregistration/deviations.yaml (D012: a change
after the lock is a disclosed deviation). The manifest itself must equal what the generator
produces from the commit it names, and the protocol must print the same hashes.
"""

import unittest
from pathlib import Path

import yaml

from grace.cli import preregistration as pre

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = ROOT / "docs" / "research" / "preregistration.md"


class FrozenFilesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = pre.load_manifest(ROOT / pre.MANIFEST)

    def test_no_frozen_file_differs_from_the_manifest(self):
        problems = pre.check_repo(ROOT)
        self.assertEqual([str(p) for p in problems], [],
                         "frozen files changed; record a deviation, never edit the manifest")

    def test_manifest_equals_the_generator_output_at_its_commit(self):
        # Never skipped: without the two commits the manifest cannot be tied to the lock. CI
        # fetches the full history (.github/workflows/ci.yml); a shallow clone fails here.
        for key in ("base_sha", "added_rev"):
            try:
                pre.resolve_rev(ROOT, self.manifest[key])
            except pre.ManifestError as exc:
                self.fail(f"commit {self.manifest[key]} ({key}) is not in this clone; fetch the "
                          f"full history (git fetch --unshallow): {exc}")
        rebuilt = pre.build_manifest(ROOT, self.manifest["base_sha"],
                                     added_rev=self.manifest["added_rev"])
        self.assertEqual(pre.dump_manifest(rebuilt),
                         (ROOT / pre.MANIFEST).read_text(encoding="utf-8"))

    def test_manifest_covers_every_file_named_by_the_lock(self):
        paths = {entry["path"] for entry in self.manifest["files"]}
        self.assertEqual(self.manifest["roots"],
                         [root for root, _, _ in (*pre.FROZEN, *pre.ADDED)])
        self.assertEqual({e["path"] for e in self.manifest["files"] if "rev" in e},
                         {path for path, _, _ in pre.ADDED})
        for root, _, _ in (*pre.FROZEN, *pre.ADDED):
            self.assertTrue(any(p == root or p.startswith(root) for p in paths), root)
        for entry in self.manifest["files"]:
            self.assertIn(entry["group"], pre.GROUPS)
            self.assertEqual(len(entry["sha256"]), 64)
        # every prompt and schema the registry pins, and every config an engine config names
        registry = yaml.safe_load((ROOT / "configs/common/prompts.yaml").read_text("utf-8"))
        for name, entry in registry["prompts"].items():
            self.assertTrue(any(p.startswith(f"resources/prompts/{name}/") for p in paths), name)
            if entry["schema"]:
                self.assertIn(f"resources/schemas/{entry['schema']}.json", paths)
        for engine in sorted((ROOT / "configs" / "engines").glob("*.yaml")):
            for token in engine.read_text(encoding="utf-8").split():
                if token.startswith("configs/") and token.endswith(".yaml"):
                    self.assertIn(token, paths, f"{engine.name} names {token}")

    def test_protocol_prints_the_manifest(self):
        text = PROTOCOL.read_text(encoding="utf-8")
        self.assertIn(pre.table(self.manifest), text)
        self.assertIn(self.manifest["base_sha"], text)
        self.assertIn(self.manifest["added_rev"], text)

    def test_plan_and_contracts_are_not_frozen(self):
        paths = {entry["path"] for entry in self.manifest["files"]}
        self.assertFalse({"docs/research/plan.md", "docs/research/contracts.md"} & paths)


if __name__ == "__main__":
    unittest.main()
