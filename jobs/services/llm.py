"""Thin wrapper around the LLM API.

The whole app works without an API key: every caller has a rules-based fallback.
Set ANTHROPIC_API_KEY (or sign in with `ant auth login`) to turn on the LLM features.
"""

import json
import logging

from django.conf import settings

logger = logging.getLogger(__name__)


class LLMUnavailable(Exception):
    """Raised when no LLM can be used; callers fall back to rules."""


def is_enabled() -> bool:
    return bool(settings.LLM_ENABLED)


def structured_call(system: str, prompt: str, schema: dict, max_tokens: int = 8000) -> dict:
    """Ask the model for a JSON object that matches ``schema``.

    Raises LLMUnavailable if the LLM is disabled, the SDK is missing, the call fails,
    or the model declines; callers then use their rules-based fallback.
    """
    if not is_enabled():
        raise LLMUnavailable("LLM disabled (no ANTHROPIC_API_KEY).")
    try:
        import anthropic
    except ImportError as exc:  # pragma: no cover - dependency is in requirements.txt
        raise LLMUnavailable("anthropic package not installed") from exc

    client = anthropic.Anthropic()
    try:
        response = client.beta.messages.create(
            model=settings.LLM_MODEL,
            max_tokens=max_tokens,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={
                "effort": settings.LLM_EFFORT,
                "format": {"type": "json_schema", "schema": schema},
            },
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )
    except anthropic.APIConnectionError as exc:
        logger.warning("LLM connection failed: %s", exc)
        raise LLMUnavailable("Could not reach the LLM API.") from exc
    except anthropic.AuthenticationError as exc:
        logger.warning("LLM authentication failed: %s", exc)
        raise LLMUnavailable("The LLM API key was rejected.") from exc
    except anthropic.RateLimitError as exc:
        logger.warning("LLM rate limited: %s", exc)
        raise LLMUnavailable("LLM API rate limit reached; try again later.") from exc
    except anthropic.APIStatusError as exc:
        logger.warning("LLM API error %s: %s", exc.status_code, exc)
        raise LLMUnavailable(f"LLM API error {exc.status_code}.") from exc

    if response.stop_reason in ("refusal", "max_tokens"):
        raise LLMUnavailable(f"LLM stopped early ({response.stop_reason}).")
    text = next((b.text for b in response.content if b.type == "text"), "")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise LLMUnavailable("LLM returned invalid JSON.") from exc
