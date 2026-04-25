"""Hermes Agent streaming client (OpenAI-compatible API format).

This module provides a drop-in replacement for openclaw_client.stream_response().
It streams text deltas from a Hermes Agent instance that exposes an OpenAI-compatible
chat completions endpoint.

If your Hermes Agent uses a different API, adapt the _get_session() / stream_response()
functions accordingly (or add a new adapter module).
"""

import json
from typing import Generator
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import config

_http_session: requests.Session | None = None


def _get_session() -> requests.Session:
    """Return a requests.Session with retry logic."""
    global _http_session
    if _http_session is None:
        _http_session = requests.Session()
        retry = Retry(
            total=config.HERMES_MAX_RETRIES,
            backoff_factor=0.3,
            status_forcelist=[502, 503, 504],
            allowed_methods=["POST"],
        )
        adapter = HTTPAdapter(max_retries=retry)
        _http_session.mount("http://", adapter)
        _http_session.mount("https://", adapter)
    return _http_session


def stream_response(
    user_text: str,
    history: list[dict] | None = None,
) -> Generator[str, None, None]:
    """Stream a response from Hermes Agent.

    Args:
        user_text: The transcribed user query
        history: Optional conversation history as list of {"role": "...", "content": "..."} dicts

    Yields:
        Text delta strings as they arrive via Server-Sent Events (SSE)

    Raises:
        RuntimeError: If the Hermes endpoint is unreachable or returns an error
    """
    url = f"{config.HERMES_BASE_URL}/v1/chat/completions"

    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
    }
    if config.HERMES_API_TOKEN:
        headers["Authorization"] = f"Bearer {config.HERMES_API_TOKEN}"

    # Build message array: system prompt + history + current user message
    messages = [{"role": "system", "content": config.HERMES_SYSTEM_PROMPT}]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": user_text})

    body = {
        "model": config.HERMES_MODEL,
        "stream": True,
        "messages": messages,
        "max_tokens": 500,          # voice responses should be concise
        "temperature": 0.7,
    }

    print(f"[hermes] POST {url} (stream=true)")

    try:
        resp = _get_session().post(
            url,
            json=body,
            headers=headers,
            stream=True,
            timeout=(config.HERMES_REQUEST_TIMEOUT, config.HERMES_REQUEST_TIMEOUT),
        )
    except (requests.ConnectionError, requests.Timeout) as e:
        raise RuntimeError(
            f"Cannot reach Hermes Agent at {config.HERMES_BASE_URL}: {e}"
        ) from e

    if resp.status_code != 200:
        raise RuntimeError(
            f"Hermes request failed ({resp.status_code}): {resp.text[:300]}"
        )

    # Parse SSE stream — match openclaw_client's behavior
    event_type = None
    buf = ""
    for chunk in resp.iter_content(chunk_size=512, decode_unicode=True):
        if chunk is None:
            continue
        buf += chunk
        while "\n" in buf or "\r" in buf:
            line, _, buf = buf.partition("\n")
            line = line.strip().rstrip("\r")
            if not line:
                event_type = None
                continue
            if line.startswith("event:"):
                event_type = line[len("event:"):].strip()
                continue
            if line.startswith("data:"):
                data_str = line[len("data:"):].strip()
                if not data_str or data_str == "[DONE]":
                    continue
                try:
                    data = json.loads(data_str)
                except json.JSONDecodeError:
                    continue

                # OpenAI SSE format: choices[0].delta.content
                choices = data.get("choices", [])
                if not choices:
                    continue
                delta = choices[0].get("delta", {})
                content = delta.get("content")
                if content:
                    yield content

                # Check for finish_reason to stop early
                if choices[0].get("finish_reason"):
                    break


# ── Convenience: Health check ─────────────────────────────────────────────────

def check_health(timeout: float = 5.0) -> bool:
    """Ping Hermes Agent's health endpoint to verify connectivity."""
    try:
        url = f"{config.HERMES_BASE_URL}/health"
        resp = _get_session().get(url, timeout=timeout)
        return resp.status_code == 200
    except Exception:
        return False
