"""Real standard-library HTTP client for a local Ollama daemon.

Absolute path:
    /opt/peerforge

Talks to ``http://<host>:<port>`` with explicit timeouts. Connection
refusals and timeouts yield ``available: False`` dicts; no
completion text is ever fabricated. Model allowlist enforcement rejects
unlisted models before any network use. Empty prompts raise
``ValueError``; oversize prompts are clamped with an explicit note;
malformed JSON responses are reported explicitly.

This module never imports from ``adverge/core`` and uses only the
Python standard library.
"""

from __future__ import annotations

import json
import http.client

from adverge.budget.usage import from_ollama_response, unaccounted
import urllib.error
import urllib.request

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 11434
MAX_PROMPT_CHARS = 8000


def _check_timeout(timeout) -> float:
    try:
        value = float(timeout)
    except (TypeError, ValueError) as exc:
        raise ValueError("timeout must be numeric") from exc
    if value <= 0 or value != value or value in (float("inf"), float("-inf")):
        raise ValueError("timeout must be a positive finite number")
    return value


def _check_allowlist(allowlist) -> tuple:
    if allowlist is None:
        return ()
    if not isinstance(allowlist, (list, tuple)):
        raise ValueError("allowlist must be a list/tuple of model names or None")
    cleaned: list[str] = []
    for entry in allowlist:
        if not isinstance(entry, str) or not entry:
            raise ValueError("allowlist entries must be non-empty strings")
        cleaned.append(entry)
    return tuple(cleaned)


class OllamaClient:
    """Minimal Ollama client over stdlib HTTP with honest availability reporting."""

    def __init__(
        self,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        allowlist: list | tuple | None = None,
    ) -> None:
        if not isinstance(host, str) or not host:
            raise ValueError("host must be a non-empty string")
        try:
            port_int = int(port)
        except (TypeError, ValueError) as exc:
            raise ValueError("port must be an int in 1..65535") from exc
        if port_int < 1 or port_int > 65535:
            raise ValueError("port must be an int in 1..65535")
        self._host = host
        self._port = port_int
        self._allowlist = _check_allowlist(allowlist)

    @property
    def base_url(self) -> str:
        """Base URL for the Ollama daemon."""
        return "http://%s:%d" % (self._host, self._port)

    def _get(self, path: str, timeout: float) -> tuple[int | None, str | None, str | None]:
        url = self.base_url + path
        request = urllib.request.Request(url, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return int(response.status), response.read().decode("utf-8", errors="replace"), None
        except urllib.error.HTTPError as exc:
            try:
                body = exc.read().decode("utf-8", errors="replace")
            except OSError:
                body = ""
            return int(exc.code), body, None
        except (urllib.error.URLError, http.client.HTTPException) as exc:
            return None, None, "connection failed: %s" % getattr(exc, "reason", exc)
        except TimeoutError as exc:
            return None, None, "request timed out: %s" % exc
        except OSError as exc:
            return None, None, "request failed: %s" % exc
        except ValueError as exc:
            return None, None, "request failed: %s" % exc

    def _post(self, path: str, payload: dict, timeout: float) -> tuple[int | None, str | None, str | None]:
        url = self.base_url + path
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return int(response.status), response.read().decode("utf-8", errors="replace"), None
        except urllib.error.HTTPError as exc:
            try:
                text = exc.read().decode("utf-8", errors="replace")
            except OSError:
                text = ""
            return int(exc.code), text, None
        except (urllib.error.URLError, http.client.HTTPException) as exc:
            return None, None, "connection failed: %s" % getattr(exc, "reason", exc)
        except TimeoutError as exc:
            return None, None, "request timed out: %s" % exc
        except OSError as exc:
            return None, None, "request failed: %s" % exc
        except ValueError as exc:
            return None, None, "request failed: %s" % exc

    def list_models(self, timeout: float = 5.0) -> dict:
        """List models known to the daemon; connection failures report absent."""
        limit = _check_timeout(timeout)
        code, text, error = self._get("/api/tags", limit)
        if error is not None:
            return {"available": False, "models": [], "detail": error}
        if code != 200:
            return {"available": False, "models": [], "detail": "daemon returned HTTP %s" % code}
        try:
            data = json.loads(text or "")
        except (json.JSONDecodeError, ValueError) as exc:
            return {"available": False, "models": [], "detail": "malformed JSON response: %s" % exc}
        if not isinstance(data, dict):
            return {"available": False, "models": [], "detail": "malformed response: top-level JSON must be an object"}
        raw = data.get("models", [])
        if not isinstance(raw, list):
            return {"available": False, "models": [], "detail": "malformed response: 'models' must be a list"}
        names: list[str] = []
        for entry in raw:
            if isinstance(entry, dict) and isinstance(entry.get("name"), str) and entry["name"]:
                names.append(entry["name"])
        return {"available": True, "models": sorted(names), "detail": "daemon responded"}

    def _enforce_allowlist(self, model: str) -> dict | None:
        if self._allowlist and model not in self._allowlist:
            return {
                "available": True,
                "model": model,
                "completion": None,
                "detail": "model '%s' refused: not in allowlist %s" % (model, sorted(self._allowlist)),
            }
        return None

    def generate(self, model: str, prompt: str, timeout: float = 30.0) -> dict:
        """Generate one completion; never fabricates text when daemon is absent."""
        if not isinstance(model, str) or not model:
            raise ValueError("model must be a non-empty string")
        if not isinstance(prompt, str):
            raise ValueError("prompt must be a string")
        if not prompt.strip():
            raise ValueError("prompt must not be empty")
        limit = _check_timeout(timeout)
        refusal = self._enforce_allowlist(model)
        if refusal is not None:
            refusal["clamped"] = False
            return refusal
        clamped = False
        note = "full prompt sent"
        effective = prompt
        if len(prompt) > MAX_PROMPT_CHARS:
            effective = prompt[:MAX_PROMPT_CHARS]
            clamped = True
            note = "prompt clamped from %d to %d chars" % (len(prompt), MAX_PROMPT_CHARS)
        code, text, error = self._post("/api/generate", {"model": model, "prompt": effective, "stream": False}, limit)
        if error is not None:
            return {
                "available": False,
                "model": model,
                "completion": None,
                "clamped": clamped,
                "note": note,
                "detail": error,
                "usage": unaccounted("ollama", error).as_dict(),
            }
        if code != 200:
            return {
                "available": True,
                "model": model,
                "completion": None,
                "clamped": clamped,
                "note": note,
                "detail": "daemon returned HTTP %s" % code,
                "usage": unaccounted("ollama", "HTTP %s" % code).as_dict(),
            }
        try:
            data = json.loads(text or "")
        except (json.JSONDecodeError, ValueError) as exc:
            return {
                "available": True,
                "model": model,
                "completion": None,
                "clamped": clamped,
                "note": note,
                "detail": "malformed JSON response: %s" % exc,
                "usage": unaccounted("ollama", "malformed JSON").as_dict(),
            }
        if not isinstance(data, dict) or not isinstance(data.get("response"), str):
            return {
                "available": True,
                "model": model,
                "completion": None,
                "clamped": clamped,
                "note": note,
                "detail": "malformed response: missing string 'response' field",
                "usage": unaccounted("ollama", "missing response field").as_dict(),
            }
        return {
            "available": True,
            "model": model,
            "completion": data["response"],
            "clamped": clamped,
            "note": note,
            "detail": "daemon responded",
            # PART 330 §330.2: the daemon reports prompt_eval_count and
            # eval_count; the client used to drop both.
            "usage": from_ollama_response(data).as_dict(),
        }
