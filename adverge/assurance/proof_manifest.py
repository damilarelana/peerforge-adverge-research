"""Trust-token / assumption manifest for formal-artifact source trees.

``scan`` reads the formal source files under an artifact directory, strips
comments and string literals using the language's own comment syntax, and
reports whole-word occurrences of a fixed, declared set of trust tokens
(``sorry``, ``axiom``, ``native_decide``, ...) plus the kernel-bypass
markers the RH/Lean review surfaced (``kexactB``, ``addDecl``).  It also
collects ``#print axioms`` receipts and the toolchain pins it can read.

Guarantees
----------
* Whole words in **code** lines only.  A mention in a ``--``/``//``/``#``
  line comment or in a block comment is not a finding; the token set is
  closed and declared in :data:`TRUST_TOKENS`.  ``axiom``/``postulate`` are
  additionally *declaration-keyword* tokens: ``section Axiom``, ``end Axiom``,
  ``theorem classFieldAxiom_units`` or a comment mention are not findings, a
  real ``axiom foo : P`` (with ``private``/``protected``/``noncomputable``
  modifiers or an attribute block allowed) is.
* Cheap prefilter.  A source file whose text contains none of the token /
  marker / receipt substrings (and no ``#``) is skipped without comment
  stripping; a file with no comment markers and no string literal is passed
  through ``strip_comments`` as the identity.  Both are provably
  finding-preserving and keep a large tree tractable.
* Reads are bounded (size cap) and symlink-safe; binary/unreadable files are
  reported under ``skipped``, never silently treated as clean.
* Deterministic: sorted traversal, sorted findings, no clock or randomness.
* :func:`gate` is fail-closed for **disallowed declaration tokens**: a token
  finding, zero formal files, an unreadable scan, or (when required) a
  missing ``#print axioms`` receipt for the declared main theorem all fail.
  Kernel-bypass markers (``kexactB``, ``addDecl``) are ``WARNING`` evidence,
  not automatic failures: they move the burden to the kernel/export path.

Limits
------
* A clean scan is **not** a correctness proof.  It proves the absence of the
  *named* trust tokens from the source text and the presence of declared
  receipt lines; it cannot detect a token spelled through metaprogramming,
  a generated declaration, a modified imported library, a checker bug, or
  a wrong theorem statement.  Those need the kernel/export/Comparator path
  (see :mod:`adverge.assurance.second_checker` and
  :mod:`adverge.assurance.recheck`), which this package cannot execute
  without an external toolchain.
* Comment stripping is lexical; an exotic string/macro construct can evade
  it.  That is why findings are evidence, not a verdict of safety.
"""

from __future__ import annotations

import os
import re
from typing import Any, Dict, Iterable, List, Mapping, Optional

from . import _util, toolchain_manifest

#: Disallowed trust tokens.  ``axiom``/``postulate`` are matched only as
#: declaration keywords (see :data:`DECLARATION_TOKENS`); every other token is
#: matched as a whole word anywhere in code.
TRUST_TOKENS = (
    "sorry",
    "admit",
    "axiom",
    "postulate",
    "native_decide",
    "implemented_by",
    "unsafe",
    "extern",
    "opaque",
    "skipKernelTC",
    "ofReduceBool",
)

#: Tokens that are disallowed only when they are the *declaration keyword*.
#: ``section Axiom`` is a section label and ``theorem classFieldAxiom_units``
#: defines a theorem; neither declares an axiom, so neither is a finding.
DECLARATION_TOKENS = ("axiom", "postulate")

#: ``axiom``/``postulate`` declarations: an optional attribute block, optional
#: Lean declaration modifiers (Lean accepts these before an axiom), the
#: keyword, then the declared name.  A whole-word match that is not at this
#: position (a section label, namespace, ``end`` label, or a name containing
#: the token) is not a declaration.
_DECLARATION_RE = re.compile(
    r"^\s*(?:@\[[^\]]*\]\s*)?(?:(?:private|protected|noncomputable)\s+)*"
    r"(axiom|postulate)\s+[A-Za-z_]",
    re.IGNORECASE,
)

#: Tokens not governed by the declaration rule; matched as whole words.
_PLAIN_TRUST_TOKENS = tuple(
    token for token in TRUST_TOKENS if token.lower() not in DECLARATION_TOKENS)

#: Markers that are not themselves trust tokens but whose presence forces the
#: kernel/export path: a custom tactic that assigns terms without checking
#: (``kexactB``) and an elaborator that installs declarations directly
#: (``addDecl``).
KERNEL_BYPASS_TOKENS = ("kexactB", "addDecl")

#: Substrings a file must contain (lower-cased) to possibly hold a finding or
#: a ``#print axioms`` receipt.  Used as a cheap per-file prefilter: a token in
#: comment-stripped code is a contiguous substring of the raw text too, so the
#: prefilter can never hide a finding.  ``#`` is checked separately because
#: the receipt syntax allows whitespace between ``#`` and ``print``.
_PREFILTER_NEEDLES = tuple(sorted(
    {token.lower() for token in TRUST_TOKENS}
    | {token.lower() for token in KERNEL_BYPASS_TOKENS}))

_AXIOM_RECEIPT_RE = re.compile(r"#\s*print\s+axioms\b(?:\s+([^\s]+))?")
_WHOLE_WORD_TEMPLATE = r"(?<![A-Za-z0-9_'])(?:%s)(?![A-Za-z0-9_'])"


def _token_pattern(tokens: Iterable[str]) -> "re.Pattern[str]":
    # Case-insensitive on purpose: Coq writes ``Axiom``, Isabelle writes
    # ``axiomatization`` and some languages capitalise keywords.  A capitalised
    # variant is still the same declaration, and missing it would make the
    # scan silently weaker.  The canonical lower-case token is reported.
    alternatives = "|".join(re.escape(token) for token in tokens)
    return re.compile(_WHOLE_WORD_TEMPLATE % alternatives, re.IGNORECASE)


def _token_canonical_map(tokens: Iterable[str]) -> Dict[str, str]:
    return {token.lower(): token for token in tokens}


def _may_contain_findings(text: str) -> bool:
    """False only when no token, marker or receipt can possibly be in ``text``.

    A finding in comment-stripped code is a contiguous substring of the raw
    text (:func:`_util.strip_comments` only blanks characters, never inserts
    or reorders), so a file without any needle cannot produce a finding.  A
    ``#`` triggers the full pass because ``# print axioms`` may separate the
    ``#`` from ``print``.  False positives here only cost time; false
    negatives are impossible.
    """
    if "#" in text:
        return True
    lowered = text.lower()
    return any(needle in lowered for needle in _PREFILTER_NEEDLES)


def _dependency_toolchain(artifact_dir: str) -> Dict[str, Any]:
    lean = toolchain_manifest.read_lean_toolchain(artifact_dir)
    manifest = toolchain_manifest.read_lake_manifest(artifact_dir)
    parsed = bool(manifest.get("present")) and not manifest.get("error")
    return {
        "lean_toolchain": lean["value"],
        "lean_toolchain_sha256": lean["sha256"],
        "lake_manifest_revs": manifest.get("revs") if parsed else None,
        "lake_manifest_error": manifest.get("error"),
    }


def scan(
    artifact_dir: "os.PathLike[str] | str",
    *,
    max_file_bytes: int = _util.DEFAULT_MAX_FILE_BYTES,
) -> Dict[str, Any]:
    """Scan an artifact tree for named trust tokens and declared receipts.

    Returns a JSON-able report::

        {artifact_sha256, files, loc, findings: [{path, line, token}],
         counts, toolchain: {lean_toolchain, lake_manifest_revs},
         axiom_receipts: [{path, line, theorem}],
         kernel_bypass_markers: [{path, line, token}],
         skipped: [{path, reason}], verdict, reasons}

    ``files`` is the number of formal source files actually read, ``loc`` the
    number of non-blank lines of their source text (a size statistic; comment
    lines are not removed from it, and a prefiltered file is not
    comment-stripped just to count lines).  ``verdict`` is ``clean`` only
    when there are no token findings, no kernel-bypass markers and at least
    one readable source; otherwise ``assumptions_present``.
    """
    root = os.fspath(artifact_dir)
    sources, skipped = _util.iter_text_sources(root, max_file_bytes=max_file_bytes)
    findings: List[Dict[str, Any]] = []
    bypass: List[Dict[str, Any]] = []
    receipts: List[Dict[str, Any]] = []
    counts: Dict[str, int] = {token: 0 for token in TRUST_TOKENS}
    counts.update({token: 0 for token in KERNEL_BYPASS_TOKENS})
    loc = 0
    plain_token_re = _token_pattern(_PLAIN_TRUST_TOKENS)
    token_names = _token_canonical_map(TRUST_TOKENS)
    bypass_re = _token_pattern(KERNEL_BYPASS_TOKENS)
    bypass_names = _token_canonical_map(KERNEL_BYPASS_TOKENS)
    suffix_by_path = {source["path"]: os.path.splitext(source["rel"])[1].lower()
                      for source in sources}

    for source in sources:
        text = source["text"]
        loc += sum(1 for raw_line in text.split("\n") if raw_line.strip())
        if not _may_contain_findings(text):
            # Cheap prefilter: no token, marker or receipt substring (and no
            # '#') means comment-stripping cannot produce a finding, so the
            # expensive lexical pass is skipped for this file.
            continue
        suffix = suffix_by_path[source["path"]]
        for index, line in enumerate(_util.code_lines(text, suffix), 1):
            for match in plain_token_re.finditer(line):
                token = token_names[match.group(0).lower()]
                counts[token] += 1
                findings.append({"path": source["rel"], "line": index, "token": token})
            declaration = _DECLARATION_RE.match(line)
            if declaration:
                token = token_names[declaration.group(1).lower()]
                counts[token] += 1
                findings.append({"path": source["rel"], "line": index, "token": token})
            for match in bypass_re.finditer(line):
                token = bypass_names[match.group(0).lower()]
                counts[token] += 1
                bypass.append({"path": source["rel"], "line": index, "token": token})
            receipt = _AXIOM_RECEIPT_RE.search(line)
            if receipt:
                theorem = (receipt.group(1) or "").strip() or None
                receipts.append({"path": source["rel"], "line": index,
                                 "theorem": theorem})

    artifact_sha256 = _util.digest_file_set(
        (source["rel"], _util.sha256_file(source["path"]))
        for source in sources) if sources else None

    reasons: List[str] = []
    for finding in findings:
        reasons.append("%s:%d uses disallowed trust token %r"
                       % (finding["path"], finding["line"], finding["token"]))
    for marker in bypass:
        reasons.append("%s:%d uses kernel-bypass marker %r"
                       % (marker["path"], marker["line"], marker["token"]))
    if not sources:
        reasons.append("no readable formal source files under the artifact root")
    verdict = "assumptions_present" if (findings or bypass) else "clean"

    return {
        "artifact_sha256": artifact_sha256,
        "files": len(sources),
        "files_scanned": len(sources),
        "loc": loc,
        "findings": sorted(findings, key=lambda f: (f["path"], f["line"], f["token"])),
        "counts": dict(sorted(counts.items())),
        "toolchain": _dependency_toolchain(root),
        "axiom_receipts": sorted(receipts,
                                 key=lambda r: (r["path"], r["line"], r["theorem"] or "")),
        "kernel_bypass_markers": sorted(
            bypass, key=lambda f: (f["path"], f["line"], f["token"])),
        "skipped": sorted(skipped, key=lambda item: item["path"]),
        "verdict": verdict,
        "reasons": reasons,
    }


def _receipt_present(report: Mapping[str, Any], theorem: str) -> bool:
    short = theorem.split(".")[-1]
    for receipt in report.get("axiom_receipts") or []:
        name = receipt.get("theorem")
        if not isinstance(name, str):
            continue
        # ``#print axioms Foo.bar`` may be recorded with a namespace prefix
        # while the caller names the short declaration (or vice versa).
        if name == theorem or name.split(".")[-1] == short:
            return True
    return False


def gate(
    report: "Mapping[str, Any] | os.PathLike[str] | str",
    *,
    main_theorem: Optional[str] = None,
    require_axiom_receipt: bool = False,
) -> Dict[str, Any]:
    """Fail-closed gate over a :func:`scan` report (or an artifact directory).

    ``ok`` is ``False`` when any disallowed trust token is present, when no
    formal source was read, or when ``require_axiom_receipt`` is true and the
    report has no matching ``#print axioms <main_theorem>`` receipt.  A
    missing ``main_theorem`` while a receipt is required is itself a failure:
    there is nothing to match against.

    Kernel-bypass markers are reported under ``warnings`` but do **not** fail
    the gate: ``kexactB``/``addDecl`` are evidence that the kernel/export path
    is load-bearing, not proof of a bad declaration.  Likewise, when
    ``require_axiom_receipt`` is false a missing receipt for a named main
    theorem is a warning (the caller chose to make that check non-blocking).
    """
    if not isinstance(report, Mapping):
        report = scan(report)
    reasons: List[str] = []
    warnings: List[str] = []
    findings = list(report.get("findings") or [])
    bypass = list(report.get("kernel_bypass_markers") or [])
    for finding in findings:
        reasons.append("disallowed token %r at %s:%s"
                       % (finding.get("token"), finding.get("path"), finding.get("line")))
    for marker in bypass:
        warnings.append("kernel-bypass marker %r at %s:%s: replay through an "
                        "independent kernel/second checker, this is not a "
                        "source-level blocker"
                        % (marker.get("token"), marker.get("path"), marker.get("line")))
    if not report.get("files"):
        reasons.append("fail-closed: no formal source files were scanned")
    if require_axiom_receipt:
        if not main_theorem:
            reasons.append("fail-closed: an axiom receipt is required but no "
                           "main theorem was declared")
        elif not _receipt_present(report, main_theorem):
            reasons.append("fail-closed: no '#print axioms %s' receipt found" % main_theorem)
    elif main_theorem and not _receipt_present(report, main_theorem):
        warnings.append("no '#print axioms %s' receipt found (not required by "
                        "this gate; pass require_axiom_receipt=True to fail)"
                        % main_theorem)
    ok = not reasons
    return {"ok": ok, "reasons": reasons, "warnings": warnings}
