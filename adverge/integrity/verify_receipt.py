"""What the verifier read, measured instead of asserted.

`agent_membership.verify_command` is one shell command. The engine ran it and
kept `returncode == 0`; the command's output was discarded, and the run recorded
"verified". A command that checks a fixture, a regex it wrote itself, or `exit 0`
is indistinguishable from one that read the artifact — which is the failure the
PART 418 record exists for: a self-signed "verification is done and everything
checks out".

The receipt closes it without asking the verifier what it thinks. A command that
means to have read an artifact prints, on its own line:

    VERIFIED: drafts/r1-generate-pi.md 9f2c…(64 hex)

The runner accepts the line only when the path resolves inside the task
directory, the file exists now, and its SHA-256 is the digest printed. A digest
over an artifact cannot be produced without reading its bytes, so an accepted
receipt is evidence of a read; `bound` is true only when one of those reads is a
file this run produced (a draft or the final artifact). An exit 0 with no bound
receipt is `unbound_verifier`: the command passed without touching the work.

The receipt is not a proof of judgement. A verifier can read the bytes, print
their digest and return 0 without evaluating anything. What the receipt removes
is the cheaper claim — that a command which never opened the file verified it.
The mutation control that would test judgement (run the command against a
corrupted copy and require failure) is stated as open in `docs/OPEN_GAPS.md`,
because it spends a second spawn per round and changes what a verifier is
allowed to be.

Stdlib only. No model, no clock, no filesystem write.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Sequence

from adverge.integrity.harness_trust import file_digest

RECEIPT_PREFIX = "VERIFIED:"
#: The smallest verify command that satisfies the contract: one receipt per draft
#: in the task directory, with the digest `sha256sum` computes from the bytes.
#: It is exported so the docs, the error message and the tests name one command,
#: and an operator has something to paste that is known to pass.
RECEIPT_COMMAND = ('for f in drafts/*.md; do '
                   'echo "VERIFIED: $f $(sha256sum "$f" | cut -d" " -f1)"; '
                   'done')
#: A verifier that prints more receipts than this is not enumerating artifacts.
MAX_RECEIPTS = 200
#: The only digest length accepted. A short prefix is not a receipt: 12 hex
#: characters of a 32-byte digest are a 48-bit collision target.
DIGEST_CHARS = 64
_DIGEST = re.compile(r"^[0-9a-fA-F]{%d}$" % DIGEST_CHARS)


def lines(stdout: Any) -> List[str]:
    """The candidate receipt lines, in order, bounded."""
    found: List[str] = []
    for raw in str(stdout or "").splitlines():
        line = raw.strip()
        if not line.startswith(RECEIPT_PREFIX):
            continue
        found.append(line)
        if len(found) >= MAX_RECEIPTS:
            break
    return found


def assess(stdout: Any, root: Any,
           artifacts: Iterable[Any] = ()) -> Dict[str, Any]:
    """Validate the receipts a verifier printed against the files on disk.

    `root` is the directory the command ran in. `artifacts` are the files this
    run produced; `bound` is true only when an accepted receipt names one of
    them, because a receipt for a file the verifier brought with it proves a
    read of the verifier's own input, not of the work.
    """
    base = Path(root).resolve()
    #: An artifact is usually a file. A caller that owns a whole tree (the
    #: sequential chain verifies inside a step worktree) passes the directory and
    #: every file under it counts: a receipt for a file in the tree proves the
    #: verifier read the tree it was asked to verify, not a fixture of its own.
    wanted_files = set()
    wanted_dirs = []
    for item in artifacts or ():
        resolved = Path(item).resolve()
        if resolved.is_dir():
            wanted_dirs.append(resolved)
        else:
            wanted_files.add(resolved)
    accepted: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    seen: set = set()
    for line in lines(stdout):
        body = line[len(RECEIPT_PREFIX):].strip()
        parts = body.split()
        if len(parts) != 2:
            rejected.append({"line": line[:200],
                             "reason": "expected `VERIFIED: <path> <sha256>`"})
            continue
        raw_path, claimed = parts
        if not _DIGEST.match(claimed):
            rejected.append({"line": line[:200],
                             "reason": "digest is not %d hex characters" % DIGEST_CHARS})
            continue
        candidate = Path(raw_path)
        target = (candidate if candidate.is_absolute() else base / candidate)
        try:
            resolved = target.resolve()
            resolved.relative_to(base)
        except (OSError, ValueError):
            rejected.append({"line": line[:200],
                             "reason": "path is outside the task directory"})
            continue
        if not resolved.is_file():
            rejected.append({"line": line[:200], "reason": "file does not exist"})
            continue
        actual = file_digest(resolved)
        if not actual:
            rejected.append({"line": line[:200], "reason": "file is unreadable"})
            continue
        if actual.lower() != claimed.lower():
            rejected.append({"line": line[:200],
                             "reason": "digest does not match the file on disk"})
            continue
        key = str(resolved)
        if key in seen:
            # Two receipts for one file are one read. Deduplicate so a verifier
            # cannot inflate the count it reports.
            continue
        seen.add(key)
        accepted.append({"path": str(resolved.relative_to(base)),
                         "sha256": actual})

    def _bound(path: Path) -> bool:
        if path in wanted_files:
            return True
        return any(path == folder or folder in path.parents
                   for folder in wanted_dirs)

    bound = any(_bound((base / row["path"]).resolve()) for row in accepted)
    return {"configured": True,
            "receipts": len(accepted),
            "accepted": accepted[:MAX_RECEIPTS],
            "rejected": rejected[:MAX_RECEIPTS],
            "artifacts": len(wanted_files) + len(wanted_dirs),
            "bound": bool(bound),
            "reason": _reason(accepted, rejected,
                              len(wanted_files) + len(wanted_dirs), bound)}


def _reason(accepted: Sequence[Mapping[str, Any]],
            rejected: Sequence[Mapping[str, Any]],
            artifact_count: int, bound: bool) -> str:
    if bound:
        return "%d receipt(s) matched a file this run produced" % len(accepted)
    if not artifact_count:
        return "this run produced no artifact for the verifier to read"
    if not accepted and not rejected:
        return ("the verifier printed no `VERIFIED:` line; an exit code alone "
                "does not say what it read")
    if not accepted:
        return rejected[0]["reason"] if rejected else "no accepted receipt"
    return ("%d receipt(s) accepted, none for an artifact this run produced"
            % len(accepted))


def explain() -> str:
    """The sentence an operator reads when the gate fires."""
    return ("have the verify command print `VERIFIED: <path> <sha256>` for each "
            "artifact it read, with the path relative to the task directory; an "
            "exit code alone does not say what was read. The shipped command is: "
            + RECEIPT_COMMAND)

