"""Vertex AI Gemini client (server-side only, Application Default Credentials, no key files).

Every call returns parsed JSON or raises GeminiUnavailable, so agents can fall back to
deterministic output and the demo never dies on stage.
"""
from __future__ import annotations

import json
import logging
import os
import time

log = logging.getLogger("rakshak.gemini")


class GeminiUnavailable(RuntimeError):
    pass


_client = None
_RETRY_CODES = {429, 500, 502, 503, 504}


def model_name(hard: bool = False) -> str:
    if hard:
        return os.getenv("GEMINI_PRO_MODEL") or model_name()
    # gemini-2.5-flash (named in the HLD) returns 404 on Vertex as of Nov 2026; verified with a test call.
    return os.getenv("GEMINI_MODEL", "gemini-3.5-flash")


def enabled() -> bool:
    return os.getenv("DEMO_MODE", "0") != "1" and bool(os.getenv("GOOGLE_CLOUD_PROJECT"))


def _get_client():
    global _client
    if _client is None:
        from google import genai
        from google.genai import types

        _client = genai.Client(
            vertexai=True,
            project=os.environ["GOOGLE_CLOUD_PROJECT"],
            location=os.getenv("GOOGLE_CLOUD_LOCATION", "global"),
            http_options=types.HttpOptions(timeout=60_000),  # ms; a stalled call must not hang the demo
        )
    return _client


def _check(value, schema: dict, path: str = "$") -> None:
    """Minimal JSON-schema check (type / required / enum / items) so bad model output is rejected, not used."""
    t = schema.get("type")
    py = {"object": dict, "array": list, "string": str, "number": (int, float), "integer": int, "boolean": bool}
    if t and not isinstance(value, py[t]):
        raise ValueError(f"{path}: expected {t}")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{path}: {value!r} not in enum")
    if t == "object":
        for k in schema.get("required", []):
            if k not in value:
                raise ValueError(f"{path}: missing {k}")
        for k, sub in schema.get("properties", {}).items():
            if k in value:
                _check(value[k], sub, f"{path}.{k}")
    if t == "array":
        for i, item in enumerate(value):
            _check(item, schema.get("items", {}), f"{path}[{i}]")


def generate_json(system: str, prompt: str, schema: dict, *, hard: bool = False, temperature: float = 0.2,
                  thinking: str | None = None) -> tuple[dict, dict]:
    """Return (parsed_json, usage). Raises GeminiUnavailable on any failure after retries."""
    if not enabled():
        raise GeminiUnavailable("Gemini disabled (DEMO_MODE=1 or no GOOGLE_CLOUD_PROJECT)")
    from google.genai import errors, types

    model = model_name(hard)
    cfg = types.GenerateContentConfig(
        system_instruction=system,
        response_mime_type="application/json",
        response_json_schema=schema,
        temperature=temperature,
        # Low thinking keeps each agent step to a few seconds; the hard cases get more.
        thinking_config=types.ThinkingConfig(
            thinking_level=thinking or os.getenv("GEMINI_THINKING", "MEDIUM" if hard else "LOW")),
    )
    delays = [2, 5]  # short: this runs live in front of a user
    for attempt in range(len(delays) + 1):
        t0 = time.time()
        try:
            resp = _get_client().models.generate_content(model=model, contents=prompt, config=cfg)
            text = resp.text
            if not text:
                raise GeminiUnavailable("empty or blocked response")
            data = json.loads(text)
            _check(data, schema)
            um = resp.usage_metadata
            usage = {
                "model": model,
                "input_tokens": getattr(um, "prompt_token_count", None),
                "output_tokens": getattr(um, "candidates_token_count", None),
                "ms": int((time.time() - t0) * 1000),
            }
            log.info("gemini_call %s", json.dumps(usage))  # never log prompt/response text (financial data)
            return data, usage
        except errors.APIError as e:
            if getattr(e, "code", None) == 400 and cfg.thinking_config is not None and "think" in str(e).lower():
                cfg.thinking_config = None  # model does not accept thinking levels: retry without
                continue
            if getattr(e, "code", None) in _RETRY_CODES and attempt < len(delays):
                time.sleep(delays[attempt])
                continue
            raise GeminiUnavailable(f"Vertex AI error {getattr(e, 'code', '?')}") from e
        except (json.JSONDecodeError, ValueError) as e:
            if attempt < len(delays):
                continue
            raise GeminiUnavailable(f"invalid JSON from model: {e}") from e
        except GeminiUnavailable:
            raise
        except Exception as e:  # timeouts, network
            if attempt < len(delays):
                time.sleep(delays[attempt])
                continue
            raise GeminiUnavailable(type(e).__name__) from e
    raise GeminiUnavailable("exhausted retries")
