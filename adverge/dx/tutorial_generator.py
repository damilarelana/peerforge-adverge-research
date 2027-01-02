"""Tutorial markdown generator driven by module docstrings.

Absolute path:
    /opt/peerforge

:func:`generate_tutorial` imports each named module, reads its
docstring plus the docstrings of its public classes and functions, and
emits structured markdown (overview, classes, functions, undocumented
inventory). Modules or members without docstrings are handled
explicitly: they appear in the output with a "No docstring provided."
marker and are counted in the ``undocumented`` inventory instead of
being silently skipped.

This module never imports from ``adverge/core``.
"""

from __future__ import annotations

import argparse
import inspect
import os
import sys

MISSING_DOCSTRING_MARKER = "No docstring provided."


def _load_module(name: str) -> tuple[object | None, str | None]:
    if not isinstance(name, str) or not name:
        return None, "module name must be a non-empty string"
    try:
        import importlib

        return importlib.import_module(name), None
    except ImportError as exc:
        return None, "cannot import %s: %s" % (name, exc)
    except Exception as exc:
        return None, "failed to load %s: %s" % (name, exc)


def _first_line(text: str | None) -> str:
    if not text:
        return MISSING_DOCSTRING_MARKER
    stripped = text.strip()
    if not stripped:
        return MISSING_DOCSTRING_MARKER
    return stripped.splitlines()[0].strip() or MISSING_DOCSTRING_MARKER


def describe_module(name: str) -> dict:
    """Inspect one module; returns overview/classes/functions/errors."""
    module, error = _load_module(name)
    if error is not None or module is None:
        return {"name": name, "error": error or "unknown load failure", "docstring": None, "classes": [], "functions": []}
    docstring = inspect.getdoc(module)
    classes: list[dict] = []
    functions: list[dict] = []
    for member_name, member in inspect.getmembers(module):
        if member_name.startswith("_"):
            continue
        if inspect.isclass(member) and getattr(member, "__module__", None) == name:
            member_doc = inspect.getdoc(member)
            methods: list[dict] = []
            for meth_name, meth in inspect.getmembers(member):
                if meth_name.startswith("_"):
                    continue
                if inspect.isfunction(meth) or inspect.ismethod(meth):
                    meth_doc = inspect.getdoc(meth)
                    methods.append(
                        {
                            "name": meth_name,
                            "summary": _first_line(meth_doc),
                            "documented": bool(meth_doc and meth_doc.strip()),
                        }
                    )
            methods.sort(key=lambda entry: entry["name"])
            classes.append(
                {
                    "name": member_name,
                    "summary": _first_line(member_doc),
                    "documented": bool(member_doc and member_doc.strip()),
                    "methods": methods,
                }
            )
        elif inspect.isfunction(member) and getattr(member, "__module__", None) == name:
            member_doc = inspect.getdoc(member)
            functions.append(
                {
                    "name": member_name,
                    "summary": _first_line(member_doc),
                    "documented": bool(member_doc and member_doc.strip()),
                }
            )
    classes.sort(key=lambda entry: entry["name"])
    functions.sort(key=lambda entry: entry["name"])
    return {"name": name, "error": None, "docstring": docstring, "classes": classes, "functions": functions}


def generate_tutorial(module_names, title: str = "Module Tutorial") -> dict:
    """Generate tutorial markdown for ``module_names``.

    Returns ``{"title", "markdown", "modules", "undocumented"}`` where
    ``undocumented`` lists every ``module[.Class[.method]]`` or
    ``module.function`` lacking a docstring. Import failures are
    recorded per module in the markdown rather than aborting the run.
    """
    if isinstance(module_names, str):
        names = [module_names]
    else:
        try:
            names = list(module_names)
        except TypeError as exc:
            raise ValueError("module_names must be a sequence of strings") from exc
    if not isinstance(title, str) or not title:
        raise ValueError("title must be a non-empty string")
    for name in names:
        if not isinstance(name, str) or not name:
            raise ValueError("every module name must be a non-empty string")
    lines: list[str] = ["# %s" % title, ""]
    undocumented: list[str] = []
    described: list[dict] = []
    for name in names:
        info = describe_module(name)
        described.append(info)
        lines.append("## Module `%s`" % name)
        lines.append("")
        if info["error"] is not None:
            lines.append("Import failed: %s" % info["error"])
            lines.append("")
            undocumented.append("%s (unimportable)" % name)
            continue
        if info["docstring"]:
            lines.append(info["docstring"].strip())
        else:
            lines.append(MISSING_DOCSTRING_MARKER)
            undocumented.append(name)
        lines.append("")
        if info["classes"]:
            lines.append("### Classes")
            lines.append("")
            for cls in info["classes"]:
                lines.append("#### `%s`" % cls["name"])
                lines.append("")
                lines.append(cls["summary"])
                lines.append("")
                if not cls["documented"]:
                    undocumented.append("%s.%s" % (name, cls["name"]))
                for method in cls["methods"]:
                    lines.append("- `%s()`: %s" % (method["name"], method["summary"]))
                    if not method["documented"]:
                        undocumented.append("%s.%s.%s" % (name, cls["name"], method["name"]))
                if cls["methods"]:
                    lines.append("")
        if info["functions"]:
            lines.append("### Functions")
            lines.append("")
            for func in info["functions"]:
                lines.append("- `%s()`: %s" % (func["name"], func["summary"]))
                if not func["documented"]:
                    undocumented.append("%s.%s" % (name, func["name"]))
            lines.append("")
        if not info["classes"] and not info["functions"]:
            lines.append("This module exposes no public classes or functions.")
            lines.append("")
    lines.append("## Undocumented inventory")
    lines.append("")
    if undocumented:
        for entry in sorted(undocumented):
            lines.append("- `%s`: %s" % (entry, MISSING_DOCSTRING_MARKER))
    else:
        lines.append("All inspected modules, classes, functions and methods are documented.")
    lines.append("")
    return {"title": title, "markdown": "\n".join(lines), "modules": described, "undocumented": sorted(undocumented)}


def write_tutorial(markdown: str, out_path: str) -> dict:
    """Atomically write tutorial markdown; returns a status dict."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    if not isinstance(out_path, str) or not out_path:
        raise ValueError("out_path must be a non-empty string")
    parent = os.path.dirname(os.path.abspath(out_path))
    try:
        os.makedirs(parent, exist_ok=True)
        tmp_path = out_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            handle.write(markdown if markdown.endswith("\n") else markdown + "\n")
        os.replace(tmp_path, out_path)
    except OSError as exc:
        return {"written": False, "path": out_path, "error": str(exc)}
    return {"written": True, "path": out_path, "bytes": len(markdown.encode("utf-8"))}


def main(argv: list[str] | None = None) -> int:
    """CLI: build a tutorial from module docstrings."""
    parser = argparse.ArgumentParser(description="Generate tutorial markdown from module docstrings")
    parser.add_argument("modules", nargs="+", help="dotted module names to document")
    parser.add_argument("-o", "--output", required=True, help="output markdown path")
    parser.add_argument("--title", default="Module Tutorial", help="tutorial title")
    args = parser.parse_args(argv)
    try:
        result = generate_tutorial(args.modules, title=args.title)
    except ValueError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    status = write_tutorial(result["markdown"], args.output)
    if not status.get("written"):
        print("error: %s" % status.get("error"), file=sys.stderr)
        return 1
    print("wrote tutorial for %d modules (%d undocumented) -> %s" % (len(args.modules), len(result["undocumented"]), args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
