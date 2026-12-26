#!/usr/bin/env python3
# adverge/config/write.py — PART 325: the validated writer for provider records.
"""Write `routing_overrides.providers[]` records, and nothing else.

The GUI could read the provider table (PART 324) and could not do anything about
what it read: binding a *cell* to an LLM was a matrix mutation with a route,
while creating the *record* the cell names was a hand edit of `adverge/config.json`
with no schema check, no receipt and no undo. That made the new surface a
diagnosis with no treatment, and it made the first run of a fresh checkout a hunt
through a 3.6 KB JSON file.

Five rules, each of which is a test in `part325_refimpl`:

  1. **One key changes.** A write replaces `routing_overrides.providers` and
     nothing else. Every other byte of the configuration is preserved by
     re-serialising with the file's own formatting (2-space indent, key order as
     written); saving an identical record leaves the file byte-identical.
  2. **A literal secret is refused, by name.** The record carries the *name* of
     an environment variable, never a key value. A body with `api_key` (or
     `key`, `secret`, `token`, `password`) is rejected with a sentence that says
     what to do instead, and the value is never echoed back.
  3. **Nothing is half-written.** The new document is serialised first, written
     to a temporary file in the same directory, fsynced, and moved onto the
     target with `os.replace`. A failure at any step leaves the previous bytes.
  4. **Every write leaves a receipt.** `workspace/config_writes.jsonl` gets the
     action, the record, the list it replaced, and both SHA-256 digests, so the
     change is auditable and reversible.
  5. **Undo is guarded against a stale undo.** `revert` refuses when the file no
     longer matches the digest the receipt recorded: a receipt describes one
     configuration, and applying it to another silently discards work.

The writer never decides what a *correct* configuration looks like; it refuses
what it cannot check and reports the rest.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Tuple

from adverge.config.loader import default_config_path

from adverge.paths import app_root

ROOT = app_root()
CONFIG_PATH = ROOT / "adverge" / "config.json"
# `workspace/` is application-level: it lives beside `adverge/`, not at the
# four-root checkout. `checkout_root()` here created `<checkout>/workspace/`
# from a source tree, which the root-surface contract forbids.
LEDGER_PATH = ROOT / "workspace" / "config_writes.jsonl"
# PART 327: a ledger that cannot be moved is a ledger that cannot leave the
# machine it was written on. The path is still machine state by default, but the
# operator may point it somewhere that is carried (a synced directory, a backup
# volume, an evidence bundle) rather than editing this module.
LEDGER_ENV = "ADVERGE_CONFIG_LEDGER"

IDENT = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")
MODEL = re.compile(r"^[^\s][\w.:/@+-]{0,119}$")

ALLOWED_FIELDS = ("id", "provider", "model", "base_url", "api_key_env")
SECRET_FIELDS = ("api_key", "apikey", "key", "secret", "token", "password", "credentials")
MAX_URL = 512


class ConfigError(Exception):
    """A refusal with a machine code and human fields.

    `code` is one of `invalid_record`, `config_unreadable`, `config_conflict`,
    `not_found`, `nothing_to_revert`, `config_write_failed`,
    `nothing_to_export`, `destination_exists`, `export_failed`, `template_missing`,
    `already_exists`. `fields` maps a field name to one sentence; an empty
    `fields` means the refusal is about the file, not the request.
    """

    def __init__(self, code: str, fields: Dict[str, str] | None = None,
                 detail: str = ""):
        super().__init__(detail or code)
        self.code = code
        self.fields = dict(fields or {})
        self.detail = detail


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _config_path(config_path: str | Path | None) -> Path:
    # Resolve at call time: the packaged launcher exports ADVERGE_CONFIG after
    # this module is imported, and a constant captured at import would keep
    # writing the read-only install tree.
    return Path(config_path) if config_path is not None else default_config_path()


def default_ledger_path() -> Path:
    """Where receipts go when no path is passed.

    `ADVERGE_CONFIG_LEDGER` overrides the default. A relative override is read
    from the repository root rather than the process's working directory, so the
    same value means the same file whether the server was started from `gui/` or
    from the root.
    """
    override = os.environ.get(LEDGER_ENV, "").strip()
    if override:
        candidate = Path(override).expanduser()
        return candidate if candidate.is_absolute() else ROOT / candidate
    return LEDGER_PATH


def _ledger_path(ledger_path: str | Path | None) -> Path:
    return Path(ledger_path) if ledger_path is not None else default_ledger_path()


def _read_config(path: Path) -> Tuple[str, Dict[str, Any]]:
    """Return (raw text, parsed object). The raw text is what gets preserved."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ConfigError("config_unreadable", {"config": "configuration file not found; nothing is written"},
                          detail=str(path))
    except OSError as exc:
        raise ConfigError("config_unreadable", {"config": "configuration file cannot be read: %s" % exc},
                          detail=str(path))
    try:
        document = json.loads(text)
    except ValueError as exc:
        raise ConfigError("config_unreadable",
                          {"config": "configuration file is not valid JSON: %s" % exc},
                          detail=str(path))
    if not isinstance(document, dict):
        raise ConfigError("config_unreadable",
                          {"config": "configuration file is not a JSON object"},
                          detail=str(path))
    return text, document


def _serialise(document: Mapping[str, Any], reference: str) -> str:
    """Serialise the way this file is already formatted.

    The configuration is written with two spaces and insertion order. A writer
    that reformatted it would produce a diff of every line for a one-record
    change, which makes review impossible and is why the no-op case is asserted
    byte-for-byte in the test suite.
    """
    if "\t" in reference[:2] or reference.startswith('{"'):
        style = json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n"
    else:
        style = json.dumps(document, indent=2, sort_keys=False) + "\n"
    return style


def _atomic_write(path: Path, text: str) -> None:
    directory = path.parent
    try:
        handle, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(directory))
    except OSError as exc:
        raise ConfigError("config_write_failed", detail="cannot create a temporary file: %s" % exc)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
        try:
            dir_fd = os.open(str(directory), os.O_RDONLY)
        except OSError:
            dir_fd = None
        if dir_fd is not None:
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
    except OSError as exc:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise ConfigError("config_write_failed", detail="cannot write the configuration: %s" % exc)


def _providers(document: Mapping[str, Any]) -> List[Dict[str, Any]]:
    block = document.get("routing_overrides")
    if block is None:
        return []
    if not isinstance(block, dict):
        raise ConfigError("config_conflict",
                          {"routing_overrides": "routing_overrides is not a JSON object, so a record cannot be added without destroying it"})
    records = block.get("providers")
    if records is None:
        return []
    if not isinstance(records, list):
        raise ConfigError("config_conflict",
                          {"providers": "routing_overrides.providers is not a list"})
    clean: List[Dict[str, Any]] = []
    for record in records:
        if isinstance(record, dict):
            clean.append(record)
        else:
            raise ConfigError("config_conflict",
                              {"providers": "routing_overrides.providers holds a non-object entry"})
    return clean


def _set_providers(document: Dict[str, Any], records: List[Dict[str, Any]],
                   block_present_before: bool) -> None:
    if not records and not block_present_before:
        # Restoring "there was no block" means removing the block, not leaving an
        # empty list behind: an empty list is a configuration decision (routing is
        # configured and empty) while an absent block is the absence of one.
        block = document.get("routing_overrides")
        if isinstance(block, dict):
            block.pop("providers", None)
            if not block:
                document.pop("routing_overrides", None)
        return
    block = document.get("routing_overrides")
    if block is None:
        block = {}
        document["routing_overrides"] = block
    if not isinstance(block, dict):
        raise ConfigError("config_conflict",
                          {"routing_overrides": "routing_overrides is not a JSON object"})
    block["providers"] = records


def _append_receipt(path: Path, receipt: Dict[str, Any]) -> Dict[str, Any]:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(receipt, sort_keys=True) + "\n")
    except OSError as exc:
        # A parent that exists as a *file* raises FileExistsError from mkdir,
        # which is an OSError but not one `exist_ok` tolerates. The configuration
        # or agents file has already changed; a receipt that cannot be written is
        # reported with the change rather than crashing the caller or pretending
        # nothing happened.
        raise ConfigError("config_write_failed",
                          {"receipt": "the change was written but the receipt could not be appended: %s" % exc})
    return receipt


def read_receipts(ledger_path: str | Path | None = None) -> List[Dict[str, Any]]:
    """Every receipt, oldest first. Corrupt lines are skipped, not fatal."""
    path = _ledger_path(ledger_path)
    if not path.exists():
        return []
    out: List[Dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8") as stream:
            for line in stream:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if isinstance(record, dict):
                    out.append(record)
    except OSError:
        return out
    return out


def append_receipt(receipt: Dict[str, Any],
                   ledger_path: str | Path | None = None) -> Dict[str, Any]:
    """Append one receipt to the ledger named by the caller or the environment.

    Public because PART 327's `agents.yaml` creation is a configuration write too:
    it goes through the same ledger so the two files cannot have two audit trails.
    """
    return _append_receipt(_ledger_path(ledger_path), dict(receipt))


def export_receipts(destination: str | Path,
                    ledger_path: str | Path | None = None,
                    force: bool = False) -> Dict[str, Any]:
    """Copy the ledger to `destination`, byte for byte.

    The ledger stays machine state by default (it records what *this* install
    wrote). Export is how it stops being trapped there: the copy is identical
    bytes, so a second machine can read the same chain of digests rather than
    trusting a retyped summary.

    Refusals: `nothing_to_export` when the ledger is absent or empty,
    `destination_exists` when the target exists and `force` is false (silently
    overwriting an evidence file is the failure this exists to prevent),
    `export_failed` when the copy cannot be written.
    """
    source = _ledger_path(ledger_path)
    if not source.exists():
        raise ConfigError("nothing_to_export",
                          {"ledger": "no receipt ledger exists at %s" % source})
    data = source.read_bytes()
    if not data.strip():
        raise ConfigError("nothing_to_export",
                          {"ledger": "the receipt ledger at %s is empty" % source})
    target = Path(destination).expanduser()
    if target.exists() and not force:
        raise ConfigError("destination_exists",
                          {"destination": "%s already exists; pass --force to replace it" % target})
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ConfigError("export_failed", detail="cannot create %s: %s" % (target.parent, exc))
    try:
        _atomic_write(target, data.decode("utf-8"))
    except UnicodeDecodeError:
        raise ConfigError("export_failed", detail="the ledger is not UTF-8 text")
    return {"path": str(target), "receipts": len(read_receipts(ledger_path)),
            "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def validate_record(body: Any) -> Tuple[Dict[str, Any], Dict[str, str]]:
    """Return (record, errors). `errors` is empty only when `record` is usable."""
    errors: Dict[str, str] = {}
    if not isinstance(body, Mapping):
        return {}, {"record": "a JSON object with id, provider and model is required"}
    if body.get("__unparseable__"):
        return {}, {"record": "the request body is not JSON"}

    for key in body:
        if key in ALLOWED_FIELDS:
            continue
        if str(key).lower() in SECRET_FIELDS:
            errors[str(key)] = ("a key value never travels through this process; export the variable "
                                "and name it in api_key_env")
        else:
            errors[str(key)] = ("unknown field; a record has id, provider, model, base_url and "
                                "api_key_env")

    def text(name: str) -> str:
        value = body.get(name)
        return value.strip() if isinstance(value, str) else ""

    ident = text("id")
    if not ident:
        errors["id"] = "required: the llm id a matrix cell names, for example muse-sonnet"
    elif not IDENT.match(ident):
        errors["id"] = "lowercase letters, digits, dot, dash or underscore; 1-64 characters"

    provider = text("provider")
    if not provider:
        errors["provider"] = "required: the provider this record reaches, for example openrouter"
    elif not IDENT.match(provider):
        errors["provider"] = "lowercase letters, digits, dot, dash or underscore; 1-64 characters"

    model = text("model")
    if not model:
        errors["model"] = "required: the model name the provider is asked for"
    elif not MODEL.match(model):
        errors["model"] = "one token without spaces: letters, digits, dot, colon, slash, at, plus, dash"

    base_url = text("base_url")
    if base_url:
        if len(base_url) > MAX_URL:
            errors["base_url"] = "longer than %d characters" % MAX_URL
        elif not re.match(r"^https?://[^\s/]+", base_url):
            errors["base_url"] = "must be an http(s) URL with a host"
        elif "@" in base_url.split("://", 1)[-1].split("/", 1)[0]:
            errors["base_url"] = "credentials in the URL would be a secret in a screenshot; name a variable instead"

    api_key_env = text("api_key_env")
    if api_key_env and not ENV_NAME.match(api_key_env):
        errors["api_key_env"] = ("an environment variable name, uppercase: for example MUSE_API_KEY "
                                 "(not the value, and not a lowercase name)")

    if errors:
        return {}, errors
    record: Dict[str, Any] = {"id": ident, "provider": provider, "model": model}
    if base_url:
        record["base_url"] = base_url
    if api_key_env:
        record["api_key_env"] = api_key_env
    return record, {}


def _write(path: Path, document: Dict[str, Any], reference: str,
           ledger: Path, receipt: Dict[str, Any], before_sha: str) -> Dict[str, Any]:
    action = str(receipt.get("action") or "")
    text = _serialise(document, reference)
    if text == reference:
        return {"unchanged": True, "receipt": None, "config_path": str(path),
                "action": action}
    _atomic_write(path, text)
    receipt = dict(receipt)
    receipt["config_path"] = str(path)
    receipt["before_sha256"] = before_sha
    receipt["after_sha256"] = _sha(text)
    receipt["timestamp"] = time.time()
    _append_receipt(ledger, receipt)
    return {"unchanged": False, "receipt": receipt, "config_path": str(path),
            "action": action}


def record_add(body: Any, config_path: str | Path | None = None,
               ledger_path: str | Path | None = None) -> Dict[str, Any]:
    """Add or replace one provider record. Returns what changed and its receipt."""
    record, errors = validate_record(body)
    if errors:
        raise ConfigError("invalid_record", errors)
    path = _config_path(config_path)
    text, document = _read_config(path)
    previous = _providers(document)
    block_present = isinstance(document.get("routing_overrides"), dict) and \
        "providers" in document.get("routing_overrides", {})
    merged: List[Dict[str, Any]] = []
    replaced = False
    for existing in previous:
        if str(existing.get("id")) == record["id"]:
            merged.append(record)
            replaced = True
        else:
            merged.append(existing)
    if not replaced:
        merged.append(record)
    _set_providers(document, merged, True)
    result = _write(path, document, text, _ledger_path(ledger_path), {
        "action": "update" if replaced else "add",
        "id": record["id"],
        "record": record,
        "previous": previous,
        "previous_block_present": block_present,
    }, _sha(text))
    result.update({"record": record, "replaced": replaced})
    return result


def record_remove(body: Any, config_path: str | Path | None = None,
                  ledger_path: str | Path | None = None) -> Dict[str, Any]:
    """Remove one provider record by id. A missing id is a refusal, not a no-op."""
    ident = ""
    if isinstance(body, Mapping) and isinstance(body.get("id"), str):
        ident = body["id"].strip()
    if not ident or not IDENT.match(ident):
        raise ConfigError("invalid_record",
                          {"id": "required: the id of the record to remove"})
    path = _config_path(config_path)
    text, document = _read_config(path)
    previous = _providers(document)
    kept = [existing for existing in previous if str(existing.get("id")) != ident]
    if len(kept) == len(previous):
        raise ConfigError("not_found", {"id": "no provider record has this id"})
    # Emptying the list removes the block: `providers: []` is a routing decision
    # nobody made, and leaving it behind means an add-then-remove does not return
    # the file to the bytes it had before.
    _set_providers(document, kept, bool(kept))
    result = _write(path, document, text, _ledger_path(ledger_path), {
        "action": "remove",
        "id": ident,
        "record": {},
        "previous": previous,
        "previous_block_present": True,
    }, _sha(text))
    result.update({"record": {}, "replaced": False})
    return result


def record_revert(body: Any = None, config_path: str | Path | None = None,
                  ledger_path: str | Path | None = None) -> Dict[str, Any]:
    """Restore the provider list recorded by the most recent write.

    Refuses when the file no longer matches the digest that receipt wrote: the
    receipt belongs to one configuration, and applying it to another silently
    discards whatever was edited in between.
    """
    path = _config_path(config_path)
    ledger = _ledger_path(ledger_path)
    receipts = read_receipts(ledger)
    if not receipts:
        raise ConfigError("nothing_to_revert", {"receipt": "no write has been recorded yet"})
    last = receipts[-1]
    text, document = _read_config(path)
    if _sha(text) != str(last.get("after_sha256") or ""):
        raise ConfigError("config_conflict",
                          {"config": "the configuration changed after that write, so reverting it would "
                                     "discard the later edit; remove the record by id instead"})
    previous = last.get("previous")
    if not isinstance(previous, list):
        raise ConfigError("config_conflict",
                          {"receipt": "the last receipt carries no previous provider list to restore"})
    current = _providers(document)
    _set_providers(document, [r for r in previous if isinstance(r, dict)],
                   bool(last.get("previous_block_present")))
    result = _write(path, document, text, ledger, {
        "action": "revert",
        "id": str(last.get("id") or ""),
        "record": {},
        "previous": current,
        "previous_block_present": True,
        "reverted_receipt": last.get("after_sha256"),
    }, _sha(text))
    result.update({"record": {}, "replaced": False, "reverted": str(last.get("id") or "")})
    return result


#: The one mode-config block a plan write may replace. Other keys in the same
#: mode block (a chain's `step_timeout_s`, for example) are preserved.
MODE_PLAN_FIELDS = ("pool", "min_agents", "preferred_agent", "fallback",
                    "sequence", "roles")


def write_mode_plan(mode: str, block: Mapping[str, Any],
                    config_path: str | Path | None = None,
                    ledger_path: str | Path | None = None) -> Dict[str, Any]:
    """Replace one mode's plan keys atomically, leaving every other key alone.

    The route validates membership; this seam owns shape and durability. It
    removes the plan keys the request omitted, so "Reset" really restores the
    absent behaviour instead of leaving a stale preferred agent behind.
    """
    canonical = str(mode or "").strip()
    if not canonical:
        raise ConfigError("invalid_record", {"mode": "mode is required"})
    if not isinstance(block, Mapping):
        raise ConfigError("invalid_record", {"plan": "a JSON object is required"})
    path = _config_path(config_path)
    text, document = _read_config(path)
    modes = document.get("modes")
    if modes is None:
        modes = {}
        document["modes"] = modes
    if not isinstance(modes, dict):
        raise ConfigError("config_conflict",
                          {"modes": "modes is not a JSON object"})
    previous = modes.get(canonical)
    if previous is not None and not isinstance(previous, Mapping):
        raise ConfigError("config_conflict",
                          {"modes": "modes.%s is not a JSON object" % canonical})
    merged = dict(previous or {})
    for key in MODE_PLAN_FIELDS:
        merged.pop(key, None)
    for key in MODE_PLAN_FIELDS:
        if key in block and block[key] is not None:
            merged[key] = block[key]
    if merged:
        modes[canonical] = merged
    else:
        modes.pop(canonical, None)
    result = _write(path, document, text, _ledger_path(ledger_path), {
        "action": "mode-plan",
        "mode": canonical,
        "plan": merged,
        "previous": dict(previous) if isinstance(previous, Mapping) else None,
    }, _sha(text))
    result.update({"mode": canonical, "plan": merged})
    return result


def _main(argv: List[str] | None = None) -> int:
    """`python3 -m adverge.config.write` — inspect or carry the receipt ledger.

    Read-only by default: with no flag it prints where the ledger is and how many
    receipts it holds. `--export` is the only writing form, and it writes a copy
    of the ledger, never the configuration.
    """
    import argparse
    import sys

    parser = argparse.ArgumentParser(
        prog="python3 -m adverge.config.write",
        description="Inspect or export the provider-record write ledger (PART 327).")
    parser.add_argument("--ledger", metavar="PATH",
                        help="ledger to read; defaults to ADVERGE_CONFIG_LEDGER or workspace/config_writes.jsonl")
    parser.add_argument("--export", metavar="PATH",
                        help="copy the ledger to PATH byte-for-byte")
    parser.add_argument("--force", action="store_true",
                        help="replace an existing export target")
    parser.add_argument("--receipts", action="store_true",
                        help="print the receipts as JSON lines")
    args = parser.parse_args(argv)

    ledger = _ledger_path(args.ledger)
    if args.export:
        try:
            result = export_receipts(args.export, args.ledger, args.force)
        except ConfigError as exc:
            print(json.dumps({"error": exc.code, "fields": exc.fields}), file=sys.stderr)
            return 1
        print(json.dumps(result, sort_keys=True))
        return 0

    receipts = read_receipts(args.ledger)
    if args.receipts:
        for receipt in receipts:
            print(json.dumps(receipt, sort_keys=True))
        return 0
    print(json.dumps({"ledger": str(ledger), "receipts": len(receipts),
                      "last_action": (receipts[-1].get("action") if receipts else None)},
                     sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
