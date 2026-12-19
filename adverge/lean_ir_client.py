"""Read one checked reading from the local Lean IR service.

The service is optional. A task declares its mapping in
``tasks/<id>/lean_ir_map.json``::

    {"version": 1, "artifacts": {"final/Proof.lean": "Outputs"}}

The mapping is explicit: an artifact without a page is not guessed. If the
service is absent, unreachable, or does not know the page, ``page`` returns
``None`` and the reader keeps the labelled source. It never invents English.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

MAP_NAME = "lean_ir_map.json"
DEFAULT_URL = "http://127.0.0.1:7711"
TIMEOUT = 2.0


def service_url() -> str:
    return (os.environ.get("ADVERGE_LEAN_IR_URL") or DEFAULT_URL).rstrip("/")


def mapping(task_dir: Path | str) -> Dict[str, str]:
    """Artifact-relative-path -> readings page name, when the task wrote one."""
    path = Path(task_dir) / MAP_NAME
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    rows = data.get("artifacts") if isinstance(data, dict) else None
    if not isinstance(rows, dict):
        return {}
    return {str(key): str(value) for key, value in rows.items()
            if isinstance(key, str) and isinstance(value, str) and value}


def page(name: str, *, timeout: float = TIMEOUT) -> Optional[str]:
    """The page text, or None when the service cannot answer honestly."""
    name = str(name or "").strip()
    if not name:
        return None
    url = service_url() + "/page?" + urllib.parse.urlencode({"name": name})
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError, urllib.error.URLError):
        return None
    text = data.get("text") if isinstance(data, dict) else None
    return text if isinstance(text, str) and text.strip() else None


def gloss_for(task_dir: Path | str, artifact_path: str) -> Optional[Dict[str, str]]:
    """A `gloss` row for one artifact, only when the task mapped it."""
    page_name = mapping(task_dir).get(str(artifact_path))
    if not page_name:
        return None
    text = page(page_name)
    if text is None:
        return None
    return {"page": page_name, "text": text}
