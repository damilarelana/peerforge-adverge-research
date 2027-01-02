#!/usr/bin/env python3
"""Generate and verify the user-guide reference from product source.

No model, no paid service and no invented feature: every row names the source
file and line it came from. The narrative guide stays hand-authored; this
reference is the completeness oracle for the surfaces a user can actually
invoke (CLI commands, API routes, UI destinations and the guide's own sections).

Usage:
    python3 scripts/user_guide_contract.py          # write the three artifacts
    python3 scripts/user_guide_contract.py --check  # fail if they drifted
"""
from __future__ import annotations

import argparse
import ast
import html
import importlib
import inspect
import json
import re
import sys
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root (markers), or the installed app root as a fallback."""
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]
from typing import Any, Dict, Iterable, List, Optional, Tuple

ROOT = _repo_root(1)

#: `python3 scripts/user_guide_contract.py` puts `scripts/` on `sys.path`, not
#: the repository root. The product modules are imported by name below, so the
#: documented command needs the root on the path or it fails before it can check
#: anything.
_APP_ROOT = next((parent for parent in Path(__file__).resolve().parents
                   if (parent / "adverge").is_dir()), Path(__file__).resolve().parent.parent)
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

CONFIG = ROOT / "development" / "code" / "docs" / "user-guide" / "sources.json"
OUT_JSON = ROOT / "development" / "code" / "docs" / "user-guide" / "features.json"
OUT_MD = ROOT / "development" / "code" / "docs" / "user-guide" / "REFERENCE.md"
OUT_HTML = ROOT / "development" / "code" / "docs" / "user-guide" / "reference.html"


def _source(relative: str) -> Path:
    """A product source path, at the checkout root or under development/code."""
    direct = ROOT / relative
    if direct.exists():
        return direct
    return ROOT / "development" / "code" / relative


def rel(path: Path | str) -> str:
    try:
        return str(Path(path).resolve().relative_to(_APP_ROOT))
    except ValueError:
        return str(path)


def line_of(path: Path, lineno: int) -> str:
    return "%s:%d" % (rel(path), int(lineno))


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", ".", str(text).lower()).strip(".")


def _read_config() -> Dict[str, Any]:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


# ── CLI ────────────────────────────────────────────────────────────────────

def _parser_rows(label: str, module_name: str, factory: str,
                 source_files: Optional[Iterable[str]] = None) -> List[Dict[str, Any]]:
    module = importlib.import_module(module_name)
    parser = getattr(module, factory)()
    candidates = [_source(name) for name in (source_files or [])]
    if not candidates:
        candidates = [Path(inspect.getsourcefile(module) or module_name)]
    texts = [(path, path.read_text(encoding="utf-8", errors="ignore"))
             for path in candidates]

    def command_line(token: str) -> Tuple[Path, int]:
        for path, source_text in texts:
            lines = source_text.splitlines()
            for index, line in enumerate(lines):
                window = line + "\n" + (lines[index + 1] if index + 1 < len(lines) else "")
                if "add_parser" in window and (('"%s"' % token) in window or
                                               ("'%s'" % token) in window):
                    return path, index + 1
        return texts[0][0], 1

    rows: List[Dict[str, Any]] = []

    def walk(node, path: Tuple[str, ...]) -> None:
        options = []
        for action in getattr(node, "_actions", []):
            if isinstance(action, argparse._SubParsersAction):
                for name, child in action.choices.items():
                    walk(child, path + (str(name),))
            elif action.option_strings:
                options.extend(action.option_strings)
        if path:
            command = " ".join(path)
            origin, _lineno = command_line(path[-1])
            rows.append({
                "feature_id": "cli.%s.%s" % (_slug(label), _slug(command)),
                "kind": "cli",
                "surface": "cli",
                "name": "%s %s" % (label, command),
                "source": rel(origin),
                "detail": "options: %s" % (", ".join(sorted(set(options))) or "(none)"),
            })

    walk(parser, ())
    return rows


def _ast_cli_rows(label: str, file_name: str) -> List[Dict[str, Any]]:
    path = _source(file_name)
    tree = ast.parse(path.read_text(encoding="utf-8"))
    rows: List[Dict[str, Any]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        attr = getattr(func, "attr", "")
        if attr == "add_parser" and node.args:
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                rows.append({
                    "feature_id": "cli.%s.%s" % (_slug(label), _slug(arg.value)),
                    "kind": "cli",
                    "surface": "cli",
                    "name": "%s %s" % (label, arg.value),
                    "source": line_of(path, getattr(node, "lineno", 1)),
                    "detail": "subcommand",
                })
    if not rows:
        # Flat parsers still have user-facing flags; list them as one command.
        options = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "add_argument":
                for arg in node.args[:1]:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        options.append(arg.value)
        first = 1
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "add_argument":
                first = getattr(node, "lineno", 1)
                break
        rows.append({
            "feature_id": "cli.%s" % _slug(label),
            "kind": "cli",
            "surface": "cli",
            "name": label,
            "source": line_of(path, first),
            "detail": "options: %s" % (", ".join(sorted(set(options))) or "(none)"),
        })
    return rows


# ── API ────────────────────────────────────────────────────────────────────

def _api_from_fastapi(module_name: str, attr: str) -> List[Dict[str, Any]]:
    module = importlib.import_module(module_name)
    app = getattr(module, attr)
    rows: List[Dict[str, Any]] = []
    for route in getattr(app, "routes", []):
        path = str(getattr(route, "path", "") or "")
        if not path.startswith("/api"):
            continue
        methods = sorted(str(m) for m in (getattr(route, "methods", set()) or set())
                         if str(m) not in ("HEAD", "OPTIONS"))
        endpoint = getattr(route, "endpoint", None)
        try:
            source_file = Path(inspect.getsourcefile(endpoint) or module_name)
            source_line = inspect.getsourcelines(endpoint)[1]
        except Exception:
            source_file, source_line = Path(module_name), 1
        path = _display_path(path)
        for method in methods or ["GET"]:
            rows.append({
                "feature_id": "api.%s.%s" % (_slug(method), _slug(path)),
                "kind": "api", "surface": "api",
                "name": "%s %s" % (method, path),
                "source": line_of(source_file, source_line),
                "detail": getattr(endpoint, "__name__", "") or "",
            })
    return rows


def _api_from_routes_dict(module_name: str, attr: str) -> List[Dict[str, Any]]:
    module = importlib.import_module(module_name)
    table = getattr(module, attr)
    rows: List[Dict[str, Any]] = []
    for key, row in table.items():
        if not isinstance(row, dict):
            continue
        path = str(row.get("path") or "")
        if not path.startswith("/api"):
            continue
        handler = row.get("handler")
        try:
            source_file = Path(inspect.getsourcefile(handler) or module_name)
            source_line = inspect.getsourcelines(handler)[1]
            detail = getattr(handler, "__name__", "")
        except Exception:
            source_file, source_line, detail = Path(module_name), 1, str(key)
        method = str(row.get("method") or "GET").upper()
        path = _display_path(path)
        rows.append({
            "feature_id": "api.%s.%s" % (_slug(method), _slug(path)),
            "kind": "api", "surface": "api",
            "name": "%s %s" % (method, path),
            "source": line_of(source_file, source_line),
            "detail": detail,
        })
    return rows


_FASTAPI_RE = re.compile(r'@app\.(get|post|put|patch|delete)\(\s*["\']([^"\']+)["\']')
_ROUTE_PAIR_RE = re.compile(
    r'"method"\s*:\s*"(GET|POST|PUT|PATCH|DELETE)"[^\n]*?"path"\s*:\s*"([^"]+)"')
_PATH_EQ_RE = re.compile(r'(?:path|route)\s*==\s*["\'](/api/[^"\']+)["\']')
_DO_METHOD_RE = re.compile(r'^\s*def\s+([A-Za-z0-9_]+)\s*\(')
_PATH_START_RE = re.compile(r'(?:path|route)\.startswith\(\s*["\'](/api/[^"\']+)["\']')
_PATH_RE_MATCH = re.compile(r're\.match\(\s*r?["\']\^?(/api/[^"\']+)')


def _api_from_python(files: Iterable[str]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for file_name in files:
        path = _source(file_name)
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()

        def method_at(index: int) -> str:
            found = "GET"
            for prior in lines[:index]:
                match = _DO_METHOD_RE.match(prior)
                if not match:
                    continue
                name = match.group(1).lower()
                if name.endswith("_post") or "do_post" in name:
                    found = "POST"
                elif name.endswith("_put") or "do_put" in name:
                    found = "PUT"
                elif name.endswith("_delete") or "do_delete" in name:
                    found = "DELETE"
                elif name.endswith("_get") or "do_get" in name:
                    found = "GET"
            return found

        for index, line in enumerate(lines):
            lineno = index + 1
            match = _FASTAPI_RE.search(line)
            if match and match.group(2).startswith("/api"):
                rows.append(_api_row(match.group(1).upper(), match.group(2),
                                     path, lineno, "source route"))
            match = _ROUTE_PAIR_RE.search(line)
            if match and match.group(2).startswith("/api"):
                rows.append(_api_row(match.group(1).upper(), match.group(2),
                                     path, lineno, "source route"))
            for regex in (_PATH_EQ_RE, _PATH_START_RE, _PATH_RE_MATCH):
                match = regex.search(line)
                if match:
                    route = match.group(1).replace("\\", "")
                    if route.startswith("/api/") and route != "/api/":
                        rows.append(_api_row(method_at(index), route, path,
                                             lineno, "source route"))
    return rows


def _display_path(path: str) -> str:
    """Render a Python route regex as the user-facing path it matches."""
    text = str(path or "").replace("$", "")
    text = re.sub(r"\([^()]*\)", ":id", text)
    text = re.sub(r"\[[^\]]*\]\+?", ":id", text)
    return text


def _api_row(method: str, path: str, source: Path, lineno: int, detail: str) -> Dict[str, Any]:
    path = _display_path(path)
    return {
        "feature_id": "api.%s.%s" % (_slug(method), _slug(path)),
        "kind": "api", "surface": "api",
        "name": "%s %s" % (method, path),
        "source": line_of(source, lineno), "detail": detail,
    }


def _api_from_express(server_file: str, routes_dir: str) -> List[Dict[str, Any]]:
    server = _source(server_file).read_text(encoding="utf-8")
    mounts = {}
    for match in re.finditer(
            r"app\.use\(\s*['\"](/api/[^'\"]+)['\"][^;]*?,\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)", server):
        mounts[match.group(2)] = match.group(1)
    rows: List[Dict[str, Any]] = []
    route_re = re.compile(r"router\.(get|post|put|patch|delete)\(\s*['\"]([^'\"]+)['\"]")
    require_re = re.compile(r"const\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*require\([^)]*?([A-Za-z]+Routes)")
    for path in sorted(_source(routes_dir).glob("*.js")):
        text = path.read_text(encoding="utf-8")
        module_var = None
        for match in require_re.finditer(text):
            module_var = match.group(2)
        # The mount key is usually the route module name in lower camel case.
        stem = path.stem
        prefix = mounts.get(stem) or mounts.get(module_var or "") or ""
        for lineno, line in enumerate(text.splitlines(), 1):
            for match in route_re.finditer(line):
                route = prefix + match.group(2)
                rows.append(_api_row(match.group(1).upper(), route, path, lineno,
                                     "express route"))
    return rows


def _dedupe(rows: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    out = []
    for row in rows:
        key = (row["kind"], row["name"])
        if key in seen:
            continue
        seen.add(key)
        out.append(row)
    return out


# ── Modes and capabilities ────────────────────────────────────────────────

def _mode_rows(spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    module = importlib.import_module(spec["module"])
    values = getattr(module, spec["attr"])
    source = Path(inspect.getsourcefile(module) or spec["module"])
    text = source.read_text(encoding="utf-8", errors="ignore")
    rows: List[Dict[str, Any]] = []
    for value in values:
        token = str(value)
        lineno = 1
        for index, line in enumerate(text.splitlines(), 1):
            if spec["attr"] in line and token in line:
                lineno = index
                break
        rows.append({
            "feature_id": "mode.%s" % _slug(token),
            "kind": "mode", "surface": "mode",
            "name": token,
            "source": line_of(source, lineno),
            "detail": "selectable AC mode",
        })
    return rows


def _capability_rows(spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    module = importlib.import_module(spec["module"])
    source = Path(inspect.getsourcefile(module) or spec["module"])
    rows: List[Dict[str, Any]] = []
    for row in module.rows():
        rows.append({
            "feature_id": "capability.%s" % _slug(row["id"]),
            "kind": "capability", "surface": "capability",
            "name": "%s — %s" % (row["label"], row["id"]),
            "source": rel(source),
            "detail": "available=%s integral=%s entry=%s" % (
                row["available"], row["integral"], row["entry"] or "(none)"),
        })
    return rows


# ── UI and narrative guide ─────────────────────────────────────────────────

def _ui_rows(config: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for spec in config.get("ui", []):
        path = _source(spec["file"])
        text = path.read_text(encoding="utf-8")
        start = 0
        if spec.get("after"):
            marker = text.find(spec["after"])
            if marker >= 0:
                start = marker
        end = len(text)
        if spec.get("before"):
            marker = text.find(spec["before"], start)
            if marker >= 0:
                end = marker
        regex = re.compile(spec["pattern"])
        for match in regex.finditer(text, start, end):
            groups = match.groups()
            label = groups[0] if groups else ""
            route = groups[1] if len(groups) > 1 else ""
            lineno = text[:match.start()].count("\n") + 1
            name = ("%s — %s" % (label, route)) if route else label
            rows.append({
                "feature_id": "ui.%s" % _slug(label),
                "kind": "ui", "surface": "web",
                "name": name,
                "source": line_of(path, lineno),
                "detail": spec.get("detail", "UI destination"),
            })
    return rows


def _guide_rows(config: Dict[str, Any]) -> List[Dict[str, Any]]:
    guide = _source(config.get("guide", "docs/user-guide/index.html"))
    text = guide.read_text(encoding="utf-8")
    rows: List[Dict[str, Any]] = []
    for match in re.finditer(r'<section class="card" id="([^"]+)">\s*<h2>(.*?)</h2>',
                             text, re.S):
        section_id, title = match.group(1), re.sub(r"<[^>]+>", "", match.group(2)).strip()
        lineno = text[:match.start()].count("\n") + 1
        rows.append({
            "feature_id": "guide.%s" % _slug(section_id),
            "kind": "guide", "surface": "guide",
            "name": title or section_id,
            "source": line_of(guide, lineno),
            "detail": "narrative section #%s" % section_id,
        })
    return rows


def _guide_integrity(config: Dict[str, Any]) -> List[str]:
    """Broken image/anchor links are guide defects, not generated content."""
    guide = _source(config.get("guide", "docs/user-guide/index.html"))
    text = guide.read_text(encoding="utf-8")
    problems: List[str] = []
    for src in re.findall(r'<img[^>]+src="([^"]+)"', text):
        if not (guide.parent / src).is_file():
            problems.append("missing image: %s" % src)
    ids = set(re.findall(r'id="([^"]+)"', text))
    for href in re.findall(r'href="#([^"]+)"', text):
        if href not in ids:
            problems.append("missing anchor: #%s" % href)
    for target in ("reference.html", "REFERENCE.md", "USER-GUIDE.md", "user-guide.pdf"):
        if 'href="%s"' % target not in text:
            problems.append("index.html does not link to %s" % target)
    return problems


# ── Evidence ───────────────────────────────────────────────────────────────

def _tests_for(tokens: Iterable[str], test_texts: Dict[str, str]) -> List[str]:
    # A token is a word, not a substring: "coding" used to match every test that
    # writes `encoding="utf-8"`, so the Coding guide row cited tests that never
    # touched it. The lookarounds keep the match whole-word while still allowing
    # tokens that contain punctuation (route paths, em dashes).
    wanted = [re.compile(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(token))
              for token in tokens if token and len(token) > 3]
    if not wanted:
        return []
    found = []
    for rel_name, text in test_texts.items():
        if any(pattern.search(text) for pattern in wanted):
            found.append(rel_name)
            if len(found) >= 3:
                break
    return found


def _load_tests() -> Dict[str, str]:
    out = {}
    for path in sorted((ROOT / "development" / "code" / "tests").rglob("test_*.py")):
        try:
            out[rel(path)] = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
    return out


# ── Render ─────────────────────────────────────────────────────────────────

def _build() -> Tuple[Dict[str, Any], str, str, List[str]]:
    config = _read_config()
    rows: List[Dict[str, Any]] = []
    for spec in config.get("cli_ast", []):
        rows.extend(_ast_cli_rows(spec["label"], spec["file"]))
    for spec in config.get("cli", []):
        rows.extend(_parser_rows(spec["label"], spec["module"], spec["factory"],
                                 spec.get("files")))
    for spec in config.get("api", []):
        kind = spec["type"]
        if kind == "fastapi":
            rows.extend(_api_from_fastapi(spec["module"], spec["attr"]))
        elif kind == "routes_dict":
            rows.extend(_api_from_routes_dict(spec["module"], spec["attr"]))
        elif kind == "python":
            rows.extend(_api_from_python(spec["files"]))
        elif kind == "express":
            rows.extend(_api_from_express(spec["server"], spec["routes_dir"]))
        else:
            raise SystemExit("unknown api extractor: %s" % kind)
    if config.get("modes"):
        rows.extend(_mode_rows(config["modes"]))
    if config.get("capabilities"):
        rows.extend(_capability_rows(config["capabilities"]))
    rows.extend(_ui_rows(config))
    rows.extend(_guide_rows(config))

    tests = _load_tests()
    for row in rows:
        if row["kind"] == "api":
            tokens = [row["name"].split(" ", 1)[-1]]
        elif row["kind"] == "ui":
            tokens = [row["name"].split(" — ")[-1], row["name"].split(" — ")[0]]
        elif row["kind"] == "guide":
            tokens = [row["detail"].split("#")[-1]]
        else:
            tokens = [row["name"]]
        row["tests"] = _tests_for(tokens, tests)

    rows = _dedupe(rows)
    rows.sort(key=lambda row: (row["kind"], row["name"]))
    features = {
        "schema_version": 1,
        "repo": config["repo"],
        "title": config["title"],
        "generated_from": "product source; no model and no invented feature",
        "features": rows,
    }
    return features, _render_md(features), _render_html(features), _guide_integrity(config)


def _grouped(features: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for row in features["features"]:
        groups.setdefault(row["kind"], []).append(row)
    return groups


def _render_md(features: Dict[str, Any]) -> str:
    groups = _grouped(features)
    lines = [
        "# %s — generated reference" % features["title"],
        "",
        "Generated from product source by `scripts/user_guide_contract.py`.",
        "Every row names the file and line it came from; no model and no invented",
        "feature is involved. The narrative tutorial is [`index.html`](index.html);",
        "the printable edition is [`user-guide.pdf`](user-guide.pdf) and the",
        "Markdown edition is [`USER-GUIDE.md`](USER-GUIDE.md).",
        "",
    ]
    titles = {"cli": "CLI commands", "api": "API routes", "ui": "UI destinations",
              "mode": "AC modes", "capability": "Orchestration capabilities",
              "guide": "Narrative guide sections"}
    for kind in ("cli", "api", "ui", "mode", "capability", "guide"):
        rows = groups.get(kind, [])
        lines += ["## %s (%d)" % (titles[kind], len(rows)), ""]
        if not rows:
            lines += ["_None extracted in this repo._", ""]
            continue
        lines += ["| Name | Source | Evidence |", "| --- | --- | --- |"]
        for row in rows:
            tests = ", ".join("`%s`" % item for item in row["tests"]) or "—"
            lines.append("| `%s` | `%s` | %s |" % (row["name"], row["source"], tests))
        lines.append("")
    lines += ["## How to regenerate", "",
              "```bash", "python3 scripts/user_guide_contract.py",
              "python3 scripts/user_guide_contract.py --check", "```", ""]
    return "\n".join(lines)


def _render_html(features: Dict[str, Any]) -> str:
    groups = _grouped(features)
    titles = {"cli": "CLI commands", "api": "API routes", "ui": "UI destinations",
              "mode": "AC modes", "capability": "Orchestration capabilities",
              "guide": "Narrative guide sections"}
    style = """body{margin:0;background:#0e1113;color:#eef1f3;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:14px;line-height:1.55}
.wrap{max-width:1180px;margin:0 auto;padding:28px 20px 80px}a{color:#74b9ff}h1{font-size:30px;margin:0 0 6px}h2{font-size:20px;margin:28px 0 8px}
p{color:#8e979f;max-width:82ch}table{width:100%;border-collapse:collapse;font-size:12px;margin:8px 0}th,td{text-align:left;border-bottom:1px solid #2a3036;padding:6px}
th{color:#8e979f;text-transform:uppercase;font-size:10px;letter-spacing:.08em}code{color:#34d399}.meta{font-size:11px;color:#8e979f}
.pf-skip-link{position:absolute;left:-9999px;top:0;background:#34d399;color:#052e20;padding:6px 10px;border-radius:6px;z-index:100;font-size:12px}.pf-skip-link:focus{left:12px;top:12px}"""
    out = ["<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">",
           "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">",
           "<title>%s — generated reference</title><style>%s</style></head><body><div class=\"wrap\">"
           % (html.escape(features["title"]), style),
           "<a class=\"pf-skip-link\" href=\"#guide-main\">Skip to main content</a>",
           "<main id=\"guide-main\" tabindex=\"-1\">",
           "<h1>%s — generated reference</h1>" % html.escape(features["title"]),
           "<p>Generated from product source by <code>scripts/user_guide_contract.py</code>. "
           "Every row names its file and line. No model and no invented feature is involved. "
           "The narrative tutorial is <a href=\"index.html\">index.html</a>; "
           "the printable edition is <a href=\"user-guide.pdf\">user-guide.pdf</a> "
           "and the Markdown edition is <a href=\"USER-GUIDE.md\">USER-GUIDE.md</a>.</p>",
           "<p class=\"meta\">%d rows · schema %s</p>" % (len(features["features"]), features["schema_version"])]
    for kind in ("cli", "api", "ui", "mode", "capability", "guide"):
        rows = groups.get(kind, [])
        out.append("<h2>%s (%d)</h2>" % (html.escape(titles[kind]), len(rows)))
        if not rows:
            out.append("<p>None extracted in this repo.</p>")
            continue
        out.append("<table><thead><tr><th>Name</th><th>Source</th><th>Evidence</th></tr></thead><tbody>")
        for row in rows:
            out.append("<tr><td><code>%s</code></td><td><code>%s</code></td><td>%s</td></tr>" % (
                html.escape(row["name"]), html.escape(row["source"]),
                ", ".join("<code>%s</code>" % html.escape(item) for item in row["tests"]) or "—"))
        out.append("</tbody></table>")
    out.append("<h2>How to regenerate</h2><pre>python3 scripts/user_guide_contract.py\npython3 scripts/user_guide_contract.py --check</pre>")
    out.append("</main></div></body></html>")
    return "\n".join(out)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="fail when the generated artifacts have drifted")
    args = parser.parse_args(argv)
    features, markdown, page, problems = _build()
    payload = json.dumps(features, indent=2, sort_keys=True) + "\n"
    if args.check:
        failures = list(problems)
        for path, expected in ((OUT_JSON, payload), (OUT_MD, markdown), (OUT_HTML, page)):
            if not path.is_file():
                failures.append("missing generated artifact: %s" % rel(path))
            elif path.read_text(encoding="utf-8") != expected:
                failures.append("drifted generated artifact: %s" % rel(path))
        for failure in failures:
            print("FAIL %s" % failure)
        return 1 if failures else 0
    OUT_JSON.write_text(payload, encoding="utf-8")
    OUT_MD.write_text(markdown, encoding="utf-8")
    OUT_HTML.write_text(page, encoding="utf-8")
    for problem in problems:
        print("FAIL %s" % problem)
    print("wrote %s, %s, %s (%d features)" % (
        rel(OUT_JSON), rel(OUT_MD), rel(OUT_HTML), len(features["features"])))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
