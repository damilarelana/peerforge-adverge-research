# adverge/retrieval/urlbuilder.py
from typing import Dict
from urllib.parse import urlencode


def build(base: str, path: str, params: Dict[str, str]) -> str:
    """Sole URL-composition entry point. No other module composes a URL by hand."""
    if not base.startswith(("http://", "https://")):
        raise ValueError(f"base must be http(s): {base!r}")
    if base.endswith("/") and path.startswith("/"):
        path = path[1:]
    elif not base.endswith("/") and not path.startswith("/"):
        path = "/" + path
    if not params:
        return base + path
    return base + path + "?" + urlencode(params, doseq=True)
