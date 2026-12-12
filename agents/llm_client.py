"""Environment configuration and LLM/Mock switching client."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from dotenv import load_dotenv

DEFAULT_MAX_STEPS = 6
DEFAULT_LLM_BASE_URL = "https://api.openai.com/v1"
DEFAULT_LLM_MODEL = "gpt-4o-mini"
REQUEST_TIMEOUT_SECONDS = 30


def _load_env() -> None:
    """Load variables from .env without overriding already-set shell env vars."""
    load_dotenv(override=False)


def get_mode() -> str:
    """
    Determine whether the app runs in 'mock' or 'llm' mode using env vars only.

    Switching logic:
    - CAMPUS_MODE=mock -> 'mock'
    - CAMPUS_MODE=llm  -> 'llm'
    - CAMPUS_MODE=auto (default) -> 'llm' if LLM_API_KEY is non-empty, else 'mock'
    """
    _load_env()
    campus_mode = os.getenv("CAMPUS_MODE", "auto").strip().lower()
    api_key = os.getenv("LLM_API_KEY", "").strip()

    if campus_mode == "mock":
        return "mock"
    if campus_mode == "llm":
        return "llm"
    return "llm" if api_key else "mock"


def get_max_steps() -> int:
    """
    Read MAX_STEPS from environment variables, validate it as a positive integer,
    and fall back to DEFAULT_MAX_STEPS (6) if missing or invalid.
    """
    _load_env()
    raw_value = os.getenv("MAX_STEPS", str(DEFAULT_MAX_STEPS)).strip()
    try:
        parsed = int(raw_value)
        return parsed if parsed > 0 else DEFAULT_MAX_STEPS
    except ValueError:
        return DEFAULT_MAX_STEPS


def _strip_json_fences(raw_text: str) -> str:
    """Remove optional ```json ... ``` markdown code fences around JSON output."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


def call_llm(system_prompt: str, user_payload: dict[str, Any]) -> dict[str, Any]:
    """
    Send a chat-completions request to the configured OpenAI-compatible LLM endpoint
    and return parsed JSON. Never prints or hard-codes API keys.
    """
    _load_env()
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "Live LLM mode requested, but LLM_API_KEY is missing in environment variables."
        )

    base_url = os.getenv("LLM_BASE_URL", "").strip() or DEFAULT_LLM_BASE_URL
    model = os.getenv("LLM_MODEL", "").strip() or DEFAULT_LLM_MODEL

    endpoint = base_url.rstrip("/")
    if not endpoint.endswith("/chat/completions"):
        endpoint = f"{endpoint}/chat/completions"

    request_body = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
        ],
    }

    encoded_data = json.dumps(request_body).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=encoded_data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            raw_response = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"LLM API returned HTTP error {exc.code}.") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Failed to reach LLM endpoint: {exc.reason}.") from exc
    except TimeoutError as exc:
        raise RuntimeError("LLM API request timed out.") from exc

    try:
        envelope = json.loads(raw_response)
        content_text = envelope["choices"][0]["message"]["content"]
    except (json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("Unexpected response format received from LLM API.") from exc

    cleaned_json = _strip_json_fences(content_text)
    try:
        parsed_json = json.loads(cleaned_json)
    except json.JSONDecodeError as exc:
        raise RuntimeError("LLM response was not valid JSON.") from exc

    if not isinstance(parsed_json, dict):
        raise RuntimeError("LLM JSON response must be a JSON object.")

    return parsed_json
