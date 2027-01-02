"""Generator axiom-receipt contract for proof-shaped research tasks.

The assurance library could already *find* a ``#print axioms`` line in an
artifact, but nothing told a generator that it had to emit one, and nothing
distinguished a real receipt (the command plus the output Lean printed) from a
merely present command line or a receipt for a different theorem.  This module
closes that open item additively:

* :data:`PROOF_RECEIPT_MARKER` and :func:`parse_axiom_receipts` parse Lean's
  standard ``#print axioms`` output — ``'foo' depends on axioms: [a, b]`` and
  ``'foo' does not depend on any axioms`` — including a bracketed axiom list
  that Lean wrapped over several lines.  Lines that look like receipt output
  but do not parse are kept under ``unparsed`` instead of being dropped.
* :func:`contract_text` is the exact instruction block a generator receives:
  emit ``#print axioms <main theorem>`` in the final artifact together with its
  verbatim output, and submit no weaker claim.
* :func:`require_receipt` checks a proof-shaped artifact set against the
  contract: a missing receipt for the declared main theorem is a blocker, a
  receipt for another theorem does not satisfy it, a receipt that reports a
  disallowed axiom (``sorryAx``, ``Lean.ofReduceBool``,
  ``Lean.trustCompiler``) is a blocker, and — only when the caller supplies the
  expected statement — the artifact must declare exactly one theorem with the
  main theorem's name whose frozen statement hash matches
  (:mod:`adverge.assurance.statement_fidelity`).

What this proves and what it does not
-------------------------------------
A clean report is evidence that the artifact text carries a receipt-shaped
``#print axioms`` output naming the declared main theorem, that the receipt
does not report one of the declared disallowed axioms, and (when a statement
was supplied) that the declaration is textually the expected statement.  It is
**not** evidence that the receipt was freshly produced, that the command was
actually executed, that the artifact was built, that the kernel accepted it, or
that the theorem is true.  A pasted or invented receipt is not detectable
lexically; only an independent replay
(:mod:`adverge.assurance.recheck`, :mod:`adverge.assurance.second_checker`)
binds the output to a checker run.  Receipt != truth, and receipt != "no
axioms" either: the report states which axioms were *reported*.

Limits
------
* Parsing is lexical over text.  It understands Lean's documented
  ``#print axioms`` console forms; it does not execute Lean and it does not
  follow namespaces or imports.  The short-name tolerance (``Main.main_thm``
  matches ``main_thm``) is the same one :mod:`adverge.assurance.proof_manifest`
  uses and cannot distinguish two same-named theorems in different namespaces.
* The artifact reader follows the package traversal rules
  (:mod:`adverge.assurance._util`): formal sources plus a small set of
  receipt-text suffixes, bounded reads, no symlink following, no network, no
  writes.
* "Proof-shaped" is formal-source presence, exactly like the assurance gate:
  a task that calls itself a proof but supplies no readable formal source is
  not gated here (the pipeline gate reports its own ``no_formal_artifact``
  state).
"""

from __future__ import annotations

import os
import re
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from . import _util, statement_fidelity

#: The literal command marker a generator must emit.  Kept as a constant so a
#: caller can assert against the contract without re-spelling the command.
PROOF_RECEIPT_MARKER = "#print axioms"

#: Axioms a "no assumptions" claim may never rest on.  ``sorryAx`` is what Lean
#: prints for a ````sorry````-backed proof; the other two are Lean trust
#: axioms that move the burden outside the kernel.  The set is declared,
#: configurable per call, and reported in every result.
DEFAULT_DISALLOWED_AXIOMS: Tuple[str, ...] = (
    "sorryAx",
    "Lean.ofReduceBool",
    "Lean.trustCompiler",
)

#: Extra text suffixes read for receipt *output* (a generator may paste the
#: ``#print axioms`` stdout into a side file instead of the .lean source).  The
#: formal extensions themselves are always read.
RECEIPT_TEXT_EXTENSIONS: Tuple[str, ...] = (".txt", ".log", ".out", ".stdout")

#: Lean prints ``#print axioms`` output as one of these two forms.  The
#: theorem name is matched non-greedily up to the closing quote followed by the
#: keyword, so Lean identifier primes (``foo'``) survive into the name.
_AXIOM_OUTPUT_RE = re.compile(
    r"^\s*'(?P<theorem>.+?)'\s+"
    r"(?:(?P<negative>does not depend on any axioms)"
    r"|(?P<positive>depends on axioms)\b"
    r"(?:\s*:\s*(?P<body>.*))?)\s*$")

#: An emitted ``#print axioms <name>`` command (not output).
_COMMAND_RE = re.compile(r"#\s*print\s+axioms\b(?:\s+([^\s]+))?")

#: Cap on lines joined while recovering a wrapped bracketed axiom list.
_MAX_CONTINUATION_LINES = 40

#: Questions this contract does not answer; copied into every result so a
#: clean check cannot be read as a correctness proof.
NOT_CHECKED: Tuple[str, ...] = (
    "execution of the '#print axioms' command (the receipt text is read, not run)",
    "whether the receipt was produced from this artifact or pasted/invented",
    "kernel replay / export checking (external Lean toolchain required)",
    "build/compiler acceptance of the artifact",
    "mathematical correctness of the theorem",
    "namespace identity beyond the shared lexical short-name rule",
)


class GeneratorContractError(ValueError):
    """A caller error: no theorem name, or an unsupported artifact shape."""


def _norm_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _looks_like_receipt_output(stripped: str) -> bool:
    """True for a line that is receipt-shaped even if it did not parse."""
    if not stripped:
        return False
    lowered = stripped.lower()
    if stripped[0] in ("'", '"'):
        return True
    return "depends on axi" in lowered or "does not depend" in lowered


def parse_axiom_receipts(text: str) -> Dict[str, Any]:
    """Parse Lean ``#print axioms`` output from ``text``.

    Returns::

        {
          "receipts": [{"theorem", "axioms", "line", "verbatim"}],
          "commands": [{"theorem", "line", "verbatim"}],
          "unparsed": [{"line", "text", "reason"}],
          "lines": int,
        }

    ``receipts`` carries one record per parsed output; ``axioms`` is a list of
    the names inside ``[...]`` and ``[]`` for the "does not depend on any
    axioms" form.  ``commands`` records emitted ``#print axioms <name>`` lines
    so a caller can tell "the command is there but the output is missing" from
    "no receipt at all".  Lines that look like receipt output but do not parse
    are kept in ``unparsed`` with their 1-based line number and a reason;
    unrelated prose is ignored rather than mislabelled.

    A bracketed axiom list that Lean wrapped over several lines is joined up to
    :data:`_MAX_CONTINUATION_LINES` lines; an unterminated list is unparsed,
    not silently truncated into a partial axiom set.
    """
    if not isinstance(text, str):
        raise TypeError("parse_axiom_receipts() text must be a string")
    lines = _norm_newlines(text).split("\n")
    receipts: List[Dict[str, Any]] = []
    commands: List[Dict[str, Any]] = []
    unparsed: List[Dict[str, Any]] = []

    index = 0
    while index < len(lines):
        raw = lines[index]
        line_no = index + 1
        for match in _COMMAND_RE.finditer(raw):
            name = (match.group(1) or "").strip()
            commands.append({"theorem": name or None, "line": line_no,
                             "verbatim": raw.strip()})
        match = _AXIOM_OUTPUT_RE.match(raw)
        if match is None:
            if _looks_like_receipt_output(raw.strip()):
                unparsed.append({
                    "line": line_no,
                    "text": raw.strip(),
                    "reason": "not a recognised '#print axioms' output form",
                })
            index += 1
            continue

        theorem = match.group("theorem")
        verbatim_lines = [raw.strip()]
        if match.group("negative"):
            receipts.append({
                "theorem": theorem,
                "axioms": [],
                "line": line_no,
                "verbatim": raw.strip(),
            })
            index += 1
            continue

        # "depends on axioms: [...]": Lean may wrap the list onto later lines.
        body = match.group("body") or ""
        end = index
        while "]" not in body and end + 1 < len(lines) \
                and (end - index) < _MAX_CONTINUATION_LINES:
            following = lines[end + 1].strip()
            if _AXIOM_OUTPUT_RE.match(following):
                # A new receipt output starts here: the previous list is
                # unterminated, not continued into the next record.
                break
            end += 1
            body += " " + following
            verbatim_lines.append(following)
        if "[" in body and "]" in body:
            inner = body[body.index("[") + 1:body.rindex("]")]
            axioms = [part.strip().strip("'\"") for part in inner.split(",")]
            axioms = [axiom for axiom in axioms if axiom]
            if any("<" in axiom or ">" in axiom for axiom in axioms):
                # A placeholder copied from the contract's example line is not
                # a receipt; recording it as parsed would manufacture evidence.
                unparsed.append({
                    "line": line_no,
                    "text": "\n".join(verbatim_lines),
                    "reason": ("axiom list is a placeholder (angle-bracketed), "
                               "not executed '#print axioms' output"),
                })
            else:
                receipts.append({
                    "theorem": theorem,
                    "axioms": axioms,
                    "line": line_no,
                    "verbatim": "\n".join(verbatim_lines),
                })
        else:
            unparsed.append({
                "line": line_no,
                "text": "\n".join(verbatim_lines),
                "reason": ("depends-on-axioms output has no terminated "
                           "bracketed axiom list"),
            })
        index = end + 1

    return {
        "receipts": receipts,
        "commands": commands,
        "unparsed": unparsed,
        "lines": len(lines),
    }


# ---------------------------------------------------------------------------
# Artifact coercion
# ---------------------------------------------------------------------------

def _suffix(path: str) -> str:
    return os.path.splitext(str(path))[1].lower()


def _coerce_artifacts(artifacts: Any) -> Tuple[List[Dict[str, str]],
                                                List[Dict[str, str]],
                                                List[Dict[str, str]]]:
    """Normalise ``artifacts`` to ``(sources, formal_paths, skipped)``.

    Accepted shapes: a directory path (read with the package's bounded,
    symlink-safe traversal), a single text file path, a mapping of
    ``path -> text``, or an iterable of ``(path, text)`` pairs / mappings with
    ``path`` (or ``name``) and ``text``.  Source paths are POSIX-relative where
    the caller gave a path; the returned ``formal_paths`` names the sources that
    carry a formal extension (directory input only, used for the proof-shape
    test and the statement hook).  Nothing is written.
    """
    skipped: List[Dict[str, str]] = []
    if isinstance(artifacts, Mapping):
        sources: List[Dict[str, str]] = []
        for key in sorted(artifacts, key=str):
            value = artifacts[key]
            if isinstance(value, bytes):
                value = value.decode("utf-8", "replace")
            if not isinstance(value, str):
                raise GeneratorContractError(
                    "artifact %r must map to text, not %s"
                    % (str(key), type(value).__name__))
            sources.append({"path": str(key), "text": value})
        return sources, [source["path"] for source in sources], skipped

    if isinstance(artifacts, (str, bytes, os.PathLike)):
        target = os.fspath(artifacts)
        if isinstance(target, bytes):
            target = target.decode("utf-8", "replace")
        if os.path.isdir(target):
            extensions = tuple(_util.FORMAL_EXTENSIONS) + RECEIPT_TEXT_EXTENSIONS
            read, skipped = _util.iter_text_sources(target, extensions=extensions)
            sources = [{"path": source["rel"], "text": source["text"]}
                       for source in read]
            formal = [source["path"] for source in sources
                      if _suffix(source["path"]) in _util.FORMAL_EXTENSIONS]
            return sources, formal, skipped
        if os.path.isfile(target):
            text, reason = _util.read_text_capped(target)
            if text is None:
                skipped.append({"path": os.path.basename(target),
                                "reason": reason or "unreadable"})
                return [], [], skipped
            rel = os.path.basename(target)
            return [{"path": rel, "text": text}], [rel], skipped
        raise FileNotFoundError("artifact path does not exist: %s" % target)

    if isinstance(artifacts, Iterable) and not isinstance(artifacts, (str, bytes)):
        sources = []
        for entry in artifacts:
            if isinstance(entry, Mapping):
                path = entry.get("path") or entry.get("name")
                text = entry.get("text")
            elif isinstance(entry, (list, tuple)) and len(entry) == 2:
                path, text = entry
            else:
                raise GeneratorContractError(
                    "artifact entries must be (path, text) pairs or mappings "
                    "with 'path'/'name' and 'text'")
            if not isinstance(path, str) or not path:
                raise GeneratorContractError("artifact entry has no path/name")
            if isinstance(text, bytes):
                text = text.decode("utf-8", "replace")
            if not isinstance(text, str):
                raise GeneratorContractError(
                    "artifact %r must carry text" % path)
            sources.append({"path": path, "text": text})
        return sources, [source["path"] for source in sources], skipped

    raise GeneratorContractError(
        "artifacts must be a directory, a file, a path->text mapping or "
        "an iterable of (path, text) pairs")


# ---------------------------------------------------------------------------
# Contract text
# ---------------------------------------------------------------------------

def contract_text(main_theorem: str) -> str:
    """The exact instruction block a generator receives for a declared theorem.

    ``main_theorem`` is the declaration name whose receipt must be emitted (a
    non-empty declaration name; ``None``/blank is a caller error).  The block
    is deterministic, depends only on the theorem name, and names both accepted
    output forms.  It is appended to the GENERATE prompt only when a task
    declares a main theorem, so a task that declares none is byte-identical to
    the prompt built before this contract existed.
    """
    theorem = _require_theorem(main_theorem)
    return (
        "AXIOM RECEIPT CONTRACT (required for this task)\n"
        "\n"
        "Main theorem: `%(theorem)s`\n"
        "\n"
        "Before you return, the final artifact must contain this command:\n"
        "\n"
        "  %(marker)s %(theorem)s\n"
        "\n"
        "and the verbatim output of running that command, in one of these two\n"
        "forms (paste it into the artifact or a side file beside it):\n"
        "\n"
        "  '<theorem>' depends on axioms: [<comma-separated axiom names>]\n"
        "  '<theorem>' does not depend on any axioms\n"
        "\n"
        "The '<theorem>' in those forms is the main theorem's name; the example\n"
        "lines above are shapes, not receipts to copy.\n"
        "\n"
        "Hard rules:\n"
        "- The command line alone is not a receipt: include the output it printed.\n"
        "- A receipt for any other theorem does not satisfy this contract.\n"
        "- Do not claim \"no axioms\", \"no assumptions\", \"axiom-free\" or\n"
        "  \"without sorry\" unless the output above for `%(theorem)s` says so.\n"
        "- A receipt that reports sorryAx, Lean.ofReduceBool or Lean.trustCompiler\n"
        "  is a disallowed-axiom finding, not a clean claim.\n"
        "- Do not submit a weaker claim: an unexecuted command, a receipt for a\n"
        "  different theorem, or a prose summary is refused.\n"
        "\n"
        "The receipt is evidence about the axioms Lean reports for this theorem.\n"
        "It is not proof that the theorem is correct; the statement, the build\n"
        "and the kernel check are separate layers.\n"
        % {"theorem": theorem, "marker": PROOF_RECEIPT_MARKER}
    )


# ---------------------------------------------------------------------------
# The contract check
# ---------------------------------------------------------------------------

def _require_theorem(main_theorem: Any) -> str:
    """Return the stripped theorem name or raise a caller error."""
    if not isinstance(main_theorem, str) or not main_theorem.strip():
        raise GeneratorContractError(
            "main_theorem must be a non-empty declaration name")
    return main_theorem.strip()


def _short_name(name: str) -> str:
    return str(name).strip().split(".")[-1]


def _names_match(left: Any, right: str) -> bool:
    """Declaration-name equivalence shared with ``proof_manifest``.

    Exact match, or the same final dot-separated segment.  The short-name
    tolerance lets a namespace-qualified Lean print of ``Main.main_thm`` match
    the caller's ``main_thm``; the documented cost is that two same-named
    declarations in different namespaces are indistinguishable lexically.
    """
    if not isinstance(left, str) or not left.strip():
        return False
    left_name = left.strip()
    if left_name == right:
        return True
    left_short = _short_name(left_name)
    right_short = _short_name(right)
    return bool(left_short) and left_short == right_short


def _is_disallowed_axiom(axiom: Any, disallowed: Sequence[str]) -> Optional[str]:
    """Return the declared disallowed name that matches ``axiom``, else None."""
    if not isinstance(axiom, str) or not axiom.strip():
        return None
    observed = axiom.strip()
    observed_lower = observed.lower()
    observed_short = _short_name(observed).lower()
    for declared in disallowed:
        declared_lower = str(declared).strip().lower()
        if observed_lower == declared_lower:
            return declared
        if observed_short == _short_name(str(declared)).lower():
            return declared
    return None


def _add_blocker(report: Dict[str, Any], kind: str, message: str,
                 **extra: Any) -> None:
    blocker = {"kind": kind, "message": message}
    blocker.update(extra)
    report["blockers"].append(blocker)
    if message not in report["reasons"]:
        report["reasons"].append(message)


def _declarations(sources: Sequence[Mapping[str, str]],
                  name: str) -> List[Dict[str, Any]]:
    """Every declaration named ``name`` across ``sources`` (deterministic order)."""
    found: List[Dict[str, Any]] = []
    for source in sources:
        text = source["text"]
        # Cheap prefilter: the declaration name must appear literally.
        if name not in text:
            continue
        extracted = statement_fidelity.extract_declaration(
            text, name, suffix=_suffix(source["path"]) or ".lean")
        if extracted.get("found"):
            extracted = dict(extracted)
            extracted["path"] = source["path"]
            found.append(extracted)
    return found


def _check_statement(report: Dict[str, Any], theorem: str,
                     formal_sources: Sequence[Mapping[str, str]],
                     expected_statement: Any) -> None:
    """Enforce "exactly one theorem with that name" + frozen hash equality."""
    if isinstance(expected_statement, str):
        if not expected_statement.strip():
            raise GeneratorContractError(
                "expected_statement must be a non-empty statement string or a "
                "freeze() mapping")
        reference: Any = expected_statement
    elif isinstance(expected_statement, Mapping):
        reference = dict(expected_statement)
    else:
        raise GeneratorContractError(
            "expected_statement must be a statement string or a freeze() "
            "mapping, not %s" % type(expected_statement).__name__)

    matches = _declarations(formal_sources, theorem)
    report["statement"] = {
        "main_theorem": theorem,
        "declarations": len(matches),
        "paths": [match.get("path") for match in matches],
        "match": None,
        "ok": False,
        "frozen_sha256": None,
        "declared_sha256": None,
        "reasons": [],
    }
    if not matches:
        message = ("main theorem %r was not declared in the proof-shaped "
                   "artifact sources, so the expected statement cannot be "
                   "compared" % theorem)
        report["statement"]["reasons"] = [message]
        _add_blocker(report, "statement_not_found", message)
        return
    if len(matches) > 1:
        paths = ", ".join(str(match.get("path")) for match in matches)
        message = ("main theorem %r is declared %d times (%s); the contract "
                   "requires exactly one theorem with that name"
                   % (theorem, len(matches), paths))
        report["statement"]["reasons"] = [message]
        _add_blocker(report, "statement_ambiguous", message,
                     paths=[match.get("path") for match in matches])
        return
    located = matches[0]
    keyword = located.get("keyword")
    if keyword not in ("theorem", "lemma"):
        message = ("the declaration named %r is a %r, not a theorem/lemma; the "
                   "contract requires the main theorem declaration"
                   % (theorem, keyword))
        report["statement"]["keyword"] = keyword
        report["statement"]["reasons"] = [message]
        _add_blocker(report, "statement_not_a_theorem", message,
                     path=located.get("path"), line=located.get("line"))
        return

    verdict = statement_fidelity.verify(reference, located.get("statement_text") or "")
    report["statement"].update({
        "keyword": keyword,
        "path": located.get("path"),
        "line": located.get("line"),
        "candidates": 1,
        "match": bool(verdict.get("match")),
        "ok": bool(verdict.get("ok")),
        "frozen_sha256": verdict.get("frozen_sha256"),
        "declared_sha256": verdict.get("declared_sha256"),
        "weakening_markers": list(verdict.get("weakening_markers") or []),
        "diff_terms": list(verdict.get("diff_terms") or []),
        "reasons": list(verdict.get("reasons") or []),
    })
    if not verdict.get("ok"):
        reasons = list(verdict.get("reasons") or [])
        message = ("the artifact's declaration of %r does not match the frozen "
                   "expected statement" % theorem)
        if reasons:
            message += ": " + "; ".join(str(reason) for reason in reasons)
        _add_blocker(report, "statement_mismatch", message,
                     path=located.get("path"), line=located.get("line"),
                     frozen_sha256=verdict.get("frozen_sha256"),
                     declared_sha256=verdict.get("declared_sha256"))


def require_receipt(
    main_theorem: Optional[str],
    artifacts: Any,
    *,
    expected_statement: Any = None,
    disallowed_axioms: Sequence[str] = DEFAULT_DISALLOWED_AXIOMS,
) -> Dict[str, Any]:
    """Check that an artifact set satisfies the generator receipt contract.

    ``main_theorem`` is the declared main theorem (``None``/blank is itself a
    blocker: a required receipt has nothing to match).  ``artifacts`` is a
    directory, a text file, a ``path -> text`` mapping, or an iterable of
    ``(path, text)`` pairs.  ``expected_statement``, when supplied, is the
    statement the theorem must declare: a statement string or a
    :func:`adverge.assurance.statement_fidelity.freeze` mapping.  The artifact
    must then declare exactly one theorem (or lemma) with that name whose
    frozen statement hash and canonical text match it.

    Returns::

        {
          "ok": bool,                    # no blockers
          "main_theorem": str | None,
          "proof_shaped": bool,          # readable formal source files exist
          "receipts": [{"theorem", "axioms", "line", "path", "verbatim"}],
          "commands": [{"theorem", "line", "path", "verbatim"}],
          "missing": [{"theorem", "reason"}],
          "blockers": [{"kind", "message", ...}],
          "reasons": [str],              # one per blocker, de-duplicated
          "unparsed": [...],             # receipt-shaped lines that did not parse
          "statement": {...} | None,     # when expected_statement was supplied
          "sources": [path],
          "skipped": [...],
          "disallowed_axioms": [str],
          "not_checked": [str],
        }

    A non-proof-shaped artifact set (no readable formal source) is **not**
    failed: the receipt contract applies to proof-shaped tasks, and the caller
    (the pipeline gate) only requires it once formal sources were found.  A
    receipt for another theorem never satisfies the main theorem; a receipt
    reporting a declared disallowed axiom is a blocker.
    """
    theorem: Optional[str] = None
    if isinstance(main_theorem, str) and main_theorem.strip():
        theorem = main_theorem.strip()
    disallowed = tuple(str(name) for name in (disallowed_axioms or ()))
    report: Dict[str, Any] = {
        "ok": False,
        "main_theorem": theorem,
        "proof_shaped": False,
        "receipts": [],
        "commands": [],
        "missing": [],
        "blockers": [],
        "reasons": [],
        "unparsed": [],
        "statement": None,
        "sources": [],
        "skipped": [],
        "disallowed_axioms": list(disallowed),
        "not_checked": list(NOT_CHECKED),
    }
    if theorem is None:
        _add_blocker(report, "main_theorem_missing",
                     "an axiom receipt is required but no main theorem was "
                     "declared; there is nothing for '#print axioms' to name")
        return report

    sources, formal_paths, skipped = _coerce_artifacts(artifacts)
    report["sources"] = [source["path"] for source in sources]
    report["skipped"] = skipped
    report["proof_shaped"] = bool(formal_paths)
    formal_set = set(formal_paths)
    formal_sources = [source for source in sources
                      if source["path"] in formal_set]

    for source in sources:
        parsed = parse_axiom_receipts(source["text"])
        for receipt in parsed["receipts"]:
            record = dict(receipt)
            record["path"] = source["path"]
            report["receipts"].append(record)
        for command in parsed["commands"]:
            record = dict(command)
            record["path"] = source["path"]
            report["commands"].append(record)
        for entry in parsed["unparsed"]:
            record = dict(entry)
            record["path"] = source["path"]
            report["unparsed"].append(record)

    if expected_statement is not None:
        _check_statement(report, theorem, formal_sources, expected_statement)

    matched = [receipt for receipt in report["receipts"]
               if _names_match(receipt.get("theorem"), theorem)]

    if not report["proof_shaped"] and expected_statement is None:
        report["ok"] = True
        report["reasons"].append(
            "no readable formal source files were supplied; the generator "
            "receipt contract applies only to proof-shaped artifacts")
        return report

    if not matched:
        other_theorems = sorted({
            str(receipt.get("theorem"))
            for receipt in report["receipts"]
            if isinstance(receipt.get("theorem"), str)
            and receipt.get("theorem") != theorem
        })
        commands_for_theorem = [
            command for command in report["commands"]
            if _names_match(command.get("theorem"), theorem)
        ]
        if commands_for_theorem:
            reason = (
                "the artifact emits '#print axioms %s' but carries no receipt "
                "output for it; the command line alone is not a receipt (the "
                "expected output is \"'%s' does not depend on any axioms\" or "
                "\"'%s' depends on axioms: [...]\")"
                % (theorem, theorem, theorem))
        elif other_theorems:
            reason = (
                "no '#print axioms %s' receipt output was found; the only "
                "receipt(s) are for other theorem(s): %s. A receipt for "
                "another theorem does not satisfy the declared main theorem"
                % (theorem, ", ".join(other_theorems)))
        else:
            reason = ("no '#print axioms %s' receipt output was found in the "
                      "artifact" % theorem)
        report["missing"].append({"theorem": theorem, "reason": reason})
        _add_blocker(report, "axiom_receipt_missing", reason)
        return report

    disallowed_hits: List[Dict[str, Any]] = []
    for receipt in matched:
        for axiom in receipt.get("axioms") or []:
            declared = _is_disallowed_axiom(axiom, disallowed)
            if declared is not None:
                disallowed_hits.append({"axiom": axiom,
                                        "declared": declared,
                                        "receipt": receipt})
    seen: set = set()
    for hit in disallowed_hits:
        key = (hit["axiom"], hit["receipt"].get("path"), hit["receipt"].get("line"))
        if key in seen:
            continue
        seen.add(key)
        _add_blocker(
            report, "disallowed_axiom",
            "the receipt for %r reports disallowed axiom %r (%s:%s); a claim "
            "of no assumptions cannot rest on it (disallowed set: %s)"
            % (theorem, hit["axiom"], hit["receipt"].get("path"),
               hit["receipt"].get("line"), ", ".join(disallowed)),
            axiom=hit["axiom"], path=hit["receipt"].get("path"),
            line=hit["receipt"].get("line"))

    distinct_sets = {tuple(sorted(receipt.get("axioms") or []))
                     for receipt in matched}
    if len(distinct_sets) > 1:
        _add_blocker(
            report, "conflicting_receipts",
            "the artifact carries %d receipts for %r whose axiom lists "
            "disagree: %s"
            % (len(matched), theorem,
               " vs ".join(str(sorted(items)) for items in sorted(distinct_sets))))

    report["ok"] = not report["blockers"]
    return report
