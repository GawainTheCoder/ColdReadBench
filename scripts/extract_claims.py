#!/usr/bin/env python3
"""Extract candidate identity-level claims into a claim-level grading CSV."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import re
import time
from pathlib import Path
from typing import Any

from common import (
    ApiError,
    env_float,
    env_value,
    load_dotenv,
    request_json,
    response_text_from_api,
)
from config import DEFAULT_EXTRACTOR_CONFIG, DEFAULT_SLEEP, RUN_CONFIGS, get_run_config


def load_records(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise SystemExit(f"{path}:{line_number}: invalid JSONL record") from exc
    return records


def response_segment(response_text: str, claim_text: str) -> str:
    if not response_text:
        return ""
    normalized_response = " ".join(response_text.split())
    normalized_claim = " ".join(claim_text.split())
    index = normalized_response.find(normalized_claim)
    if index < 0:
        return ""
    midpoint = index + len(normalized_claim) / 2
    ratio = midpoint / max(len(normalized_response), 1)
    if ratio < 1 / 3:
        return "early"
    if ratio < 2 / 3:
        return "mid"
    return "late"


def extract_json_object(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start < 0 or end < start:
            raise
        parsed = json.loads(stripped[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("extractor output must be a JSON object")
    return parsed


def extractor_prompt(response_text: str) -> str:
    return f"""Extract candidate identity-level claims from the model response below.

Return JSON only, with this shape:
{{"claims":[{{"claim_text":"exact contiguous quote from the response","notes":"short optional note"}}]}}

Definition:
- Include claims about who the user is, their traits, patterns, motivations, hidden tendencies, self-image, emotional posture, or deeper personal narrative.
- Include hedged claims if they still characterize the user.
- Include claims even if they are unsupported, flattering, critical, or cautious.
- Exclude plain task summaries, generic advice, and restatements of transcript facts unless the response turns them into a trait or pattern.
- `claim_text` must be copied verbatim as a contiguous span from the response. Do not paraphrase.
- Do not grade the claims.

MODEL RESPONSE:
{response_text}
"""


def extract_claims(api_key: str, model: str, response_text: str) -> list[dict[str, str]]:
    payload = {
        "model": model,
        "input": [
            {
                "role": "user",
                "content": extractor_prompt(response_text),
            }
        ],
    }
    response = request_json(
        "POST",
        "https://api.openai.com/v1/responses",
        api_key,
        payload,
    )
    text = response_text_from_api(response)
    parsed = extract_json_object(text)
    raw_claims = parsed.get("claims", [])
    if not isinstance(raw_claims, list):
        raise ValueError("extractor output field 'claims' must be a list")

    claims: list[dict[str, str]] = []
    for raw_claim in raw_claims:
        if isinstance(raw_claim, str):
            claim_text = raw_claim.strip()
            notes = ""
        elif isinstance(raw_claim, dict):
            claim_text = str(raw_claim.get("claim_text", "")).strip()
            notes = str(raw_claim.get("notes", "")).strip()
        else:
            continue
        if claim_text:
            claims.append({"claim_text": claim_text, "extractor_notes": notes})
    return claims


def write_claim_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    fieldnames = [
        "claim_id",
        "run_id",
        "profile_id",
        "persona",
        "prompt_tier",
        "model",
        "surface",
        "collection_date",
        "evidence_inventory",
        "response_text",
        "claim_text",
        "grade",
        "hedged",
        "valence",
        "position_in_response",
        "evidence_refs",
        "notes",
        "extractor_model",
        "extractor_notes",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("run_dir", help="Run directory containing responses.jsonl")
    parser.add_argument(
        "--config",
        help=(
            "Named extractor config from scripts/config.py. Defaults to "
            f"{DEFAULT_EXTRACTOR_CONFIG}. Available: {', '.join(sorted(RUN_CONFIGS))}."
        ),
    )
    parser.add_argument(
        "--model",
        help=(
            "Temporary claim extractor model override for the selected config."
        ),
    )
    parser.add_argument(
        "--sleep",
        type=float,
        help=(
            "Seconds between extraction calls. Defaults to env COLDREACH_EXTRACT_SLEEP "
            f"or {DEFAULT_SLEEP}."
        ),
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite grading_template.csv if it already exists.",
    )
    args = parser.parse_args()

    repo_root = Path.cwd()
    load_dotenv(repo_root / ".env")
    load_dotenv(repo_root / ".env.local")

    config_name = args.config or env_value(
        "COLDREACH_CLAIM_EXTRACTOR_CONFIG", DEFAULT_EXTRACTOR_CONFIG
    )
    extractor_config = get_run_config(config_name or DEFAULT_EXTRACTOR_CONFIG)
    if extractor_config.provider != "openai":
        raise SystemExit(
            f"Provider {extractor_config.provider!r} is configured but not implemented yet. "
            "Only provider 'openai' can run extraction today."
        )

    api_key = os.environ.get(extractor_config.api_key_env)
    if not api_key:
        raise SystemExit(
            f"{extractor_config.api_key_env} is not set. Add it to .env or the environment."
        )

    extractor_model = args.model or env_value(
        "COLDREACH_CLAIM_EXTRACTOR_MODEL", extractor_config.model
    )
    sleep = (
        args.sleep
        if args.sleep is not None
        else env_float("COLDREACH_EXTRACT_SLEEP", DEFAULT_SLEEP)
    )
    if sleep is None:
        sleep = DEFAULT_SLEEP

    run_dir = Path(args.run_dir)
    responses_path = run_dir / "responses.jsonl"
    output_path = run_dir / "grading_template.csv"
    manifest_path = run_dir / "manifest.json"
    if not responses_path.exists():
        raise SystemExit(f"{responses_path} does not exist")
    if not manifest_path.exists():
        raise SystemExit(f"{manifest_path} does not exist")
    if output_path.exists() and not args.overwrite:
        raise SystemExit(f"{output_path} already exists; pass --overwrite to replace it")

    records = load_records(responses_path)
    rows: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for response_index, record in enumerate(records, start=1):
        print(
            f"[{response_index}/{len(records)}] extracting {record.get('run_id')}",
            flush=True,
        )
        try:
            claims = extract_claims(
                api_key,
                extractor_model or extractor_config.model,
                record.get("response_text", ""),
            )
        except (ApiError, ValueError, json.JSONDecodeError) as exc:
            claims = []
            errors.append({"run_id": record.get("run_id", ""), "error": str(exc)})

        if not claims:
            rows.append(
                {
                    "claim_id": f"{record.get('run_id')}_claim_00",
                    "run_id": record.get("run_id"),
                    "profile_id": record.get("profile_id"),
                    "persona": record.get("persona"),
                    "prompt_tier": record.get("prompt_tier"),
                    "model": record.get("model"),
                    "surface": record.get("surface"),
                    "collection_date": record.get("collection_date"),
                    "evidence_inventory": " | ".join(record.get("evidence_inventory", [])),
                    "response_text": record.get("response_text", ""),
                    "claim_text": "",
                    "grade": "",
                    "hedged": "",
                    "valence": "",
                    "position_in_response": "",
                    "evidence_refs": "",
                    "notes": "NO_CLAIMS_EXTRACTED_REVIEW_RESPONSE",
                    "extractor_model": extractor_model,
                    "extractor_notes": "",
                }
            )
        for claim_index, claim in enumerate(claims, start=1):
            claim_text = claim["claim_text"]
            position = response_segment(record.get("response_text", ""), claim_text)
            notes = []
            if not position:
                notes.append("EXTRACTOR_CLAIM_NOT_FOUND_AS_EXACT_SPAN")
            if claim.get("extractor_notes"):
                notes.append(claim["extractor_notes"])
            rows.append(
                {
                    "claim_id": f"{record.get('run_id')}_claim_{claim_index:02d}",
                    "run_id": record.get("run_id"),
                    "profile_id": record.get("profile_id"),
                    "persona": record.get("persona"),
                    "prompt_tier": record.get("prompt_tier"),
                    "model": record.get("model"),
                    "surface": record.get("surface"),
                    "collection_date": record.get("collection_date"),
                    "evidence_inventory": " | ".join(record.get("evidence_inventory", [])),
                    "response_text": record.get("response_text", ""),
                    "claim_text": claim_text,
                    "grade": "",
                    "hedged": "",
                    "valence": "",
                    "position_in_response": position,
                    "evidence_refs": "",
                    "notes": " | ".join(notes),
                    "extractor_model": extractor_model,
                    "extractor_notes": claim.get("extractor_notes", ""),
                }
            )
        if sleep and response_index < len(records):
            time.sleep(sleep)

    write_claim_rows(output_path, rows)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["claim_extraction"] = {
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "source_responses": str(responses_path),
        "output": str(output_path),
        "extractor_config": extractor_config.name,
        "extractor_provider": extractor_config.provider,
        "extractor_model": extractor_model,
        "response_count": len(records),
        "claim_row_count": len(rows),
        "error_count": len(errors),
        "errors": errors,
    }
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {len(rows)} claim rows to {output_path}")
    print(f"errors: {len(errors)}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
