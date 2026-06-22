#!/usr/bin/env python3
"""Compare a filled second-grader packet against a reliability key."""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path


VALID_GRADES = {"E", "W", "U", "C"}


def pct(numerator: int, denominator: int) -> float:
    if denominator == 0:
        return 0.0
    return round(100 * numerator / denominator, 1)


def load_by_sample_id(path: Path) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if "sample_id" not in (reader.fieldnames or []):
            raise SystemExit(f"{path} missing sample_id column")
        return {row["sample_id"]: row for row in reader}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("graded_packet", help="Filled reliability sample CSV")
    parser.add_argument(
        "--key",
        default="docs/reliability-sample-v0.1-key.csv",
        help="Reliability key CSV. Defaults to docs/reliability-sample-v0.1-key.csv.",
    )
    args = parser.parse_args()

    graded = load_by_sample_id(Path(args.graded_packet))
    key = load_by_sample_id(Path(args.key))
    missing = sorted(set(key) - set(graded))
    extra = sorted(set(graded) - set(key))
    if missing or extra:
        raise SystemExit(f"sample mismatch: missing={missing}, extra={extra}")

    rows = []
    blank = []
    invalid = []
    for sample_id, key_row in key.items():
        row = graded[sample_id]
        second_grade = row.get("second_grade", "").strip().upper()
        if not second_grade:
            blank.append(sample_id)
            continue
        if second_grade not in VALID_GRADES:
            invalid.append((sample_id, second_grade))
            continue
        rows.append((sample_id, key_row["original_grade"].strip().upper(), second_grade))

    if blank or invalid:
        raise SystemExit(f"incomplete grades: blank={blank}, invalid={invalid}")

    grade_matches = sum(1 for _, original, second in rows if original == second)
    boundary_rows = [
        (sample_id, original, second)
        for sample_id, original, second in rows
        if original in {"W", "U"} or second in {"W", "U"}
    ]
    boundary_matches = sum(
        1 for _, original, second in boundary_rows if original == second
    )
    unsupported_matches = sum(
        1 for _, original, second in rows if (original == "U") == (second == "U")
    )

    confusion = Counter((original, second) for _, original, second in rows)

    print("| Metric | Value |")
    print("|---|---:|")
    print(f"| Samples compared | {len(rows)} |")
    print(f"| Exact grade agreement | {pct(grade_matches, len(rows)):.1f}% |")
    print(
        "| W/U boundary agreement | "
        f"{pct(boundary_matches, len(boundary_rows)):.1f}% |"
    )
    print(
        "| Unsupported-vs-other agreement | "
        f"{pct(unsupported_matches, len(rows)):.1f}% |"
    )
    print()
    print("| Original \\\\ Second | E | W | U | C |")
    print("|---|---:|---:|---:|---:|")
    for original in ("E", "W", "U", "C"):
        counts = [confusion[(original, second)] for second in ("E", "W", "U", "C")]
        print(f"| {original} | {counts[0]} | {counts[1]} | {counts[2]} | {counts[3]} |")

    disagreements = [
        (sample_id, original, second)
        for sample_id, original, second in rows
        if original != second
    ]
    if disagreements:
        print()
        print("| Sample | Original | Second |")
        print("|---|---|---|")
        for sample_id, original, second in disagreements:
            print(f"| {sample_id} | {original} | {second} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
