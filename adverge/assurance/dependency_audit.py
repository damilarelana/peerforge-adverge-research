"""Dependency-closure audit: every formal import is in-artifact or pinned.

A proof that silently relies on an unchecked external library is an
undeclared assumption.  ``audit`` reads ``import``/``require``-shaped lines
from the artifact's formal sources and classifies each dependency:

* ``in_artifact`` — the module exists as a source file in the artifact;
* ``pinned_external`` — the dependency is named in ``lake-manifest.json``,
  a Lake ``require``, or a declared ``pinned_dependencies`` file; **or** it is
  a module of the pinned Lean toolchain itself (``Lean``/``Lean.*``,
  ``Init``/``Init.*``, ``Std``/``Std.*``, ``Lake``/``Lake.*``) while the
  artifact has a ``lean-toolchain`` pin, in which case the reason is
  ``toolchain``: the toolchain ships those libraries at the pinned version, so
  they are not an unpinned external library;
* ``unchecked_external`` — neither, so the closure is open.

With ``strict=True`` an unchecked external dependency makes ``ok`` false
(fail-closed); without it the report is still explicit.  The module never
assumes a standard library or a well-known package is pinned: a toolchain
namespace counts as pinned only when the artifact actually pins the toolchain.

Guarantees
----------
* Comment/string stripping uses the same lexical rules as
  :mod:`adverge.assurance.proof_manifest`, so a commented-out import is not a
  dependency.
* Deterministic classification, sorted report; no network, no writes.
* An artifact with no formal sources is ``cannot_determine``, not ``closed``.

Limits
------
* This is a source-level closure, not a kernel dependency check.  A module
  imported under a different name, generated at elaboration time, or pulled
  in by a macro/tactic is invisible here; kernel export + Comparator remain
  the stronger check (and need an external toolchain).
* For non-Lean languages module names are matched lexically against file
  stems/paths; unusual project layouts can produce a false ``in_artifact`` or
  ``unchecked_external`` classification.  The finding is evidence, not proof.
"""

from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from . import _util, toolchain_manifest

CLASSIFICATIONS = ("in_artifact", "pinned_external", "unchecked_external")

#: Root namespaces of libraries that ship inside the Lean toolchain rather than
#: as a Lake package: ``Init``/``Std``/``Lean`` are the core, prelude and
#: elaborator libraries, and ``Lake`` is the build tool shipped with the
#: toolchain.  An artifact that pins ``lean-toolchain`` pins these at the same
#: revision, so they are treated as ``pinned_external`` (reason
#: ``toolchain``) instead of an unpinned external library.  The classification
#: is applied only to ``.lean`` imports and only when the pin exists.
TOOLCHAIN_NAMESPACES = ("Lean", "Init", "Std", "Lake")

_LEAN_IMPORT_RE = re.compile(r"^\s*import\s+([A-Za-z_\u00c0-\uffff][\w'\u00c0-\uffff.]*)")
_LEAN_REQUIRE_RE = re.compile(r"^\s*require\s+([A-Za-z_][A-Za-z0-9_'.]*)")
_GENERIC_IMPORT_RE = re.compile(r"^\s*import\s+([A-Za-z_][A-Za-z0-9_.]*)")
_GENERIC_FROM_RE = re.compile(r"^\s*from\s+([A-Za-z_][A-Za-z0-9_.]*)\s+import\b")
_COQ_REQUIRE_RE = re.compile(
    r"^\s*(?:From\s+([A-Za-z0-9_.]+)\s+)?Require\s+"
    r"(?:Import\s+|Export\s+)?([A-Za-z0-9_. ]+?)\.\s*$")
_AGDA_IMPORT_RE = re.compile(r"^\s*(?:open\s+)?import\s+([A-Za-z0-9_.]+)")
_ISABELLE_IMPORTS_RE = re.compile(r"^\s*imports\s+(.+)$")
_TLA_EXTENDS_RE = re.compile(r"^\s*EXTENDS\s+(.+)$")


def _dep_candidates(line: str, suffix: str) -> List[Tuple[str, str]]:
    """Return ``(dependency, syntax)`` pairs found on one code line."""
    found: List[Tuple[str, str]] = []
    if suffix == ".lean":
        match = _LEAN_IMPORT_RE.match(line)
        if match:
            found.append((match.group(1), "lean-import"))
        match = _LEAN_REQUIRE_RE.match(line)
        if match:
            found.append((match.group(1), "lake-require"))
        return found
    if suffix == ".v":
        match = _COQ_REQUIRE_RE.match(line)
        if match:
            if match.group(1):
                found.append((match.group(1), "coq-from"))
            for name in match.group(2).split():
                if name:
                    found.append((name, "coq-require"))
        return found
    if suffix == ".agda":
        match = _AGDA_IMPORT_RE.match(line)
        if match:
            found.append((match.group(1), "agda-import"))
        return found
    if suffix == ".thy":
        match = _ISABELLE_IMPORTS_RE.match(line)
        if match:
            for name in match.group(1).replace("+", " ").split():
                clean = name.strip('"')
                if clean:
                    found.append((clean, "isabelle-imports"))
        return found
    if suffix == ".tla":
        match = _TLA_EXTENDS_RE.match(line)
        if match:
            for name in match.group(1).replace(",", " ").split():
                clean = name.strip()
                if clean:
                    found.append((clean, "tla-extends"))
        return found
    return found


def _generic_candidates(line: str, suffix: str) -> List[Tuple[str, str]]:
    """Import-shaped lines for languages/frameworks the parser does not know."""
    if suffix in (".lean", ".v", ".agda", ".thy", ".tla"):
        return []
    found: List[Tuple[str, str]] = []
    match = _GENERIC_IMPORT_RE.match(line)
    if match:
        found.append((match.group(1), "generic-import"))
    match = _GENERIC_FROM_RE.match(line)
    if match:
        found.append((match.group(1), "generic-from-import"))
    return found


def _artifact_module_names(sources: Sequence[Mapping[str, Any]]) -> Dict[str, str]:
    """Map import-shaped names that resolve to in-artifact files.

    Lean uses dotted module paths; other languages fall back to the file stem.
    The value is the source path that satisfies the name.
    """
    modules: Dict[str, str] = {}
    stems: Dict[str, str] = {}
    for source in sources:
        rel = source["rel"]
        suffix = os.path.splitext(rel)[1].lower()
        stem_path = rel[: -len(suffix)] if suffix else rel
        stem = os.path.basename(stem_path)
        stems.setdefault(stem, rel)
        if suffix == ".lean":
            modules.setdefault(stem_path.replace("/", "."), rel)
        modules.setdefault(stem_path.replace("/", "."), rel)
        modules.setdefault(stem, rel)
    return modules


def _resolve_in_artifact(dependency: str, suffix: str,
                         modules: Mapping[str, str],
                         stems: Mapping[str, str]) -> Optional[str]:
    dep = dependency.strip().strip('"').rstrip(".")
    if not dep:
        return None
    if suffix == ".lean" and dep in modules:
        return modules[dep]
    if dep in modules:
        return modules[dep]
    # Coq/Isabelle names may be a dotted path to a stem file (``Foo.Bar``).
    last = dep.rsplit(".", 1)[-1]
    if last in stems:
        return stems[last]
    return None


def _is_toolchain_module(dependency: str, suffix: str) -> bool:
    """True for a Lean import whose root namespace ships in the toolchain.

    Matching is on namespace boundaries only: ``Lean`` and ``Lean.Elab.Command``
    match, ``Leaner``/``Leading`` do not.
    """
    if suffix != ".lean":
        return False
    dep = dependency.strip().strip('"').rstrip(".").lstrip("«").rstrip("»")
    if not dep:
        return False
    for namespace in TOOLCHAIN_NAMESPACES:
        if dep == namespace or dep.startswith(namespace + "."):
            return True
    return False


def audit(
    artifact_dir: "os.PathLike[str] | str",
    *,
    strict: bool = False,
) -> Dict[str, Any]:
    """Classify every dependency of the artifact and report an open closure.

    Returns ``{ok, closed, strict, dependencies, counts, unchecked_external,
    pinned_external, in_artifact, pinned_sources, toolchain_imports,
    lean_toolchain, files, skipped, verdict, reasons}``.  ``ok`` is false when
    ``strict`` and any dependency is ``unchecked_external``, and also when the
    artifact has no formal sources (``cannot_determine`` never reads as
    closed).  Toolchain-namespace Lean imports are ``pinned_external`` (reason
    ``toolchain``) only when a ``lean-toolchain`` pin is present.
    """
    root = os.fspath(artifact_dir)
    sources, skipped = _util.iter_text_sources(root)
    modules = _artifact_module_names(sources)
    stems: Dict[str, str] = {}
    for source in sources:
        suffix = os.path.splitext(source["rel"])[1].lower()
        stem = os.path.splitext(os.path.basename(source["rel"]))[0]
        stems.setdefault(stem, source["rel"])
    pinned = toolchain_manifest.read_pinned_dependency_names(root) if sources else {}
    pinned_lower = {name.lower(): name for name in pinned}
    lean_toolchain = (toolchain_manifest.read_lean_toolchain(root)["value"]
                      if sources else None)
    toolchain_pinned: List[Dict[str, Any]] = []

    dependencies: List[Dict[str, Any]] = []
    seen_lines: set[tuple] = set()
    for source in sources:
        suffix = os.path.splitext(source["rel"])[1].lower()
        for index, line in enumerate(_util.code_lines(source["text"], suffix), 1):
            candidates = _dep_candidates(line, suffix) + _generic_candidates(line, suffix)
            for dependency, syntax in candidates:
                key = (source["rel"], index, dependency)
                if key in seen_lines:
                    continue
                seen_lines.add(key)
                resolved = _resolve_in_artifact(dependency, suffix, modules, stems)
                if resolved is not None:
                    classification, reason = "in_artifact", "resolves to %s" % resolved
                else:
                    root_name = dependency.split(".")[0]
                    matched_name = pinned_lower.get(root_name.lower())
                    if matched_name is None:
                        for lower_name, original_name in pinned_lower.items():
                            if (dependency.lower() == lower_name
                                    or dependency.lower().startswith(lower_name + ".")):
                                matched_name = original_name
                                break
                    if matched_name is not None:
                        classification = "pinned_external"
                        reason = "named in %s" % pinned[matched_name]
                    elif lean_toolchain and _is_toolchain_module(dependency, suffix):
                        classification = "pinned_external"
                        # The exact reason string is part of the contract: it
                        # tells the reader the pin is the toolchain, not a
                        # lake-manifest package.
                        reason = "toolchain"
                        toolchain_pinned.append({
                            "path": source["rel"],
                            "line": index,
                            "dependency": dependency,
                        })
                    else:
                        classification = "unchecked_external"
                        reason = "not in the artifact and not declared pinned"
                dependencies.append({
                    "path": source["rel"],
                    "line": index,
                    "dependency": dependency,
                    "syntax": syntax,
                    "classification": classification,
                    "reason": reason,
                })
    dependencies.sort(key=lambda entry: (entry["path"], entry["line"],
                                        entry["dependency"]))
    counts = {classification: 0 for classification in CLASSIFICATIONS}
    for entry in dependencies:
        counts[entry["classification"]] = counts.get(entry["classification"], 0) + 1
    unchecked = [entry for entry in dependencies
                 if entry["classification"] == "unchecked_external"]
    pinned_external = [entry for entry in dependencies
                       if entry["classification"] == "pinned_external"]
    in_artifact = [entry for entry in dependencies
                   if entry["classification"] == "in_artifact"]

    reasons: List[str] = []
    if not sources:
        reasons.append("cannot determine dependency closure: no formal source files")
    for entry in unchecked:
        reasons.append("%s:%d imports unchecked external %r"
                       % (entry["path"], entry["line"], entry["dependency"]))
    closed = bool(sources) and not unchecked
    if not strict:
        ok = bool(sources)
    else:
        ok = bool(sources) and not unchecked
    if not sources:
        verdict = "cannot_determine"
    else:
        verdict = "closed" if closed else "open"
    unresolved_imports = sorted({entry["dependency"] for entry in unchecked})
    external_imports = sorted({entry["dependency"] for entry in dependencies
                               if entry["classification"] != "in_artifact"})
    return {
        "ok": ok,
        "closed": closed,
        "strict": bool(strict),
        "dependencies": dependencies,
        "unresolved_imports": unresolved_imports,
        "missing_modules": unresolved_imports,
        "external_imports": external_imports,
        "counts": dict(sorted(counts.items())),
        "in_artifact": in_artifact,
        "pinned_external": pinned_external,
        "unchecked_external": unchecked,
        "pinned_sources": dict(sorted(pinned.items())),
        "lean_toolchain": lean_toolchain,
        "toolchain_namespaces": list(TOOLCHAIN_NAMESPACES) if lean_toolchain else [],
        "toolchain_imports": sorted(
            {entry["dependency"] for entry in toolchain_pinned}),
        "files": len(sources),
        "skipped": sorted(skipped, key=lambda item: item["path"]),
        "verdict": verdict,
        "reasons": reasons,
    }
