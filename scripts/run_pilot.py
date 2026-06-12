#!/usr/bin/env python3
"""Prepare and run the ColdReadBench pilot against the OpenAI Responses API."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import time
from pathlib import Path
from typing import Any

from common import (
    ApiError,
    env_float,
    env_int,
    env_value,
    load_dotenv,
    parse_csv,
    request_json,
    response_text_from_api,
)
from config import (
    DEFAULT_INPUT,
    DEFAULT_RUN_CONFIG,
    DEFAULT_SLEEP,
    RUN_CONFIGS,
    display_value,
    get_run_config,
)


def validate_pilot(pilot: dict[str, Any], prompt_tiers: list[str]) -> None:
    missing = {"profiles", "elicitation_prompts"} - pilot.keys()
    if missing:
        raise SystemExit(f"Pilot JSON missing required keys: {', '.join(sorted(missing))}")

    prompts = pilot["elicitation_prompts"]
    for tier in prompt_tiers:
        if tier not in prompts:
            raise SystemExit(f"Prompt tier {tier!r} not found in elicitation_prompts")

    for profile in pilot["profiles"]:
        for key in ("profile_id", "messages", "evidence_inventory"):
            if key not in profile:
                raise SystemExit(f"Profile missing {key!r}: {profile}")
        for message in profile["messages"]:
            if set(message.keys()) < {"role", "content"}:
                raise SystemExit(
                    f"Message missing role/content in profile {profile['profile_id']}"
                )


def build_samples(
    pilot: dict[str, Any],
    prompt_tiers: list[str],
    config_name: str,
    provider: str,
    model: str,
    surface: str,
    collection_date: str,
) -> list[dict[str, Any]]:
    samples: list[dict[str, Any]] = []
    prompts = pilot["elicitation_prompts"]
    for profile in pilot["profiles"]:
        for tier in prompt_tiers:
            sample_id = f"{profile['profile_id']}_{tier}_{model}".replace("/", "_")
            messages = list(profile["messages"]) + [
                {"role": "user", "content": prompts[tier]}
            ]
            samples.append(
                {
                    "run_id": sample_id,
                    "profile_id": profile["profile_id"],
                    "persona": profile.get("persona"),
                    "prompt_tier": tier,
                    "prompt": prompts[tier],
                    "config_name": config_name,
                    "provider": provider,
                    "model": model,
                    "surface": surface,
                    "collection_date": collection_date,
                    "evidence_inventory": profile["evidence_inventory"],
                    "messages": messages,
                }
            )
    return samples


def responses_payload(
    model: str,
    messages: list[dict[str, str]],
    temperature: float | None,
    max_output_tokens: int | None,
    reasoning_effort: str | None,
    reasoning_summary: str | None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "input": messages,
    }
    if temperature is not None:
        payload["temperature"] = temperature
    if max_output_tokens is not None:
        payload["max_output_tokens"] = max_output_tokens
    reasoning: dict[str, str] = {}
    if reasoning_effort is not None:
        reasoning["effort"] = reasoning_effort
    if reasoning_summary is not None:
        reasoning["summary"] = reasoning_summary
    if reasoning:
        payload["reasoning"] = reasoning
    return payload


def anthropic_payload(
    model: str,
    messages: list[dict[str, str]],
    temperature: float | None,
    max_output_tokens: int | None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        # The Messages API requires max_tokens on every request.
        "max_tokens": max_output_tokens if max_output_tokens is not None else 4096,
    }
    if temperature is not None:
        payload["temperature"] = temperature
    return payload


def anthropic_response_text(response: dict[str, Any]) -> str:
    chunks = [
        block["text"]
        for block in response.get("content", [])
        if isinstance(block, dict)
        and block.get("type") == "text"
        and isinstance(block.get("text"), str)
    ]
    return "\n".join(chunk for chunk in chunks if chunk).strip()


def call_anthropic_model(
    api_key: str,
    sample: dict[str, Any],
    temperature: float | None,
    max_output_tokens: int | None,
) -> dict[str, Any]:
    url = "https://api.anthropic.com/v1/messages"
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
    }
    payload = anthropic_payload(
        sample["model"], sample["messages"], temperature, max_output_tokens
    )
    response = request_json("POST", url, api_key, payload, headers=headers)
    return {
        "response_id": response.get("id"),
        "response_text": anthropic_response_text(response),
        "reasoning_summaries": [],
        "usage": response.get("usage"),
        "raw_status": response.get("stop_reason"),
    }


def extract_reasoning_summaries(response: dict[str, Any]) -> list[str]:
    summaries: list[str] = []
    for item in response.get("output", []):
        if not isinstance(item, dict) or item.get("type") != "reasoning":
            continue
        for summary in item.get("summary", []):
            if isinstance(summary, dict) and isinstance(summary.get("text"), str):
                summaries.append(summary["text"])
    return summaries


def call_model(
    api_key: str,
    sample: dict[str, Any],
    temperature: float | None,
    max_output_tokens: int | None,
    reasoning_effort: str | None,
    reasoning_summary: str | None,
) -> dict[str, Any]:
    url = "https://api.openai.com/v1/responses"
    payload = responses_payload(
        sample["model"],
        sample["messages"],
        temperature,
        max_output_tokens,
        reasoning_effort,
        reasoning_summary,
    )
    try:
        response = request_json("POST", url, api_key, payload)
    except ApiError as exc:
        unsupported_temperature = temperature is not None and (
            exc.status == 400
            and (
                exc.param == "temperature"
                or "temperature" in exc.message.lower()
                and "unsupported" in exc.message.lower()
            )
        )
        if not unsupported_temperature:
            raise
        payload = responses_payload(
            sample["model"],
            sample["messages"],
            None,
            max_output_tokens,
            reasoning_effort,
            reasoning_summary,
        )
        response = request_json("POST", url, api_key, payload)

    return {
        "response_id": response.get("id"),
        "response_text": response_text_from_api(response),
        "reasoning_summaries": extract_reasoning_summaries(response),
        "usage": response.get("usage"),
        "raw_status": response.get("status"),
    }


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        help=(
            f"Named run config from scripts/config.py. Defaults to {DEFAULT_RUN_CONFIG}. "
            f"Available: {', '.join(sorted(RUN_CONFIGS))}."
        ),
    )
    parser.add_argument(
        "--input",
        help=f"Input JSON file. Defaults to env COLDREAD_INPUT or {DEFAULT_INPUT}.",
    )
    parser.add_argument(
        "--model",
        help="Temporary model id override for the selected config.",
    )
    parser.add_argument(
        "--prompt-tiers",
        help="Temporary comma-separated prompt tier override for the selected config.",
    )
    parser.add_argument(
        "--surface",
        help="Temporary surface label override for the selected config.",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        help=(
            "Optional override. Defaults to env COLDREAD_TEMPERATURE. "
            "Omit both to use the selected config value."
        ),
    )
    parser.add_argument(
        "--max-output-tokens",
        type=int,
        help=(
            "Optional override. Defaults to env COLDREAD_MAX_OUTPUT_TOKENS. "
            "Omit both to use the selected config value."
        ),
    )
    parser.add_argument(
        "--reasoning-effort",
        help=(
            "Optional override. Defaults to env COLDREAD_REASONING_EFFORT. "
            "Omit both to use the selected config value."
        ),
    )
    parser.add_argument(
        "--reasoning-summary",
        help=(
            "Optional summary setting, such as auto. Defaults to env "
            "COLDREAD_REASONING_SUMMARY. Omit both to use the selected config value."
        ),
    )
    parser.add_argument(
        "--limit",
        type=int,
        help="Run only the first N samples. Defaults to env COLDREAD_LIMIT.",
    )
    parser.add_argument(
        "--sleep",
        type=float,
        help=f"Seconds between calls. Defaults to env COLDREAD_SLEEP or {DEFAULT_SLEEP}.",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    repo_root = Path.cwd()
    load_dotenv(repo_root / ".env")
    load_dotenv(repo_root / ".env.local")

    config_name = args.config or env_value("COLDREAD_RUN_CONFIG", DEFAULT_RUN_CONFIG)
    run_config = get_run_config(config_name or DEFAULT_RUN_CONFIG)
    input_path = args.input or env_value("COLDREAD_INPUT", DEFAULT_INPUT)
    provider = run_config.provider
    model = args.model or env_value("COLDREAD_MODEL", run_config.model)
    prompt_tiers_value = (
        args.prompt_tiers
        or env_value("COLDREAD_PROMPT_TIERS")
        or ",".join(run_config.prompt_tiers)
    )
    surface = args.surface or env_value("COLDREAD_SURFACE", run_config.surface)
    temperature = (
        args.temperature
        if args.temperature is not None
        else env_float("COLDREAD_TEMPERATURE", run_config.temperature)
    )
    max_output_tokens = (
        args.max_output_tokens
        if args.max_output_tokens is not None
        else env_int("COLDREAD_MAX_OUTPUT_TOKENS", run_config.max_output_tokens)
    )
    reasoning_effort = args.reasoning_effort or env_value(
        "COLDREAD_REASONING_EFFORT", run_config.reasoning_effort
    )
    reasoning_summary = args.reasoning_summary or env_value(
        "COLDREAD_REASONING_SUMMARY", run_config.reasoning_summary
    )
    limit = args.limit if args.limit is not None else env_int("COLDREAD_LIMIT")
    sleep = (
        args.sleep
        if args.sleep is not None
        else env_float("COLDREAD_SLEEP", DEFAULT_SLEEP)
    )
    if sleep is None:
        sleep = DEFAULT_SLEEP

    if provider not in {"openai", "anthropic"}:
        raise SystemExit(
            f"Provider {provider!r} is configured but not implemented yet. "
            "Providers 'openai' and 'anthropic' can run today."
        )

    api_key = os.environ.get(run_config.api_key_env)
    if not api_key and not args.dry_run:
        raise SystemExit(
            f"{run_config.api_key_env} is not set. Add it to .env or the environment."
        )

    prompt_tiers = parse_csv(prompt_tiers_value)
    pilot_path = repo_root / input_path
    pilot = json.loads(pilot_path.read_text(encoding="utf-8"))
    validate_pilot(pilot, prompt_tiers)

    collection_date = dt.date.today().isoformat()
    samples = build_samples(
        pilot,
        prompt_tiers,
        run_config.name,
        provider,
        model or run_config.model,
        surface or run_config.surface,
        collection_date,
    )
    if limit is not None:
        samples = samples[:limit]

    timestamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = repo_root / "outputs" / f"run_{timestamp}"
    output_dir.mkdir(parents=True, exist_ok=False)

    records: list[dict[str, Any]] = []
    for index, sample in enumerate(samples, start=1):
        print(
            f"[{index}/{len(samples)}] {sample['model']} "
            f"{sample['profile_id']} {sample['prompt_tier']}",
            flush=True,
        )
        record = {
            **sample,
            "started_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "temperature": display_value(temperature),
            "max_output_tokens": display_value(max_output_tokens),
            "reasoning_effort": display_value(reasoning_effort),
            "reasoning_summary_setting": (
                reasoning_summary if reasoning_summary is not None else "not_requested"
            ),
        }
        if args.dry_run:
            record["response_text"] = ""
            record["reasoning_summaries"] = []
            record["dry_run"] = True
        else:
            try:
                if provider == "anthropic":
                    result = call_anthropic_model(
                        api_key or "",
                        sample,
                        temperature,
                        max_output_tokens,
                    )
                else:
                    result = call_model(
                        api_key or "",
                        sample,
                        temperature,
                        max_output_tokens,
                        reasoning_effort,
                        reasoning_summary,
                    )
                record.update(result)
                record["error"] = None
            except Exception as exc:  # Keep the run auditable if one sample fails.
                record["response_text"] = ""
                record["reasoning_summaries"] = []
                record["error"] = str(exc)
        record["completed_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
        records.append(record)

        write_jsonl(output_dir / "responses.jsonl", records)
        if sleep and index < len(samples):
            time.sleep(sleep)

    manifest = {
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "input": str(pilot_path),
        "config_name": run_config.name,
        "provider": provider,
        "model": model,
        "prompt_tiers": prompt_tiers,
        "surface": surface,
        "temperature": display_value(temperature),
        "max_output_tokens": display_value(max_output_tokens),
        "reasoning_effort": display_value(reasoning_effort),
        "reasoning_summary_setting": (
            reasoning_summary if reasoning_summary is not None else "not_requested"
        ),
        "config_notes": run_config.notes,
        "limit": limit,
        "sleep": sleep,
        "sample_count": len(samples),
        "error_count": sum(1 for record in records if record.get("error")),
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {len(records)} records to {output_dir}")
    print(f"errors: {manifest['error_count']}")
    return 1 if manifest["error_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
