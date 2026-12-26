"""Freeze-and-compare statement fidelity for a claimed theorem.

The hypothesis-freeze idea already used for research hypotheses
(:func:`adverge.integrity.eval_discipline.freeze_hypothesis`) is applied here
to a *formal statement*: normalise the text once, hash it, and later refuse
any declaration whose canonical text hashes differently.  A proof of a
look-alike is worthless, so a changed statement must never read as a match.

Guarantees
----------
* ``freeze`` records the canonical text and its SHA-256; canonicalisation
  removes zero-width characters, maps typographic quotes/dashes/minus signs
  to ASCII, applies Unicode NFC, and collapses runs of whitespace.  NFC (not
  NFKC) is deliberate: compatibility normalisation would rewrite ``ℂ`` to
  ``C`` and could make two different identifiers compare equal.
* ``verify`` compares the SHA-256 **and** the canonical text; a caller cannot
  present a stale/forged ``sha256`` with a different ``canonical`` and get a
  match.  A hash change is never upgraded to "match".
* Weakening markers near the statement (``assuming``, ``conjecture``,
  ``weaker``, ``for part``, ``under hypothesis``) and relation changes on
  ``Re(s)`` (``= 1/2`` vs ``> 1/2``) are reported.  Markers already present
  at freeze time are not "new"; only newly introduced markers make
  ``ok`` false while the text still matches.

Limits
------
* Canonical equality is textual equality after normalisation.  Cosmetically
  different but semantically identical statements (alpha-renamed binders,
  ``1/2`` vs ``0.5``, a definition inlined vs named) are reported as a
  mismatch: the module never guesses semantics.
* Weakening detection is a small declared marker set, not natural-language
  understanding; a rephrased weakening without one of the markers is missed.
  It reduces one failure mode (silently proving something weaker) and does
  not replace expert reading.
* :func:`extract_declaration` is a lexical extractor for Lean-shaped
  declarations; Isabelle/TLA statement syntax is not parsed.
"""

from __future__ import annotations

import difflib
import hashlib
import os
import re
import unicodedata
from typing import Any, Dict, Iterable, List, Mapping, Tuple

from . import _util

_ZERO_WIDTH = frozenset({
    0x00AD, 0x180E, 0x200B, 0x200C, 0x200D, 0x200E, 0x200F,
    0x202A, 0x202B, 0x202C, 0x202D, 0x202E,
    0x2060, 0x2061, 0x2062, 0x2063, 0x2064, 0xFEFF,
})

_TYPOGRAPHIC = {
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"',
    "\u00ab": '"', "\u00bb": '"',
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-",
    "\u2014": "-", "\u2015": "-", "\u2212": "-",
    "\u00a0": " ", "\u1680": " ", "\u2000": " ", "\u2001": " ",
    "\u2002": " ", "\u2003": " ", "\u2004": " ", "\u2005": " ",
    "\u2006": " ", "\u2007": " ", "\u2008": " ", "\u2009": " ",
    "\u200a": " ", "\u2028": " ", "\u2029": " ", "\u202f": " ",
    "\u205f": " ", "\u3000": " ",
    "\u2264": "<=", "\u2265": ">=", "\u2260": "!=",
    "\u2192": "->", "\u2190": "<-", "\u21d2": "=>", "\u21d4": "<=>",
    "\u2200": "forall", "\u2203": "exists", "\u00ac": "not",
    "\u2227": "/\\", "\u2228": "\\/", "\u2295": "(+)",
}

_RELATION_OPERATORS = ("<=>", "<==", "==>", "<=", ">=", "!=", "==", "=", "<", ">")
_RELATION_RE = re.compile(r"(?<![<>=!:])(?:" + "|".join(
    re.escape(op) for op in _RELATION_OPERATORS) + r")(?![<>=!])")

_WEAKENING_PATTERNS: Tuple[Tuple[str, "re.Pattern[str]"], ...] = (
    ("assuming", re.compile(r"(?<![A-Za-z0-9_'])assuming(?![A-Za-z0-9_'])")),
    ("conjecture", re.compile(r"(?<![A-Za-z0-9_'])conjectur\w*", re.IGNORECASE)),
    ("weaker", re.compile(r"(?<![A-Za-z0-9_'])weaker(?![A-Za-z0-9_'])")),
    ("for_part", re.compile(r"(?<![A-Za-z0-9_'])for\s+parts?(?![A-Za-z0-9_'])")),
    ("under_hypothesis", re.compile(r"under\s+(?:the\s+)?hypothes(?:is|es)",
                                    re.IGNORECASE)),
)

_RE_S_RELATION_RE = re.compile(
    r"re\s*\(\s*s\s*\)\s*(<=|>=|!=|=|<|>)\s*([^\s,;)]+)", re.IGNORECASE)


def canonicalize(text: str) -> str:
    """Return the canonical form used for freezing and comparison.

    Normalisation is intentionally conservative: it changes presentation only
    (zero-width characters, typographic punctuation, whitespace, NFC canonical
    composition).  It never lowercases identifiers or rewrites arithmetic; NFC
    is used rather than NFKC so ``ℂ`` and ``C`` stay distinct.
    """
    if not isinstance(text, str):
        raise TypeError("statement text must be a string")
    value = unicodedata.normalize("NFC", text)
    value = "".join(
        _TYPOGRAPHIC.get(char, char)
        for char in value
        if ord(char) not in _ZERO_WIDTH
    )
    value = value.replace("\u00b7", "*")
    value = re.sub(r"\s+", " ", value).strip()
    return value


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _tokens(text: str) -> List[str]:
    return re.findall(r"[A-Za-z0-9_'.]+|[^\s]", text)


def _marker_dicts(regexes: Iterable[Tuple[str, "re.Pattern[str]"]],
                  text: str) -> List[Dict[str, str]]:
    markers: List[Dict[str, str]] = []
    for kind, pattern in regexes:
        for match in pattern.finditer(text):
            markers.append({"kind": kind, "detail": match.group(0)})
    return markers


def _relation_markers(frozen_canonical: str,
                      declared_canonical: str) -> List[Dict[str, str]]:
    """Report relation changes on ``Re(s)`` and changed operator multisets."""
    markers: List[Dict[str, str]] = []
    frozen_re = _RE_S_RELATION_RE.search(frozen_canonical)
    declared_re = _RE_S_RELATION_RE.search(declared_canonical)
    if frozen_re and declared_re and frozen_re.groups() != declared_re.groups():
        markers.append({
            "kind": "re_s_relation",
            "detail": "Re(s) %s %s (frozen: Re(s) %s %s)"
                      % (declared_re.group(1), declared_re.group(2),
                         frozen_re.group(1), frozen_re.group(2)),
        })
    frozen_ops = sorted(_RELATION_RE.findall(frozen_canonical))
    declared_ops = sorted(_RELATION_RE.findall(declared_canonical))
    if frozen_ops != declared_ops:
        markers.append({
            "kind": "relation_operators",
            "detail": "relation operators changed from %r to %r"
                      % (frozen_ops, declared_ops),
        })
    return markers


def detect_weakening(frozen_canonical: str,
                     declared_canonical: str) -> List[Dict[str, str]]:
    """Return weakening markers in ``declared`` relative to ``frozen``.

    Markers already in the frozen statement are not reported (they were
    disclosed when the statement was frozen); relation changes are always
    reported because a changed operator is a changed claim.
    """
    declared_markers = _marker_dicts(_WEAKENING_PATTERNS, declared_canonical)
    frozen_markers = _marker_dicts(_WEAKENING_PATTERNS, frozen_canonical)
    frozen_keys = {(marker["kind"], marker["detail"].lower()) for marker in frozen_markers}
    new_markers = [marker for marker in declared_markers
                   if (marker["kind"], marker["detail"].lower()) not in frozen_keys]
    return new_markers + _relation_markers(frozen_canonical, declared_canonical)


def freeze(statement_text: str) -> Dict[str, Any]:
    """Freeze a statement as ``{canonical, sha256, weakening_markers}``.

    A frozen record is the reference for every later :func:`verify`; storing
    it (for example as JSON beside the run) is the caller's responsibility so
    the module itself performs no I/O.
    """
    canonical = canonicalize(statement_text)
    return {
        "canonical": canonical,
        "sha256": _sha256(canonical),
        "weakening_markers": _marker_dicts(_WEAKENING_PATTERNS, canonical),
    }


def _coerce_frozen(frozen: "Mapping[str, Any] | str") -> Dict[str, Any]:
    if isinstance(frozen, str):
        return freeze(frozen)
    if not isinstance(frozen, Mapping):
        raise TypeError("frozen must be a freeze() mapping or a statement string")
    canonical = frozen.get("canonical")
    sha256 = frozen.get("sha256")
    result: Dict[str, Any] = {
        "canonical": canonical,
        "sha256": sha256,
        "weakening_markers": list(frozen.get("weakening_markers") or []),
        "error": None,
    }
    if not isinstance(canonical, str) or not canonical:
        result["error"] = "frozen record has no canonical text"
        return result
    observed = _sha256(canonical)
    if isinstance(sha256, str) and sha256 != observed:
        result["error"] = "frozen record is internally inconsistent (sha256 != sha256(canonical))"
    return result


def _diff_terms(frozen_canonical: str, declared_canonical: str,
                limit: int = 50) -> List[Dict[str, Any]]:
    frozen_tokens = _tokens(frozen_canonical)
    declared_tokens = _tokens(declared_canonical)
    matcher = difflib.SequenceMatcher(a=frozen_tokens, b=declared_tokens,
                                      autojunk=False)
    differences: List[Dict[str, Any]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        differences.append({
            "op": tag,
            "frozen": frozen_tokens[i1:i2][:limit],
            "declared": declared_tokens[j1:j2][:limit],
        })
    return differences


def verify(frozen: "Mapping[str, Any] | str",
           declared_text: str) -> Dict[str, Any]:
    """Compare a declared statement against a frozen record.

    Returns ``{ok, match, diff_terms, frozen_sha256, declared_sha256,
    weakening_markers, new_weakening_markers, reasons}``.  ``match`` is true
    only when the canonical SHA-256 and canonical text are both equal; a
    changed hash can never be accepted as a match.  ``ok`` additionally
    requires that no weakening marker was newly introduced.
    """
    record = _coerce_frozen(frozen)
    canonical = canonicalize(declared_text)
    declared_sha = _sha256(canonical)
    frozen_canonical = record.get("canonical") or ""
    frozen_sha = record.get("sha256")
    if record.get("error") or not isinstance(frozen_sha, str):
        match = False
        reasons = [record.get("error") or "frozen record has no sha256"]
    else:
        match = (frozen_sha == declared_sha) and (frozen_canonical == canonical)
        reasons = [] if match else ["declared statement does not match the frozen statement"]
    new_markers = detect_weakening(frozen_canonical, canonical) if frozen_canonical else []
    if new_markers and match:
        reasons.append("statement matches but newly introduces weakening marker(s): %s"
                       % ", ".join(sorted({marker["kind"] for marker in new_markers})))
    reasons.extend(
        "weakening marker %r near statement" % marker["kind"]
        for marker in new_markers if not match)
    return {
        "ok": match and not new_markers,
        "match": match,
        "diff_terms": _diff_terms(frozen_canonical, canonical),
        "frozen_sha256": frozen_sha,
        "declared_sha256": declared_sha,
        "weakening_markers": new_markers,
        "new_weakening_markers": new_markers,
        "reasons": reasons,
    }


# ---------------------------------------------------------------------------
# Declaration extraction (used by the top-level ``assess`` report)
# ---------------------------------------------------------------------------

_DECLARATION_RE = re.compile(
    r"(?m)^[ \t]*(theorem|lemma|def|abbrev|example|instance)\s+"
    r"([A-Za-z_\u00c0-\uffff][A-Za-z0-9_'\u00c0-\uffff.]*)")


def _statement_end(text: str, start: int) -> int:
    """Find the end of a Lean-shaped declaration's type, not its proof body."""
    depth = 0
    index = start
    length = len(text)
    while index < length:
        char = text[index]
        if char == '"':
            index += 1
            while index < length:
                if text[index] == "\\":
                    index += 2
                    continue
                if text[index] == '"':
                    index += 1
                    break
                index += 1
            continue
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth = max(0, depth - 1)
        elif depth == 0:
            if text.startswith(":=", index):
                return index
            if text.startswith(" where", index) or text.startswith(" by", index):
                return index
            if char == "\n":
                # A new top-level declaration begins at column zero on a later
                # line; stop before it so the proof body is never part of the
                # statement.
                match = _DECLARATION_RE.match(text, index + 1)
                if match:
                    return index
        index += 1
    return length


def extract_declaration(source_text: str, name: str,
                        *, suffix: str = ".lean") -> Dict[str, Any]:
    """Extract the type/statement of declaration ``name`` from Lean-shaped text.

    ``found`` is false when the name is not declared; ``statement_text`` runs
    from the declaration keyword to its top-level ``:=``/``by``/``where``, so
    the proof body is excluded.  This is a lexical helper, not a parser.
    """
    code = "\n".join(_util.code_lines(source_text, suffix))
    text = source_text.replace("\r\n", "\n").replace("\r", "\n")
    for match in _DECLARATION_RE.finditer(code):
        if match.group(2) != name:
            continue
        end = _statement_end(text, match.start())
        statement = text[match.start():end].strip()
        line = text.count("\n", 0, match.start()) + 1
        return {
            "found": True,
            "keyword": match.group(1),
            "name": name,
            "statement_text": statement,
            "line": line,
            "suffix": suffix,
        }
    return {"found": False, "keyword": None, "name": name,
            "statement_text": None, "line": None, "suffix": suffix}


def find_declaration(artifact_dir: "os.PathLike[str] | str",
                     name: str) -> Dict[str, Any]:
    """Locate a declaration across the artifact's formal sources.

    Returns ``{found, path, statement_text, line, candidates, scanned}`` with
    deterministic first-match ordering by relative path.  A declaration found
    in two files is reported with ``candidates`` > 1: that ambiguity is itself
    worth surfacing.
    """
    sources, skipped = _util.iter_text_sources(artifact_dir)
    matches: List[Dict[str, Any]] = []
    for source in sources:
        # Cheap prefilter: the declaration name must appear literally in the
        # source, so a file without that substring cannot declare it.
        if name not in source["text"]:
            continue
        suffix = os.path.splitext(source["rel"])[1].lower()
        extracted = extract_declaration(source["text"], name, suffix=suffix)
        if extracted["found"]:
            extracted["path"] = source["rel"]
            matches.append(extracted)
    if not matches:
        return {"found": False, "path": None, "statement_text": None,
                "line": None, "candidates": 0, "scanned": len(sources),
                "skipped": skipped}
    first = dict(matches[0])
    first["candidates"] = len(matches)
    first["scanned"] = len(sources)
    first["skipped"] = skipped
    return first
