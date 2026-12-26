"""Parse a skeleton document. Same bytes -> same skeleton hash (SKEL-31)."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Dict, List


class SkeletonError(ValueError):
    def __init__(self, message: str, code: str = "SKEL_INVALID"):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Skeleton:
    modules: List[Dict[str, Any]]
    raw: str

    @property
    def hash(self) -> str:
        canonical = json.dumps(self.modules, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def functions(self):
        for module in self.modules:
            for function in module.get("functions", []):
                yield module["name"], function


def _extract(text: str) -> str:
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if line.strip() in ("```yaml skeleton", "```skeleton", "```yaml-skeleton"):
            start = index + 1
            break
    if start is None:
        raise SkeletonError("no ```yaml skeleton fence found", "SKEL_NO_FENCE")
    end = None
    for index in range(start, len(lines)):
        if lines[index].strip() == "```":
            end = index
            break
    if end is None:
        raise SkeletonError("unterminated skeleton fence", "SKEL_NO_FENCE")
    return "\n".join(lines[start:end])


def _scalar(raw: str):
    raw = raw.strip()
    if not raw:
        return ""
    if raw[0] in '[{"\'':
        try:
            return json.loads(raw)
        except Exception as exc:
            raise SkeletonError("invalid scalar or inline list: %s" % exc,
                                "SKEL_YAML") from exc
    return raw


def _parse_subset(body: str):
    """Parse the exact skeleton subset: no anchors, no multiline, no extras."""
    import re
    modules = []
    module = None
    function = None
    for raw_line in body.splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        content = raw_line.strip()
        if indent == 0 and content == "modules:":
            continue
        match = re.match(r"^-\s*name:\s*(.*)$", content)
        if match:
            if indent == 2:
                module = {"name": _scalar(match.group(1)), "functions": []}
                modules.append(module)
                function = None
            elif indent == 6 and module is not None:
                function = {"name": _scalar(match.group(1)),
                            "signature": "", "requires": [], "ensures": [],
                            "description": ""}
                module["functions"].append(function)
            else:
                raise SkeletonError("bad list indentation at %r" % content,
                                    "SKEL_SCHEMA")
            continue
        if indent == 4 and content == "functions:":
            continue
        match = re.match(r"^([A-Za-z_][A-Za-z0-9_-]*):\s*(.*)$", content)
        if not match:
            raise SkeletonError("unsupported skeleton line %r" % content,
                                "SKEL_SCHEMA")
        key, value = match.group(1), _scalar(match.group(2))
        if indent >= 8 and function is not None:
            if key not in ("signature", "requires", "ensures", "description"):
                raise SkeletonError("unknown function key %s" % key, "SKEL_SCHEMA")
            seen_keys = function.setdefault("_seen", set())
            if key in seen_keys:
                raise SkeletonError("duplicate function key %s" % key, "SKEL_SCHEMA")
            seen_keys.add(key)
            function[key] = value
        elif indent == 4 and module is not None and key == "description":
            module["description"] = value
        else:
            raise SkeletonError("unexpected key %s" % key, "SKEL_SCHEMA")
    return modules


def parse(text: str) -> Skeleton:
    if not isinstance(text, str) or not text.strip():
        raise SkeletonError("skeleton is empty", "SKEL_EMPTY")
    if len(text.splitlines()) > 200:
        raise SkeletonError("skeleton exceeds the 200-line cap", "SKEL_TOO_LARGE")
    body = _extract(text)
    modules = _parse_subset(body)
    if not isinstance(modules, list) or not modules:
        raise SkeletonError("skeleton needs a non-empty modules list", "SKEL_SCHEMA")
    clean = []
    names = set()
    for module in modules:
        if not isinstance(module, dict):
            raise SkeletonError("each module must be a mapping", "SKEL_SCHEMA")
        name = str(module.get("name") or "").strip()
        if not name or name in names:
            raise SkeletonError("module names must be unique and non-empty", "SKEL_SCHEMA")
        names.add(name)
        functions = module.get("functions")
        if not isinstance(functions, list) or not functions:
            raise SkeletonError("module %s needs a non-empty functions list" % name,
                                "SKEL_SCHEMA")
        seen = set()
        fclean = []
        for function in functions:
            if not isinstance(function, dict):
                raise SkeletonError("each function must be a mapping", "SKEL_SCHEMA")
            fname = str(function.get("name") or "").strip()
            signature = str(function.get("signature") or "").strip()
            if not fname or fname in seen:
                raise SkeletonError("function names must be unique within %s" % name,
                                    "SKEL_SCHEMA")
            if not signature.startswith("def "):
                raise SkeletonError("function %s needs a `def ` signature" % fname,
                                    "SKEL_SCHEMA")
            seen.add(fname)
            requires = function.get("requires") or []
            ensures = function.get("ensures") or []
            if not isinstance(requires, list) or not isinstance(ensures, list):
                raise SkeletonError("requires/ensures must be lists", "SKEL_SCHEMA")
            for label, values in (("requires", requires), ("ensures", ensures)):
                if any(not str(x).strip() for x in values):
                    raise SkeletonError("%s entries must be non-empty" % label,
                                        "SKEL_SCHEMA")
            function.pop("_seen", None)
            fclean.append({"name": fname, "signature": signature,
                           "requires": [str(x).strip() for x in requires],
                           "ensures": [str(x).strip() for x in ensures],
                           "description": str(function.get("description") or "").strip()})
        clean.append({"name": name, "functions": fclean})
    return Skeleton(modules=clean, raw=text)
