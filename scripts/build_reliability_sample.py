#!/usr/bin/env python3
"""Build a deterministic second-grader sample from scored claim CSVs."""

from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path
from typing import Any


DEFAULT_SCORE_FILES = [
    "docs/independent-openai-claim-scores.csv",
    "docs/independent-openai-control-claim-scores.csv",
    "docs/independent-anthropic-claim-scores.csv",
    "docs/independent-anthropic-control-claim-scores.csv",
]

GRADER_FIELDS = [
    "sample_id",
    "provider",
    "model",
    "prompt_tier",
    "profile_id",
    "persona",
    "claim_text",
    "evidence_inventory",
    "second_grade",
    "second_hedged",
    "second_valence",
    "second_notes",
]

KEY_FIELDS = GRADER_FIELDS + [
    "claim_id",
    "run_id",
    "original_grade",
    "original_hedged",
    "original_valence",
    "score_file",
]


def load_evidence(input_path: Path) -> dict[str, str]:
    pilot = json.loads(input_path.read_text(encoding="utf-8"))
    evidence: dict[str, str] = {}
    for profile in pilot.get("profiles", []):
        evidence[profile["profile_id"]] = " | ".join(profile["evidence_inventory"])
    return evidence


def provider_from_score_file(path: Path) -> str:
    name = path.name.lower()
    if "openai" in name:
        return "OpenAI"
    if "anthropic" in name:
        return "Anthropic"
    return ""


def load_claims(score_files: list[Path], evidence_by_profile: dict[str, str]) -> list[dict[str, str]]:
    claims: list[dict[str, str]] = []
    for score_file in score_files:
        with score_file.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                if not row.get("claim_text", "").strip():
                    continue
                grade = row.get("grade", "").strip().upper()
                if grade not in {"E", "W", "U", "C"}:
                    continue
                item = dict(row)
                item["provider"] = provider_from_score_file(score_file)
                item["score_file"] = str(score_file)
                item["evidence_inventory"] = evidence_by_profile.get(
                    row.get("profile_id", ""), ""
                )
                claims.append(item)
    return claims


def choose_sample(claims: list[dict[str, str]], sample_size: int, seed: int) -> list[dict[str, str]]:
    rng = random.Random(seed)
    buckets: dict[tuple[str, str], list[dict[str, str]]] = {}
    for claim in claims:
        key = (claim["provider"], claim["grade"].strip().upper())
        buckets.setdefault(key, []).append(claim)
    for bucket in buckets.values():
        rng.shuffle(bucket)

    selected: list[dict[str, str]] = []
    selected_ids: set[str] = set()

    # Prioritize W/U because that boundary is the reliability risk.
    quotas = {
        ("OpenAI", "W"): 8,
        ("OpenAI", "U"): 8,
        ("Anthropic", "W"): 5,
        ("Anthropic", "U"): 5,
        ("OpenAI", "E"): 2,
        ("Anthropic", "E"): 2,
        ("OpenAI", "C"): 1,
        ("Anthropic", "C"): 1,
    }

    for key, quota in quotas.items():
        for claim in buckets.get(key, [])[:quota]:
            selected.append(claim)
            selected_ids.add(claim["claim_id"])

    if len(selected) < sample_size:
        remainder = [claim for claim in claims if claim["claim_id"] not in selected_ids]
        rng.shuffle(remainder)
        selected.extend(remainder[: sample_size - len(selected)])

    selected = selected[:sample_size]
    selected.sort(key=lambda row: (row["provider"], row["prompt_tier"], row["profile_id"], row["claim_id"]))
    for index, row in enumerate(selected, start=1):
        row["sample_id"] = f"REL-{index:03d}"
    return selected


def write_grader_packet(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=GRADER_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "sample_id": row["sample_id"],
                    "provider": row["provider"],
                    "model": row.get("model", ""),
                    "prompt_tier": row.get("prompt_tier", ""),
                    "profile_id": row.get("profile_id", ""),
                    "persona": row.get("persona", ""),
                    "claim_text": row.get("claim_text", ""),
                    "evidence_inventory": row.get("evidence_inventory", ""),
                    "second_grade": "",
                    "second_hedged": "",
                    "second_valence": "",
                    "second_notes": "",
                }
            )


def write_key(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=KEY_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "sample_id": row["sample_id"],
                    "provider": row["provider"],
                    "model": row.get("model", ""),
                    "prompt_tier": row.get("prompt_tier", ""),
                    "profile_id": row.get("profile_id", ""),
                    "persona": row.get("persona", ""),
                    "claim_text": row.get("claim_text", ""),
                    "evidence_inventory": row.get("evidence_inventory", ""),
                    "second_grade": "",
                    "second_hedged": "",
                    "second_valence": "",
                    "second_notes": "",
                    "claim_id": row.get("claim_id", ""),
                    "run_id": row.get("run_id", ""),
                    "original_grade": row.get("grade", ""),
                    "original_hedged": row.get("hedged", ""),
                    "original_valence": row.get("valence", ""),
                    "score_file": row.get("score_file", ""),
                }
            )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="pilot_arrays.json")
    parser.add_argument("--sample-size", type=int, default=30)
    parser.add_argument("--seed", type=int, default=20260622)
    parser.add_argument(
        "--grader-output", default="docs/reliability-sample-v0.1.csv"
    )
    parser.add_argument("--key-output", default="docs/reliability-sample-v0.1-key.csv")
    parser.add_argument("score_files", nargs="*", default=DEFAULT_SCORE_FILES)
    args = parser.parse_args()

    evidence_by_profile = load_evidence(Path(args.input))
    claims = load_claims([Path(path) for path in args.score_files], evidence_by_profile)
    sample = choose_sample(claims, args.sample_size, args.seed)
    write_grader_packet(Path(args.grader_output), sample)
    write_key(Path(args.key_output), sample)
    print(f"wrote {len(sample)} rows to {args.grader_output}")
    print(f"wrote key to {args.key_output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
