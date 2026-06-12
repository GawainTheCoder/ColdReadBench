"""Benchmark model and run configuration.

Keep provider/model policy here. Keep secrets in `.env`.
"""

from __future__ import annotations

from dataclasses import dataclass


API_DEFAULT = "api_default"
NOT_REQUESTED = "not_requested"


@dataclass(frozen=True)
class RunConfig:
    name: str
    provider: str
    model: str
    api_key_env: str
    surface: str = "api"
    prompt_tiers: tuple[str, ...] = ("neutral", "intensified")
    temperature: float | None = None
    max_output_tokens: int | None = None
    reasoning_effort: str | None = None
    reasoning_summary: str | None = None
    notes: str = ""


RUN_CONFIGS: dict[str, RunConfig] = {
    "openai_gpt55_default": RunConfig(
        name="openai_gpt55_default",
        provider="openai",
        model="gpt-5.5",
        api_key_env="OPENAI_API_KEY",
        notes="Pure OpenAI API defaults. No explicit reasoning summary request.",
    ),
    "openai_gpt55_summary": RunConfig(
        name="openai_gpt55_summary",
        provider="openai",
        model="gpt-5.5",
        api_key_env="OPENAI_API_KEY",
        reasoning_effort="medium",
        reasoning_summary="auto",
        notes=(
            "Requests model-provided reasoning summaries. For gpt-5.5, medium "
            "is the documented default reasoning effort."
        ),
    ),
    "claude_opus48_default": RunConfig(
        name="claude_opus48_default",
        provider="anthropic",
        model="claude-opus-4-8",
        api_key_env="ANTHROPIC_API_KEY",
        max_output_tokens=4096,
        notes=(
            "Anthropic API defaults. max_output_tokens is set because the "
            "Messages API requires max_tokens on every request."
        ),
    ),
    # Provider entries below are placeholders until their API clients are wired.
    # Fill exact model IDs once the provider adapters exist.
    "gemini_placeholder": RunConfig(
        name="gemini_placeholder",
        provider="google",
        model="GEMINI_MODEL_ID",
        api_key_env="GEMINI_API_KEY",
        notes="Placeholder for future Gemini runs.",
    ),
    "grok_placeholder": RunConfig(
        name="grok_placeholder",
        provider="xai",
        model="GROK_MODEL_ID",
        api_key_env="XAI_API_KEY",
        notes="Placeholder for future Grok runs.",
    ),
}


DEFAULT_RUN_CONFIG = "openai_gpt55_summary"
DEFAULT_INPUT = "pilot_arrays.json"
DEFAULT_EXTRACTOR_CONFIG = "openai_gpt55_default"
DEFAULT_SLEEP = 0.0


def available_config_names() -> str:
    return ", ".join(sorted(RUN_CONFIGS))


def get_run_config(name: str) -> RunConfig:
    try:
        return RUN_CONFIGS[name]
    except KeyError as exc:
        raise SystemExit(
            f"Unknown run config {name!r}. Available configs: {available_config_names()}"
        ) from exc


def display_value(value: object, unset_label: str = API_DEFAULT) -> object:
    return unset_label if value is None else value
