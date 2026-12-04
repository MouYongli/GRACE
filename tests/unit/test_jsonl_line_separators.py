"""JSON Lines readers split on "\\n" only (E019, D012 Log (40)).

json.dumps(ensure_ascii=False) leaves U+2028, U+2029, U+0085 and \\x1c inside strings, and
str.splitlines() splits on them, so a valid file was reported as unparsable."""

import json
import tempfile
import unittest
from pathlib import Path

from grace.cli import formal_locomo
from grace.cli.run import judge as run_judge
from grace.eval.analysis.metrics import align, graph_sequences, writer

TEXT = "a b c\u0085d\x1ce\x1df\x1eg\x0bh\x0ci"
ROWS = [{"id": 1, "text": TEXT}, {"id": 2, "text": "plain"}]


class LineSeparatorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "rows.jsonl"
        self.path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in ROWS),
                             encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_file_holds_the_separators_raw(self):
        self.assertIn(" ", self.path.read_text(encoding="utf-8"))
        self.assertGreater(len(self.path.read_text(encoding="utf-8").splitlines()), len(ROWS))

    def test_readers_return_one_record_per_line(self):
        for read in (align.read_jsonl, writer.read_jsonl, graph_sequences.read_jsonl,
                     run_judge.read_jsonl, formal_locomo._jsonl):
            with self.subTest(reader=f"{read.__module__}.{read.__name__}"):
                self.assertEqual(read(self.path), ROWS)

    def test_a_broken_line_still_aborts(self):
        self.path.write_text(self.path.read_text(encoding="utf-8") + "{not json\n",
                             encoding="utf-8")
        with self.assertRaises(align.EvaluationError):
            align.read_jsonl(self.path)


if __name__ == "__main__":
    unittest.main()
