"""Sequence audit of the controlled change sequences (task T016; guideline
docs/research/sequence-audit.md).

Usage:

    python -m grace.cli.annotate.sequence sheet [--dataset DIR] [--out CSV] [--record JSON]
    python -m grace.cli.annotate.sequence mismatch LABELS.csv [--sheet CSV] [--json OUT]
    python -m grace.cli.annotate.sequence agreement A.csv B.csv [--sheet CSV] [--json OUT]

`sheet` draws the audit sample from a generated development dataset (default: the T015 run
named by `DEFAULT_DATASET_RUN` under the runs root) and writes the sheet and the sample record.
A held-out dataset is sampled only once the preregistration tag exists
(`splits.preregistration_tag_exists`), and only with explicit `--out` and `--record` paths: two
different new files, neither of them a default path (the development sheet and its sample record)
nor inside a `docs/research/annotations/` directory of any checkout.
`mismatch` reports the mismatch rate per family of one label file and the families the decision
rule flags. `agreement` reports Cohen's kappa and the disagreement rate between two label files.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from grace.config.paths import REPO_ROOT, shared_dir
from grace.eval.analysis.annotation import sequence, sequence_sheet
from grace.eval.datasets.benchmarks.splits import PREREGISTRATION_TAG, preregistration_tag_exists

ANNOTATION_DIR = REPO_ROOT / "docs" / "research" / "annotations" / "sequence-audit"
SHEET = ANNOTATION_DIR / "sheet.csv"
RECORD = ANNOTATION_DIR / "sample.json"
TRACKED_ANNOTATIONS = ("docs", "research", "annotations")
DEFAULT_DATASET_RUN = ("T015", "T015-devmodel-20261125T192037Z")


def _in_annotation_dir(path: Path) -> bool:
    """True when the path lies under a `docs/research/annotations/` directory, of any checkout."""
    parts, n = path.parts, len(TRACKED_ANNOTATIONS)
    return any(parts[i:i + n] == TRACKED_ANNOTATIONS for i in range(len(parts) - n))


def default_dataset() -> Path:
    task, run_id = DEFAULT_DATASET_RUN
    return shared_dir("runs_root") / task / "artifacts" / run_id / "dataset"


def _emit(report: dict, text: str, out: Path | None) -> None:
    print(text)
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {out}")


def main(argv: list[str] | None = None, *, tag_exists=preregistration_tag_exists) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p_sheet = sub.add_parser("sheet", help="draw the sample and write the annotation sheet")
    p_sheet.add_argument("--dataset", type=Path, help="generated dataset directory")
    p_sheet.add_argument("--out", type=Path,
                         help="default: the development sheet (development datasets only)")
    p_sheet.add_argument("--record", type=Path,
                         help="default: the development sample record (development datasets only)")
    p_mis = sub.add_parser("mismatch", help="mismatch rate per family of one label file")
    p_mis.add_argument("labels", type=Path)
    p_mis.add_argument("--sheet", type=Path, default=SHEET)
    p_mis.add_argument("--json", type=Path)
    p_agr = sub.add_parser("agreement", help="Cohen's kappa between two label files")
    p_agr.add_argument("a", type=Path)
    p_agr.add_argument("b", type=Path)
    p_agr.add_argument("--sheet", type=Path, default=SHEET)
    p_agr.add_argument("--json", type=Path)
    args = parser.parse_args(argv)

    if args.command == "sheet":
        dataset = args.dataset or default_dataset()
        out, record_path = args.out or SHEET, args.record or RECORD
        data = sequence_sheet.load_dataset(dataset)
        held_out = sequence_sheet.pool_split(data.sequences) == sequence_sheet.HELD_OUT
        if held_out:
            if not tag_exists():
                parser.error(f"{dataset} is a held-out dataset; it is sampled only after the "
                             f"preregistration tag {PREREGISTRATION_TAG!r} of T033 exists")
            targets = [out.resolve(), record_path.resolve()]
            if set(targets) & {SHEET.resolve(), RECORD.resolve()}:
                parser.error(f"{dataset} is a held-out dataset; pass --out and --record, and "
                             f"not the paths of the development sheet ({SHEET}, {RECORD})")
            if targets[0] == targets[1]:
                parser.error("--out and --record must be two different files")
            for target in targets:
                if target.exists():
                    parser.error(f"{target} exists; a held-out sheet never replaces a file")
                if _in_annotation_dir(target):
                    parser.error(f"{target} lies inside {'/'.join(TRACKED_ANNOTATIONS)}/; a "
                                 "held-out sheet is not written among the tracked annotations")
        rows, record = sequence_sheet.build_sheet(data, held_out_open=held_out)
        record["dataset_run"] = dataset.resolve().parent.name
        sequence_sheet.write_sheet(rows, out)
        sequence_sheet.write_record(record, record_path)
        print(f"wrote {out} and {record_path}: {record['counts']} "
              f"(seed {sequence_sheet.SAMPLE_SEED!r}, manifest {record['manifest_sha256']})")
        return 0
    sheet = sequence.read_sheet(args.sheet)
    if args.command == "mismatch":
        report = sequence.mismatch_report(sequence.read_labels(args.labels, sheet), sheet)
        _emit(report, sequence.render_mismatch(report), args.json)
        return 0
    report = sequence.agreement(sequence.read_labels(args.a, sheet),
                                sequence.read_labels(args.b, sheet), sheet)
    _emit(report, sequence.render_agreement(report), args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
