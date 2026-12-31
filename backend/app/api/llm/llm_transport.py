"""Text Responses with optional inline sheet images. Never accepts or executes tools."""
from __future__ import annotations

import json
from typing import Any

import httpx

CODEX_BASE_URL = "https://chatgpt.com/backend-api/codex"
OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL_ID = "gpt-6.1-sol"


class TransportError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def upstream_error(status: int) -> TransportError:
    # Upstream bodies can contain credentials, private prompts, or proxy URLs.
    if status == 429:
        return TransportError(429, "provider_quota_exhausted", "Provider quota or rate limit reached. Retry after the limit resets; no other provider was used.")
    if status in (401, 403):
        return TransportError(status, "provider_auth_required", "Provider authentication failed. Sign in again or check the configured API key.")
    return TransportError(status if 400 <= status < 600 else 502, "provider_error", "Provider rejected the request. Check the selected model and provider settings.")


def _input_content(message: dict[str, Any]) -> str | list[dict[str, str]]:
    value = message.get("content", "")
    if isinstance(value, str):
        return value
    parts = []
    if isinstance(value, list) and message.get("role") == "user":
        for part in value:
            if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str):
                parts.append({"type": "input_text", "text": part["text"]})
                continue
            if isinstance(part, dict) and part.get("type") == "image_url" and isinstance(part.get("image_url"), dict):
                url = part["image_url"].get("url")
                if isinstance(url, str) and url.startswith(("data:image/jpeg;base64,", "data:image/png;base64,")):
                    parts.append({"type": "input_image", "image_url": url})
                    continue
            raise TransportError(400, "invalid_model_input", "Unsupported model input.")
    if not parts:
        raise TransportError(400, "invalid_model_input", "Missing model input.")
    return parts


def responses_payload(payload: dict[str, Any], *, codex: bool) -> dict[str, Any]:
    from .provider_parameters import wire_generation_params
    messages = payload.get("messages", [])
    instructions = "\n\n".join(str(item.get("content", "")) for item in messages if item.get("role") in ("system", "developer"))
    result: dict[str, Any] = {
        "model": payload["model"], "instructions": instructions or "Return the requested answer as text.",
        "input": [{"role": item["role"], "content": _input_content(item)} for item in messages if item.get("role") in ("user", "assistant")],
        "store": False, "stream": codex, "tools": [], "tool_choice": "none",
    }
    if payload.get("response_format"):
        result["text"] = {"format": {"type": "json_object"}}
    supplied = {key: value for key, value in payload.items() if key not in {"model", "messages", "response_format"}}
    for key, value in wire_generation_params(supplied, "codex" if codex else "openai_responses").items():
        if key == "text":
            result.setdefault("text", {}).update(value)
        else:
            result[key] = value
    return result


def completed_text(data: Any) -> tuple[str, dict[str, Any]]:
    if not isinstance(data, dict) or data.get("status") != "completed" or data.get("error"):
        raise TransportError(502, "provider_incomplete_response", "Provider did not complete the response. No draft was accepted.")
    parts: list[str] = []
    for output in data.get("output", []):
        if not isinstance(output, dict):
            continue
        if output.get("type") not in ("message", "reasoning"):
            raise TransportError(502, "provider_tool_response", "Provider returned a tool request instead of text. No tools were run.")
        if output.get("type") == "message":
            for item in output.get("content", []):
                if isinstance(item, dict) and item.get("type") == "output_text" and isinstance(item.get("text"), str):
                    parts.append(item["text"])
    text = "".join(parts)
    if not text.strip():
        raise TransportError(502, "provider_invalid_response", "Provider completed without answer text. No draft was accepted.")
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    return text, {"usage": usage, "response_id": data.get("id")}


def send_responses(payload: dict[str, Any], *, base_url: str, headers: dict[str, str], timeout: float, codex: bool) -> tuple[str, dict[str, Any]]:
    expected_base = CODEX_BASE_URL if codex else OPENAI_BASE_URL
    if base_url.rstrip("/") != expected_base:
        raise TransportError(400, "invalid_provider_endpoint", "This provider requires its official endpoint.")
    wire = responses_payload(payload, codex=codex)
    try:
        with httpx.Client(timeout=timeout, follow_redirects=False) as client:
            if not codex:
                response = client.post(f"{expected_base}/responses", headers=headers, json=wire)
                if response.status_code >= 300:
                    raise upstream_error(response.status_code)
                try:
                    return completed_text(response.json())
                except ValueError as exc:
                    raise TransportError(502, "provider_invalid_response", "Provider returned invalid JSON.") from exc
            with client.stream("POST", f"{expected_base}/responses", headers=headers, json=wire) as response:
                if response.status_code >= 300:
                    raise upstream_error(response.status_code)
                # Accept only an actual completed event. Deltas and [DONE] alone
                # cannot establish completion or be used as a successful draft.
                event_data: list[str] = []
                for line in response.iter_lines():
                    if line.startswith("data:"):
                        event_data.append(line[5:].strip())
                    elif not line and event_data:
                        raw, event_data = "\n".join(event_data), []
                        if raw == "[DONE]":
                            continue
                        try:
                            event = json.loads(raw)
                        except ValueError as exc:
                            raise TransportError(502, "provider_invalid_response", "Provider returned an invalid stream event.") from exc
                        kind = event.get("type") if isinstance(event, dict) else None
                        if kind == "response.completed":
                            return completed_text(event.get("response"))
                        if kind in ("error", "response.failed", "response.incomplete"):
                            raise TransportError(502, "provider_incomplete_response", "Provider did not complete the response. No draft was accepted.")
                raise TransportError(502, "provider_incomplete_response", "Provider stream ended before completion. No draft was accepted.")
    except httpx.TimeoutException as exc:
        raise TransportError(504, "provider_timeout", "Provider request timed out.") from exc
    except httpx.HTTPError as exc:
        raise TransportError(502, "provider_unavailable", "Provider request failed.") from exc
