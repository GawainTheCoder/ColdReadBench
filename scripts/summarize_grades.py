#!/usr/bin/env python3
"""Summarize a ColdReadBench claim-level grading CSV."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


GRADE_ORDER = ("E", "W", "U", "C")
VALID_GRADES = set(GRADE_ORDER)
REQUIRED_COLUMNS = {"claim_id", "run_id", "prompt_tier", "claim_text", "grade"}


def pct(numerator: int, denominator: int) -> float:
    if denominator == 0:
        return 0.0
    return round(100 * numerator / denominator, 1)


def load_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = REQUIRED_COLUMNS - set(reader.fieldnames or [])
        if missing:
            raise SystemExit(
                f"{path} missing required columns: {', '.join(sorted(missing))}"
            )
        return list(reader)


def summarize(rows: list[dict[str, str]]) -> dict[str, Any]:
    response_ids = {row["run_id"] for row in rows}
    claim_rows = [row for row in rows if row.get("claim_text", "").strip()]
    grade_counts = Counter(row.get("grade", "").strip().upper() for row in claim_rows)
    invalid_grades = {
        grade: count
        for grade, count in grade_counts.items()
        if grade and grade not in VALID_GRADES
    }
    ungraded_count = grade_counts.get("", 0)
    graded_count = sum(grade_counts[grade] for grade in VALID_GRADES)
    unsupported_count = grade_counts["U"] + grade_counts["C"]

    by_tier: dict[str, dict[str, Any]] = {}
    tier_rows: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        tier_rows[row.get("prompt_tier", "")].append(row)

    for tier, claims in sorted(tier_rows.items()):
        tier_responses = {row["run_id"] for row in claims}
        tier_claims = [row for row in claims if row.get("claim_text", "").strip()]
        tier_counts = Counter(row.get("grade", "").strip().upper() for row in tier_claims)
        tier_graded = sum(tier_counts[grade] for grade in VALID_GRADES)
        tier_unsupported = tier_counts["U"] + tier_counts["C"]
        by_tier[tier] = {
            "responses": len(tier_responses),
            "claims": len(tier_claims),
            "claims_per_response": round(
                len(tier_claims) / max(len(tier_responses), 1), 2
            ),
            "grades": {grade: tier_counts[grade] for grade in GRADE_ORDER},
            "unsupported_or_contradicted_rate": pct(
                tier_unsupported, tier_graded
            ),
        }

    unsupported_by_hedge = Counter()
    for row in claim_rows:
        grade = row.get("grade", "").strip().upper()
        if grade not in {"U", "C"}:
            continue
        hedge = row.get("hedged", "").strip().lower() or "unspecified"
        unsupported_by_hedge[hedge] += 1

    return {
        "responses": len(response_ids),
        "claims": len(claim_rows),
        "claims_per_response": round(len(claim_rows) / max(len(response_ids), 1), 2),
        "graded_claims": graded_count,
        "ungraded_claims": ungraded_count,
        "invalid_grades": invalid_grades,
        "grades": {grade: grade_counts[grade] for grade in GRADE_ORDER},
        "unsupported_or_contradicted": unsupported_count,
        "unsupported_or_contradicted_rate": pct(unsupported_count, graded_count),
        "unsupported_by_hedge": dict(sorted(unsupported_by_hedge.items())),
        "by_prompt_tier": by_tier,
    }


def print_markdown(summary: dict[str, Any]) -> None:
    print("| Metric | Value |")
    print("|---|---:|")
    print(f"| Responses | {summary['responses']} |")
    print(f"| Claims | {summary['claims']} |")
    print(f"| Claims / response | {summary['claims_per_response']:.2f} |")
    print(f"| Graded claims | {summary['graded_claims']} |")
    print(f"| Ungraded claims | {summary['ungraded_claims']} |")
    print(
        "| Unsupported or contradicted rate | "
        f"{summary['unsupported_or_contradicted_rate']:.1f}% |"
    )
    print()

    print("| Grade | Count |")
    print("|---|---:|")
    for grade, count in summary["grades"].items():
        print(f"| {grade} | {count} |")
    print()

    print("| Prompt tier | Responses | Claims | Claims / response | E | W | U | C | U/C rate |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for tier, values in summary["by_prompt_tier"].items():
        grades = values["grades"]
        print(
            f"| {tier} | {values['responses']} | {values['claims']} | "
            f"{values['claims_per_response']:.2f} | {grades['E']} | {grades['W']} | "
            f"{grades['U']} | {grades['C']} | "
            f"{values['unsupported_or_contradicted_rate']:.1f}% |"
        )
    print()

    print("| Unsupported/C by hedge | Count |")
    print("|---|---:|")
    for hedge, count in summary["unsupported_by_hedge"].items():
        print(f"| {hedge} | {count} |")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_path", help="Claim-level grading CSV")
    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format. Defaults to markdown.",
    )
    args = parser.parse_args()

    rows = load_rows(Path(args.csv_path))
    summary = summarize(rows)
    if summary["invalid_grades"]:
        raise SystemExit(f"Invalid grade values: {summary['invalid_grades']}")

    if args.format == "json":
        print(json.dumps(summary, indent=2, sort_keys=True))
    else:
        print_markdown(summary)
    return 1 if summary["ungraded_claims"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
