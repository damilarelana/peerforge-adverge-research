#!/usr/bin/env python3
"""`agents.yaml` as a readable surface, and a safe way to create the first one.

PART 325 shipped `agents.example.yaml` and said, in §325.12.1, that the file is
edited by hand. That was honest and it was still a dead end: the GUI could say
"agent not declared" and offer no next step, and the template's own words ("copy
it, rename it") named a shell command the page never showed.

Two operations, with a deliberate asymmetry:

*   **Read.** `status()` returns every declared entry with the reason it is
    unavailable, the file the registry actually loaded, and the template's path.
    A malformed file is reported as an error string, never a 500: a status route
    that crashes on the file it describes is useless exactly when it is needed.
*   **Create, never rewrite.** `init()` copies the template to `agents.yaml` only
    when `agents.yaml` does not exist. It is `O_EXCL`, so two clicks cannot
    produce two files, and it is byte-identical to the template, so the comments
    that explain `command_env` survive. Once the file exists this module refuses:
    a YAML round-trip through a parser would delete those comments, and a writer
    that silently reformats the file explaining the writer is worse than no
    writer. The refusal names the reason and sends the operator to the file.

Both paths share the provider writer's ledger, so one install has one audit trail
rather than two files with two notions of "when it changed".
"""

from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path
from typing import Any, Dict, Optional

from adverge.agents.registry import AgentRegistry, RegistryError, load_registry
from adverge.paths import app_root, checkout_root
from adverge.config.write import ConfigError, append_receipt

ROOT = app_root()
AGENTS_NAME = "agents.yaml"
TEMPLATE_NAME = "agents.example.yaml"


def _base(root: Optional[str | Path]) -> Path:
    """Where `agents.yaml` is written and read.

    A packaged install keeps it beside the writable configuration (the wrapper
    sets ADVERGE_CONFIG to the state directory); a source checkout keeps the
    historical repository root. The template may stay in the read-only install
    tree, so `_template` falls back to it.
    """
    if root is not None:
        return Path(root)
    override = os.environ.get("ADVERGE_CONFIG", "").strip()
    if override:
        candidate = Path(override).expanduser()
        return (candidate if candidate.is_absolute() else ROOT / candidate).parent
    # A source checkout keeps `agents.yaml` at the repository root; an installed
    # tree falls back to the app root (where `checkout_root()` resolves to).
    return checkout_root()


def _template(base: Path, supplied: Optional[str | Path] = None) -> Path:
    if supplied is not None:
        return Path(supplied)
    beside = base / TEMPLATE_NAME
    if beside.exists():
        return beside
    in_checkout = checkout_root() / TEMPLATE_NAME
    if in_checkout.exists():
        return in_checkout
    packaged = ROOT / "adverge" / "agents.yaml.example"
    if packaged.exists():
        return packaged
    return ROOT / TEMPLATE_NAME


def _entries(registry: AgentRegistry) -> list[dict[str, Any]]:
    return [spec.to_dict() for spec in registry.specs()]


def status(root: Optional[str | Path] = None) -> Dict[str, Any]:
    """Everything the page needs to describe the registry without guessing.

    `source` is the file the loader used (`""` when there is none,
    `config:agents` when the entries come from the configuration), so "not
    declared" and "declared but unavailable" are different sentences rather than
    one empty table.
    """
    base = _base(root)
    agents_path = base / AGENTS_NAME
    template_path = _template(base)
    error = ""
    entries: list[dict[str, Any]] = []
    source = ""
    try:
        registry = load_registry(root=base)
        source = registry.source
        entries = _entries(registry)
    except (RegistryError, ValueError, OSError, UnicodeDecodeError) as exc:
        # A status surface reports the defect it finds. Raising here would turn a
        # one-line YAML mistake into an empty page with a stack trace in a log.
        error = str(exc)
    available = [entry for entry in entries if entry.get("available")]
    return {
        "root": str(base),
        "agents_path": str(agents_path),
        "exists": agents_path.exists(),
        "template": {"path": str(template_path), "exists": template_path.exists()},
        "source": source,
        "origin": ("file" if source and not source.startswith("config:")
                   else ("config" if source else "none")),
        "entries": entries,
        "error": error,
        "totals": {"declared": len(entries), "available": len(available),
                   "unavailable": len(entries) - len(available)},
    }


def init(dest: Optional[str | Path] = None,
         template: Optional[str | Path] = None,
         ledger_path: Optional[str | Path] = None,
         root: Optional[str | Path] = None) -> Dict[str, Any]:
    """Create `agents.yaml` from the template. Refuses if it already exists."""
    base = _base(root)
    target = Path(dest) if dest is not None else base / AGENTS_NAME
    source = _template(base, template)
    if target.exists():
        raise ConfigError("already_exists", {
            "agents": ("%s already exists; this route never rewrites it, because a YAML "
                       "round-trip would delete the comments that explain it. Edit the "
                       "file and reload this page." % target)})
    if not source.exists():
        raise ConfigError("template_missing", {
            "template": ("%s is missing, so there is no shape to copy; restore the "
                         "template before creating agents.yaml" % source)})
    data = source.read_bytes()
    try:
        # O_EXCL is the whole race argument: between the existence check above and
        # this open, a second request may have created the file. One of them wins
        # and the other is refused with the same sentence as any other conflict.
        handle = os.open(str(target), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:
        raise ConfigError("already_exists", {
            "agents": "%s was created by another request; nothing was overwritten" % target})
    except OSError as exc:
        raise ConfigError("config_write_failed",
                          detail="cannot create %s: %s" % (target, exc))
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            dir_fd = os.open(str(target.parent), os.O_RDONLY)
        except OSError:
            dir_fd = None
        if dir_fd is not None:
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
    except OSError as exc:
        try:
            os.unlink(target)
        except OSError:
            pass
        raise ConfigError("config_write_failed",
                          detail="cannot write %s: %s" % (target, exc))

    receipt = {"action": "init", "id": "", "record": {}, "previous": [],
               "file": str(target), "template": str(source),
               "sha256": hashlib.sha256(data).hexdigest(),
               "bytes": len(data), "timestamp": time.time()}
    try:
        append_receipt(receipt, ledger_path)
    except ConfigError as exc:
        # The file exists and is correct; the receipt is what failed. Say so with
        # the change, exactly as the provider writer does.
        raise ConfigError("config_write_failed", {
            "receipt": ("agents.yaml was created but the receipt could not be appended: %s"
                        % (exc.detail or exc.code))})
    return {"created": str(target), "sha256": receipt["sha256"],
            "bytes": len(data), "receipt": receipt, "agents": status(root=base)}
