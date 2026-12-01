"""T033: the committed held-out generation config of the controlled sequences.

Only the config is parsed; no sequence is generated here.
"""

import unittest
from collections import Counter
from pathlib import Path

import yaml

from grace.eval.datasets.changeseq.build import DatasetConfig
from grace.eval.datasets.changeseq.template_families import load_split

ROOT = Path(__file__).resolve().parents[2]
CONFIGS = ROOT / "configs" / "changeseq"


def load(name: str) -> tuple[dict, DatasetConfig]:
    raw = yaml.safe_load((CONFIGS / name).read_text(encoding="utf-8"))
    return raw, DatasetConfig.from_dict(raw)


class HeldOutConfig(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.config = load("held-out.yaml")
        cls.split = load_split()

    def test_families_are_exactly_the_held_out_families(self):
        families = {cell.family for cell, _ in self.config.cells}
        self.assertEqual(families, set(self.split.held_out))
        self.assertEqual(len(families), 15)
        self.assertTrue(self.config.allow_held_out)

    def test_sizes_follow_the_design(self):
        ids = self.config.sequence_ids()
        self.assertEqual(len(ids), 525)
        self.assertEqual(len({i for i, _ in ids}), 525)
        self.assertEqual(sum(cell.length for _, cell in ids), 105_000)
        per = Counter((cell.family, cell.density) for _, cell in ids)
        for family in self.split.held_out:
            self.assertEqual([per[family, rho] for rho in (10, 1, 3, 30)], [20, 5, 5, 5])

    def test_everything_but_families_sizes_and_seed_equals_the_development_set(self):
        dev_raw, dev = load("dev-model.yaml")
        self.assertEqual(self.raw["renderer"], dev_raw["renderer"])
        self.assertNotEqual(self.config.seed, dev.seed)
        for mine, theirs in zip(self.raw["cells"], dev_raw["cells"], strict=True):
            for key in ("density", "length", "schedules", "primary_schedule"):
                self.assertEqual(mine[key], theirs[key], key)
        variables = {(c.length, c.mention_rate, c.irrelevant_rate, tuple(sorted(c.mix.items())))
                     for c, _ in self.config.cells}
        self.assertEqual(variables, {(c.length, c.mention_rate, c.irrelevant_rate,
                                      tuple(sorted(c.mix.items()))) for c, _ in dev.cells})


if __name__ == "__main__":
    unittest.main()
