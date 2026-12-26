"""Provider records, credentials, and harness routes (provider seam).

One seam owns the operator's provider configuration:

  ``provider_records.json``
      The provider directory: id, provider family, display name, base URL,
      protocol, key variable, and the saved model list. No key value. One list
      per record, replaced in place by a fetch; ``curated`` and ``free`` are
      subsets of it, never a second list (PART 363).
  ``credentials.json``
      Write-only key values, 0600, keyed by record id. A key read back is a key
      leaked into a page, so the read path returns presence, never a value.
  ``harness_mappings.json``
      One route per harness: provider record, model, and whether the harness is
      enabled. An absent mapping means "use the configured agent", not
      "unassigned" — the engine always has a default.

The engine and the GUI both read this seam. ``apply_routing`` is the one function
that turns a mapping into the agent record the spawner uses, so the status page
and the dispatch path cannot disagree about which provider a harness uses.

Secrets are never put on a record. ``apply_routing`` attaches only a credential
reference; the spawner resolves the value at call time.
"""
from __future__ import annotations

import copy
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional
from urllib.parse import urlsplit

from adverge.security import secrets_store
from adverge.routing.provider_catalog import (DEFAULT_PROTOCOL, PROTOCOL_IDS,
                                              catalog_entry, key_env_for)

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parent.parent

RECORDS_FILE = "provider_records.json"
CREDENTIALS_FILE = "credentials.json"
MAPPINGS_FILE = "harness_mappings.json"

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")
PROVIDER_ID_MAX = 200
MODEL_LIMIT = 500
KEY_MAX = 4096
LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}
# PART 363: the two subsets a record may carry. Both are members of `models`;
# neither is a list of its own, which is the whole point of storing them here.
SUBSETS = ("curated", "free")
FREE_TOKEN = re.compile(r"(?:^|[^a-z0-9])(?:free|trial)(?:[^a-z0-9]|$)", re.I)


class RecordError(ValueError):
    """A provider write was refused; the message names the field."""

    def __init__(self, message: str, code: str = "invalid_record",
                 field: str = "record"):
        super().__init__(message)
        self.code = code
        self.field = field


def state_dir(root: Optional[Path | str] = None) -> Path:
    """The writable state directory shared with the service (Part 362 §362.20.6).

    PART 481: the default is ``~/.config/peerforge/state`` — outside every
    checkout. It used to be ``<repo>/workspace/provider_state``, which is why a
    package built from this tree could carry the operator's `credentials.json`.
    ``ADVERGE_STATE_DIR`` still wins (the installed unit sets
    /var/lib/peerforge/provider_state; a test sets a tmp path).
    """
    if root is not None:
        target = Path(root)
    else:
        target = secrets_store.state_dir()
    target.mkdir(parents=True, exist_ok=True)
    try:
        target.chmod(0o700)
    except OSError:
        pass
    return target


def _read_json(path: Path, fallback: Any) -> Any:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return copy.deepcopy(fallback)
    return payload


def _write_json(path: Path, payload: Any, *, private: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if private:
        try:
            path.parent.chmod(0o700)
        except OSError:
            pass
    handle = tempfile.NamedTemporaryFile(
        "w", dir=str(path.parent), prefix=path.name + ".", delete=False,
        encoding="utf-8")
    try:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
        handle.close()
        if private:
            os.chmod(handle.name, 0o600)
        os.replace(handle.name, path)
        if private:
            os.chmod(path, 0o600)
    finally:
        try:
            if not handle.closed:
                handle.close()
        except OSError:
            pass
        try:
            if os.path.exists(handle.name):
                os.unlink(handle.name)
        except OSError:
            pass


# --------------------------------------------------------------- records

def records(root: Optional[Path | str] = None) -> List[Dict[str, Any]]:
    path = state_dir(root) / RECORDS_FILE
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RecordError("provider records are unreadable: %s" % exc,
                          code="config_unreadable", field="providers") from exc
    if not isinstance(payload, dict):
        raise RecordError("provider records are not an object",
                          code="config_unreadable", field="providers")
    rows = payload.get("providers", [])
    if not isinstance(rows, list):
        raise RecordError("provider records are not a list",
                          code="config_unreadable", field="providers")
    return [dict(row) for row in rows if isinstance(row, dict)]


POLICY_FILE = PACKAGE_DIR.parent.parent / "config" / "local_model_policy.json"


def policy_records() -> List[Dict[str, Any]]:
    """Provider records derived from the shipped local model policy.

    A fresh install has no seam records, and the console then reports
    ``providers: 0 configured`` even though the policy already names endpoints,
    models and key variables. This turns that policy into the same record shape
    the seam stores, so a first run routes without a hand-written record and
    without a second catalogue. A cloud row is included only when its key
    variable is present in this process: an unroutable row is not a provider.

    Never writes. A stored record with the same id wins; callers merge with
    :func:`effective_records`.
    """

    try:
        policy = json.loads(POLICY_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = (policy or {}).get("providers") or {}
    active = ((policy or {}).get("active") or {})
    if not isinstance(rows, dict):
        return []
    out: List[Dict[str, Any]] = []
    for ident, spec in sorted(rows.items()):
        if not isinstance(spec, dict) or spec.get("enabled") is False:
            continue
        base_url = str(spec.get("base_url") or "").strip()
        if not base_url:
            continue
        models = [str(m) for m in (spec.get("models") or []) if str(m).strip()]
        env = str(spec.get("api_key_env") or "")
        kind = str(spec.get("kind") or "local")
        if kind != "local" and (not env or not os.environ.get(env)):
            continue
        if kind == "local":
            # The shared policy names each engine root (`http://127.0.0.1:8080`,
            # `:11434`, ...); the OpenAI-compatible surface every local engine
            # serves — and the catalog already declares — is under `/v1`.
            # Without this the chat client appends `/chat/completions` to the
            # root and a real synthesis call gets HTTP 404.
            trimmed = base_url.rstrip("/")
            if not trimmed.endswith("/v1"):
                trimmed += "/v1"
            base_url = trimmed
        model = ""
        if str(active.get("engine") or "") == ident:
            model = str(active.get("model") or "")
        if not model and models:
            model = models[0]
        out.append({
            "id": str(ident),
            "provider": str(ident),
            "display_name": str(ident),
            "base_url": base_url,
            "api_protocol": DEFAULT_PROTOCOL,
            # The seam stores models as objects; the policy lists ids. One
            # normalizer keeps the two sources the same shape.
            "models": normalize_models(models),
            "model": model,
            "api_key_env": env,
            "key_required": bool(env),
            "tier": str(spec.get("tier") or ("local" if kind == "local" else "")),
            "source": "policy",
        })
    return out


def effective_records(root: Optional[Path | str] = None) -> List[Dict[str, Any]]:
    """Saved records plus the policy rows they do not shadow, by id.

    The store is authoritative where it speaks: a saved record replaces the
    policy row with the same id, so an operator edit is never overridden by the
    packaged default. Everything else comes from :func:`policy_records`.
    """

    saved = records(root)
    owned = {str(row.get("id")) for row in saved}
    merged = list(saved)
    merged += [row for row in policy_records() if str(row.get("id")) not in owned]
    return merged


def record(record_id: str, root: Optional[Path | str] = None) -> Optional[Dict[str, Any]]:
    """The saved record only: the write paths call this, so a policy row that
    was never saved is not a record they may overwrite or delete."""
    wanted = str(record_id or "").strip()
    for row in records(root):
        if str(row.get("id")) == wanted:
            return row
    return None


def effective_record(record_id: str,
                     root: Optional[Path | str] = None) -> Optional[Dict[str, Any]]:
    """What a run would route to: the saved record, else the policy row."""
    wanted = str(record_id or "").strip()
    for row in effective_records(root):
        if str(row.get("id")) == wanted:
            return row
    return None


def view_effective_records(root: Optional[Path | str] = None) -> List[Dict[str, Any]]:
    """View rows over :func:`effective_records`, so the console can name a
    policy provider without inventing one."""
    return [view_record(row, root=root) for row in effective_records(root)]


def _save_records(rows: Iterable[Dict[str, Any]],
                  root: Optional[Path | str] = None) -> None:
    ordered = sorted((dict(row) for row in rows), key=lambda row: str(row.get("id")))
    _write_json(state_dir(root) / RECORDS_FILE,
                {"version": 1, "providers": ordered}, private=True)


def _printable(value: str, field: str, limit: int) -> str:
    text = str(value if value is not None else "").strip()
    if len(text) > limit:
        raise RecordError("%s must be at most %d characters" % (field, limit), field=field)
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        raise RecordError("%s must not contain control characters" % field, field=field)
    return text


def normalize_base_url(value: str) -> str:
    text = _printable(value, "base_url", 2048)
    parts = urlsplit(text)
    if parts.scheme not in ("http", "https"):
        raise RecordError("base URL must start with http:// or https://", field="base_url")
    if not parts.hostname:
        raise RecordError("base URL has no host", field="base_url")
    if parts.username or parts.password:
        raise RecordError("base URL must not embed credentials", field="base_url")
    if parts.query or parts.fragment:
        raise RecordError("base URL must not carry a query or fragment", field="base_url")
    if parts.scheme == "http" and parts.hostname.lower() not in LOOPBACK_HOSTS:
        raise RecordError("plain http is allowed only for a loopback address; use https",
                          field="base_url")
    return text.rstrip("/")


def normalize_models(value: Any) -> List[Dict[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise RecordError("models must be a list", field="models")
    if len(value) > MODEL_LIMIT:
        raise RecordError("at most %d models may be kept" % MODEL_LIMIT, field="models")
    seen: set[str] = set()
    rows: List[Dict[str, Any]] = []
    for item in value:
        if isinstance(item, str):
            item = {"id": item}
        if not isinstance(item, dict):
            raise RecordError("each model must be an object or a string", field="models")
        ident = _printable(item.get("id") or item.get("model") or "",
                           "model id", PROVIDER_ID_MAX)
        if not ident:
            raise RecordError("each model needs an id", field="models")
        if ident in seen:
            continue
        seen.add(ident)
        name = _printable(item.get("name") or item.get("display_name") or ident,
                          "model name", PROVIDER_ID_MAX)
        context = item.get("context_window", item.get("contextWindow"))
        if context in (None, ""):
            context = item.get("context_length", item.get("contextMax"))
        if context in (None, ""):
            context = item.get("max_context_length")
        if context in (None, ""):
            context_window = None
        else:
            try:
                context_window = int(context)
            except (TypeError, ValueError):
                raise RecordError("context_window must be an integer", field="models")
            if context_window <= 0:
                raise RecordError("context_window must be positive", field="models")
        row = {"id": ident, "name": name}
        if context_window is not None:
            row["context_window"] = context_window
        rows.append(row)
    return rows


def _subset(value: Any, field: str) -> List[str]:
    """One subset as stored: ids only, deduped, in the order they were given."""
    if value is None:
        return []
    if isinstance(value, str):
        value = value.split(",")
    if not isinstance(value, (list, tuple)):
        raise RecordError("%s must be a list of model ids" % field, field=field)
    out: List[str] = []
    for item in value:
        if isinstance(item, dict):
            item = item.get("id") or ""
        ident = _printable(item, field, PROVIDER_ID_MAX)
        if ident and ident not in out:
            out.append(ident)
    return out


def free_labelled(row: Mapping[str, Any]) -> bool:
    """Whether a model row says it is free in its own id or name."""
    text = "%s %s" % (row.get("id") or "", row.get("name") or "")
    return bool(FREE_TOKEN.search(str(text)))


def free_candidates(models: Iterable[Mapping[str, Any]],
                    free: Optional[Iterable[str]] = ()) -> List[str]:
    """The saved list's free models plus the operator's picks, deduped.

    The heuristic alone is not enough: several providers serve free models and
    do not say so in the id, so an explicit pick is a candidate whether or not
    the label agrees. Order is the saved list's, so the menu is stable across a
    refetch that keeps the same ids.
    """
    picked = {str(item) for item in free or ()}
    out: List[str] = []
    for row in models or []:
        ident = str(row.get("id") or "")
        if ident and ident not in out and (ident in picked or free_labelled(row)):
            out.append(ident)
    return out


def normalize_key(value: Any) -> str:
    """A key is printable ASCII, exactly what an HTTP header can carry.

    A pasted ``NAME=value`` line, a quoted value, or a value with whitespace is
    refused with the field named; storing it would fail at the first request
    and look like a provider outage.
    """
    text = str(value if value is not None else "")
    if not text:
        raise RecordError("the API key is empty", field="api_key")
    if len(text) > KEY_MAX:
        raise RecordError("the API key is too long", field="api_key")
    if any(ord(ch) < 0x21 or ord(ch) > 0x7E for ch in text):
        raise RecordError("the API key must be printable ASCII with no spaces",
                          field="api_key")
    if text[:1] in ("'", '\"') and text[-1:] == text[:1]:
        raise RecordError("paste the key value, not a quoted value", field="api_key")
    if "=" in text and text.split("=", 1)[0].strip().upper().endswith("_API_KEY"):
        raise RecordError("paste the key value, not a NAME=value line", field="api_key")
    return text


def build_record(body: Mapping[str, Any], *,
                 existing: Optional[Mapping[str, Any]] = None,
                 root: Optional[Path | str] = None) -> Dict[str, Any]:
    """Validate and merge one provider record. Secrets are never returned."""
    base = dict(existing or {})
    source = dict(base)
    source.update({key: value for key, value in body.items()
                   if key not in ("api_key", "clear_key")})

    record_id = _printable(source.get("id") or base.get("id") or "",
                           "provider id", 64).lower()
    if not SLUG.fullmatch(record_id):
        raise RecordError("provider id must be a lowercase slug", field="id")
    provider = _printable(source.get("provider") or record_id,
                          "provider", 64).lower()
    if not SLUG.fullmatch(provider):
        raise RecordError("provider must be a lowercase slug", field="provider")
    display_name = _printable(source.get("display_name") or base.get("display_name")
                              or provider, "display name", 120)
    if not display_name:
        raise RecordError("display name is required", field="display_name")

    entry = catalog_entry(provider) or {}
    base_url = normalize_base_url(source.get("base_url") or entry.get("base_url") or "")
    protocol = str(source.get("api_protocol") or entry.get("protocol")
                   or DEFAULT_PROTOCOL).strip().lower()
    if protocol not in PROTOCOL_IDS:
        raise RecordError("api protocol must be one of: %s" % ", ".join(PROTOCOL_IDS),
                          field="api_protocol")

    models = normalize_models(source.get("models", base.get("models", [])))
    model = _printable(source.get("model") or base.get("model") or "",
                       "model", PROVIDER_ID_MAX)
    if models and not model:
        model = models[0]["id"]
    if model and models and model not in {row["id"] for row in models}:
        raise RecordError("the default model must appear in the model list",
                          field="model")

    # PART 413: the routing surface is the second half of the exclusion. A
    # registry entry is checked at load; a provider record is checked when it is
    # saved, because a record can be written without touching `agents.yaml` and
    # would otherwise re-introduce an excluded vendor by a different door. The
    # catalog default is included in the check, so a preset cannot smuggle one
    # in by leaving the field blank.
    from adverge.integrity import harness_trust

    for _field, _value in (("provider", provider), ("id", record_id),
                           ("base_url", base_url),
                           ("model", model)):
        # A model is checked against the excluded vendor family; the retired
        # retired harness names belong to identities, not to model ids.
        _check = (harness_trust.prohibited_model if _field == "model"
                  else harness_trust.prohibited_name)
        if _check(_value):
            raise RecordError("%s names an excluded vendor" % _field, field=_field,
                              code="prohibited_vendor")
    for _row in models:
        if harness_trust.prohibited_model(_row.get("id")):
            raise RecordError("a listed model names an excluded vendor",
                              field="models", code="prohibited_vendor")

    # PART 363: `curated` and `free` are subsets of `models`, and the two ways
    # they are written are not the same act. A subset named in *this* payload is
    # an operator's selection, so an id outside the saved list is a refusal —
    # silently dropping it would report a selection that was never stored. A
    # subset inherited from the record is pruned instead: the list it was chosen
    # from has been replaced by a refetch, and the ids that survived are the
    # selection.
    ids = {row["id"] for row in models}
    subsets: Dict[str, List[str]] = {}
    for name in SUBSETS:
        if name in body:
            values = _subset(body.get(name), name)
            missing = sorted(value for value in values if value not in ids)
            if missing:
                raise RecordError(
                    "%s is not in %s's saved model list (%s)"
                    % (", ".join(missing), record_id,
                       ", ".join(row["id"] for row in models[:8]) or "empty"),
                    code="not_listed", field=name)
            subsets[name] = values
        else:
            subsets[name] = [value for value in _subset(base.get(name), name)
                             if value in ids]

    env = _printable(source.get("api_key_env", base.get("api_key_env", "")),
                     "key variable", 120).upper()
    if env and not ENV_NAME.fullmatch(env):
        raise RecordError("key variable must be UPPER_SNAKE_CASE", field="api_key_env")
    if not env and entry.get("key_required") is not False:
        env = key_env_for(provider)
    if entry.get("key_required") is False and not env:
        key_required = False
    else:
        key_required = bool(source.get("key_required", base.get("key_required", True)))

    now = time.time()
    record = {
        "id": record_id,
        "provider": provider,
        "display_name": display_name,
        "base_url": base_url,
        "api_protocol": protocol,
        "api_key_env": env,
        "key_required": key_required,
        "model": model,
        "models": models,
        "curated": subsets["curated"],
        "free": subsets["free"],
        "source": str(source.get("source") or base.get("source") or "ui"),
        "created_at": float(base.get("created_at") or now),
        "updated_at": now,
    }
    if base.get("credential_owner"):
        record["credential_owner"] = True

    # The key is a separate write. A blank field on update keeps the stored key;
    # an explicit clear removes it. This is the DSH rule the operator asked for.
    api_key = body.get("api_key", None)
    if body.get("clear_key") is True:
        clear_credential(record_id, root=root)
        record.pop("credential_owner", None)
    elif api_key not in (None, ""):
        set_credential(record_id, normalize_key(api_key), env=env, root=root)
        record["credential_owner"] = True

    if existing is None:
        current = records(root)
        if any(str(row.get("id")) == record_id for row in current):
            raise RecordError("a provider with that id already exists",
                              code="config_conflict", field="id")
    return record


def save_record(payload: Mapping[str, Any], *,
                root: Optional[Path | str] = None,
                existing: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    record = build_record(payload, existing=existing, root=root)
    rows = records(root)
    rows = [row for row in rows if str(row.get("id")) != record["id"]]
    rows.append(record)
    _save_records(rows, root)
    return view_record(record, root=root)


def promote_record(record_id: str, *, root: Optional[Path | str] = None,
                   source: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Copy a configuration record into the provider store, fields intact.

    The console's Providers page and `peerforge provider promote` both call this,
    so the two surfaces cannot copy different fields. Refused when the store
    already holds the id: a promote that overwrote a store record would discard
    whatever the operator saved there, and the two records would swap ownership
    on every visit to the page.
    """
    from adverge.config.loader import load_global_config

    cleaned = str(record_id or "").strip().lower()
    if not cleaned:
        raise RecordError("a provider id is required", field="id",
                          code="invalid_record")
    if record(cleaned, root) is not None:
        raise RecordError("%s already has a provider-store record; nothing to "
                          "copy" % cleaned, field="id", code="already_in_store")
    # The caller may already hold the declaration: the console reads it once to
    # answer its own GET, and re-reading it here would let the two disagree about
    # a record that changed between the two reads.
    if source is None:
        config = load_global_config() or {}
        rows = ((config.get("routing_overrides") or {}).get("providers") or [])
        source = next((row for row in rows
                       if isinstance(row, dict) and str(row.get("id")) == cleaned), None)
    if source is None:
        raise RecordError("no such provider record", field="id", code="not_found")
    payload: Dict[str, Any] = {"id": cleaned}
    for field in ("provider", "display_name", "base_url", "api_protocol",
                  "models", "model", "api_key_env", "key_required", "notes"):
        if source.get(field) not in (None, "", []):
            payload[field] = source[field]
    payload.setdefault("provider", cleaned)
    return save_record(payload, root=root)


def select_subsets(record_id: str, *, curated: Any = None, free: Any = None,
                   model: Any = None,
                   root: Optional[Path | str] = None) -> Dict[str, Any]:
    """Choose a record's `curated` and/or `free` subset, and optionally default.

    The rule this function exists to keep: a subset is a selection *from* the
    saved list. Naming an id the record does not carry is refused with the field
    named, so neither surface can store a chip for a model the endpoint would
    reject. ``None`` means "leave this subset alone"; an empty list clears it.
    """
    target = record(record_id, root)
    if target is None:
        raise RecordError("no provider with that id", code="not_found", field="id")
    listed = [str(row.get("id")) for row in target.get("models") or []]
    update: Dict[str, Any] = {}
    for name, value in (("curated", curated), ("free", free)):
        if value is None:
            continue
        chosen = _subset(value, name)
        missing = sorted(item for item in chosen if item not in listed)
        if missing:
            raise RecordError(
                "%s is not in %s's saved model list (%s)"
                % (", ".join(missing), str(target.get("id")),
                   ", ".join(listed[:8]) or "empty"),
                code="not_listed", field=name)
        update[name] = chosen
    if model is not None:
        wanted = _printable(model, "model", PROVIDER_ID_MAX)
        if wanted and wanted not in listed:
            raise RecordError("the default model must appear in the saved model list",
                              code="not_listed", field="model")
        update["model"] = wanted
    if not update:
        raise RecordError("nothing to change; name curated, free or a default model",
                          code="invalid_record", field="selection")
    target = dict(target)
    target.update(update)
    target["updated_at"] = time.time()
    rows = [row for row in records(root)
            if str(row.get("id")) != str(target.get("id"))]
    rows.append(target)
    _save_records(rows, root)
    return view_record(target, root=root)


def replace_models(record_id: str, models: Any, *, default: str = "",
                   root: Optional[Path | str] = None) -> Dict[str, Any]:
    """Replace a record's saved list in place — the one fetch path.

    The list is replaced, never appended to: a provider's /models is the whole
    answer, so a union of two fetches would keep ids the endpoint has withdrawn.
    A selection is pruned to the new list (and reported), while a default that
    the new list still publishes is kept. A default the caller names explicitly
    must be in the fetched list; falling back would silently route somewhere the
    operator did not choose.
    """
    target = record(record_id, root)
    if target is None:
        raise RecordError("no provider with that id", code="not_found", field="id")
    rows = normalize_models(models)
    if not rows:
        raise RecordError("a non-empty model list is required", field="models")
    listed = [row["id"] for row in rows]
    previous = str(target.get("model") or "")
    wanted = _printable(default, "model", PROVIDER_ID_MAX)
    if wanted and wanted not in listed:
        raise RecordError("%s is not in the fetched list" % wanted,
                          code="not_listed", field="model")
    chosen = wanted or (previous if previous in listed else listed[0])
    pruned = {name: [value for value in _subset(target.get(name), name)
                     if value not in listed]
              for name in SUBSETS}
    kept = save_record({"models": rows, "model": chosen}, existing=target, root=root)
    return {"record": kept, "default": chosen, "previous_default": previous,
            "default_changed": bool(previous and previous != chosen),
            "pruned": {name: values for name, values in pruned.items() if values},
            "model_count": len(listed)}


def delete_record(record_id: str, *, force: bool = False,
                  root: Optional[Path | str] = None) -> Dict[str, Any]:
    rows = records(root)
    target = next((row for row in rows if str(row.get("id")) == record_id), None)
    if target is None:
        raise RecordError("no provider with that id", code="not_found", field="id")
    maps = load_mappings(root=root)
    bound = sorted(harness for harness, route in maps.items()
                   if str(route.get("provider_id")) == record_id)
    if bound and not force:
        raise RecordError(
            "provider is bound to %s; unbind it first or pass force" % ", ".join(bound),
            code="config_conflict", field="bindings")
    if bound:
        for harness in bound:
            maps.pop(harness, None)
        save_mappings(maps, root=root)
    rows = [row for row in rows if str(row.get("id")) != record_id]
    _save_records(rows, root)
    clear_credential(record_id, root=root)
    return {"id": record_id, "removed": True, "unbound": bound}


# --------------------------------------------------------------- credentials

def _credentials(root: Optional[Path | str] = None) -> Dict[str, Any]:
    payload = _read_json(state_dir(root) / CREDENTIALS_FILE, {"credentials": {}})
    rows = payload.get("credentials") if isinstance(payload, dict) else None
    return dict(rows or {})


def _save_credentials(rows: Mapping[str, Any],
                      root: Optional[Path | str] = None) -> None:
    _write_json(state_dir(root) / CREDENTIALS_FILE,
                {"version": 1, "credentials": dict(rows)}, private=True)


def set_credential(record_id: str, value: str, *, env: str = "",
                   root: Optional[Path | str] = None) -> None:
    rows = _credentials(root)
    rows[str(record_id)] = {"value": value, "env": env or "", "updated_at": time.time()}
    _save_credentials(rows, root)


def clear_credential(record_id: str, *, root: Optional[Path | str] = None) -> bool:
    rows = _credentials(root)
    if str(record_id) in rows:
        rows.pop(str(record_id), None)
        _save_credentials(rows, root)
        return True
    return False


def credential_value(record_id: str, *,
                     root: Optional[Path | str] = None) -> str:
    row = _credentials(root).get(str(record_id)) or {}
    return str(row.get("value") or "")


def credential_value_for_env(env_name: str, *,
                             root: Optional[Path | str] = None) -> str:
    """A stored credential whose recorded env name matches ``env_name``.

    Older saved credentials can be keyed under a provider alias (for example
    ``amd-radeon`` while the policy record is ``amd``); the env name is the
    stable link between the two.
    """
    wanted = str(env_name or "").strip()
    if not wanted:
        return ""
    for row in _credentials(root).values():
        if isinstance(row, Mapping) and str(row.get("env") or "").strip() == wanted:
            value = str(row.get("value") or "")
            if value:
                return value
    return ""


def key_state(record: Mapping[str, Any], *,
              root: Optional[Path | str] = None) -> Dict[str, Any]:
    """Return presence and source, never the value."""
    record_id = str(record.get("id") or "")
    env = str(record.get("api_key_env") or "")
    if record_id and credential_value(record_id, root=root):
        return {"state": "present", "source": "stored", "env": env,
                "required": bool(record.get("key_required", True))}
    if env and os.environ.get(env):
        return {"state": "present", "source": "environment", "env": env,
                "required": bool(record.get("key_required", True))}
    if record.get("key_required", True) is False:
        return {"state": "none", "source": "none", "env": env,
                "required": False}
    if env:
        return {"state": "missing", "source": "none", "env": env,
                "required": True}
    return {"state": "missing", "source": "none", "env": "",
            "required": True}


def view_record(record: Mapping[str, Any], *,
                root: Optional[Path | str] = None) -> Dict[str, Any]:
    key = key_state(record, root=root)
    models = list(record.get("models") or [])
    listed = [str(row.get("id")) for row in models if isinstance(row, dict)]
    model = str(record.get("model") or "")
    # PART 363: a default the saved list no longer carries is a *fact*, printed
    # as `not-in-list`, not a value quietly kept and later sent to an endpoint
    # that answers 404. The surfaces block on it (§363.3) rather than repairing
    # it behind the operator's back.
    if not model:
        model_state, default_in_list = "none", None
    elif not listed:
        model_state, default_in_list = "no-list", None
    elif model in listed:
        model_state, default_in_list = "in-list", True
    else:
        model_state, default_in_list = "not-in-list", False
    # A hand-edited file can carry a subset member the list does not: the view
    # is the boundary that never shows a chip for it.
    curated = [value for value in record.get("curated") or [] if value in listed]
    free = [value for value in record.get("free") or [] if value in listed]
    return {
        "id": record.get("id"),
        "provider": record.get("provider"),
        "display_name": record.get("display_name") or record.get("provider"),
        "base_url": record.get("base_url"),
        "api_protocol": record.get("api_protocol") or DEFAULT_PROTOCOL,
        "api_key_env": record.get("api_key_env") or "",
        "key_state": key["state"],
        "key_source": key["source"],
        "key_required": key["required"],
        "model": model,
        "models": models,
        "model_count": len(models),
        "model_state": model_state,
        "default_in_list": default_in_list,
        "curated": curated,
        "free": free,
        "free_candidates": free_candidates(models, free),
        "source": record.get("source") or "ui",
        "updated_at": record.get("updated_at"),
    }


def view_records(root: Optional[Path | str] = None) -> List[Dict[str, Any]]:
    return [view_record(row, root=root) for row in records(root)]


# ---------------------------------------------------------------- mappings

def _normalize_mapping(value: Any) -> Dict[str, Any]:
    if isinstance(value, str):
        return {"provider_id": value, "model_id": "", "enabled": True}
    if not isinstance(value, dict):
        return {"provider_id": "", "model_id": "", "enabled": True}
    return {
        "provider_id": str(value.get("provider_id") or ""),
        "model_id": str(value.get("model_id") or ""),
        "enabled": value.get("enabled") is not False,
    }


def load_mappings(*, config: Optional[Mapping[str, Any]] = None,
                  root: Optional[Path | str] = None) -> Dict[str, Dict[str, Any]]:
    stored: Dict[str, Any] = {}
    if isinstance(config, Mapping):
        overrides = config.get("routing_overrides") or {}
        if isinstance(overrides, Mapping):
            raw = overrides.get("harness_mappings") or {}
            if isinstance(raw, Mapping):
                stored.update(raw)
    path = state_dir(root) / MAPPINGS_FILE
    if path.exists():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise RecordError("harness mappings are unreadable: %s" % exc,
                              code="config_unreadable", field="mappings") from exc
        if not isinstance(payload, dict):
            raise RecordError("harness mappings are not an object",
                              code="config_unreadable", field="mappings")
        raw = payload.get("mappings", payload)
        if not isinstance(raw, dict):
            raise RecordError("harness mappings are not an object",
                              code="config_unreadable", field="mappings")
        stored.update(raw)
    return {str(harness): _normalize_mapping(value)
            for harness, value in sorted(stored.items())}


def save_mappings(mappings: Mapping[str, Any], *,
                  root: Optional[Path | str] = None) -> Dict[str, Any]:
    cleaned = {str(harness): _normalize_mapping(value)
               for harness, value in mappings.items()}
    _write_json(state_dir(root) / MAPPINGS_FILE,
                {"version": 1, "mappings": cleaned}, private=True)
    return cleaned


def delete_mapping(harness_id: str, *,
                   root: Optional[Path | str] = None) -> bool:
    maps = load_mappings(root=root)
    if harness_id not in maps:
        return False
    maps.pop(harness_id, None)
    save_mappings(maps, root=root)
    return True


def mapping_problems(harness_id: str, *,
                     root: Optional[Path | str] = None) -> List[str]:
    """Why this harness's route cannot dispatch. Empty means it can."""
    maps = load_mappings(root=root)
    route = maps.get(harness_id)
    if not route:
        return []
    if not route.get("enabled", True):
        return ["disabled by the operator"]
    provider_id = str(route.get("provider_id") or "")
    if not provider_id:
        return ["no provider is bound"]
    target = record(provider_id, root)
    if target is None:
        return ["provider %s does not exist" % provider_id]
    model = str(route.get("model_id") or target.get("model") or "")
    if not model:
        return ["no model is selected"]
    listed = [str(row.get("id")) for row in target.get("models") or []]
    if listed and model not in listed:
        return ["model %s is not in the saved list" % model]
    state = key_state(target, root=root)
    if state["required"] and state["state"] != "present":
        return ["key %s is missing" % (state["env"] or "(no variable)")]
    return []


def apply_routing(config: Mapping[str, Any], *,
                  root: Optional[Path | str] = None) -> Dict[str, Any]:
    """Return a config whose agents carry their mapped provider and model.

    The original config is not mutated: a run's receipt is built from the file,
    and a route is a dispatch-time fact, not a config rewrite. A harness the
    operator disabled is removed from the runnable pool; a route that cannot
    dispatch is left in place with ``_route_error`` so the readiness gate has
    already refused it before this function is called.
    """
    out = copy.deepcopy(dict(config))
    maps = load_mappings(config=config, root=root)
    agents: List[Dict[str, Any]] = []
    for agent in out.get("agents", []) or []:
        harness = str(agent.get("id"))
        route = maps.get(harness)
        if route and not route.get("enabled", True):
            continue
        if route and route.get("provider_id"):
            target = record(str(route["provider_id"]), root)
            if target is not None:
                model = str(route.get("model_id") or target.get("model") or "")
                agent = dict(agent)
                agent["api_base"] = target.get("base_url") or agent.get("api_base")
                agent["api_backend"] = model or agent.get("api_backend")
                if target.get("api_key_env"):
                    agent["api_key_env"] = target["api_key_env"]
                agent["api_protocol"] = target.get("api_protocol") or DEFAULT_PROTOCOL
                agent["key_required"] = target.get("key_required", True)
                agent["_route_id"] = target.get("id")
                agent["_credential_id"] = (target.get("id")
                                            if credential_value(str(target.get("id")),
                                                                root=root) else None)
        agents.append(agent)
    out["agents"] = agents
    return out


def resolve_agent_key(agent: Mapping[str, Any], *,
                      root: Optional[Path | str] = None) -> str:
    """The value the spawner sends. Stored first, then the named environment."""
    ref = str(agent.get("_credential_id") or "")
    if ref:
        value = credential_value(ref, root=root)
        if value:
            return value
    env = str(agent.get("api_key_env") or "")
    return os.environ.get(env, "") if env else ""


# ------------------------------------------------------------------ status

def harness_status(config: Mapping[str, Any], *,
                   root: Optional[Path | str] = None,
                   agent_mode: str = "offline") -> Dict[str, Any]:
    """One row per configured harness, with the effective provider and model."""
    maps = load_mappings(config=config, root=root)
    providers = {str(row.get("id")): row for row in records(root)}
    key_required = str(agent_mode).lower() == "http"
    statuses: Dict[str, Any] = {}
    for agent in config.get("agents", []) or []:
        harness = str(agent.get("id"))
        route = maps.get(harness)
        enabled = bool(route.get("enabled", True)) if route else True
        declared_model = str(agent.get("api_backend", ""))
        default_provider = "deepseek" if "deepseek" in declared_model else str(
            agent.get("harness") or harness)
        default_id = "%s/%s" % (default_provider, declared_model)
        problems: List[str] = []
        provider_id = default_id
        provider: Dict[str, Any] = {}
        model = declared_model
        if route is not None:
            provider_id = str(route.get("provider_id") or "")
            if not provider_id:
                problems.append("no provider is bound")
            else:
                provider = providers.get(provider_id) or {}
                if not provider:
                    problems.append("provider %s does not exist" % provider_id)
                else:
                    model = str(route.get("model_id") or provider.get("model") or "")
                    if not model:
                        problems.append("no model is selected")
        if not enabled:
            problems.append("disabled by the operator")
        env = str(provider.get("api_key_env") or agent.get("api_key_env") or "")
        if provider:
            state = key_state(provider, root=root)
        else:
            stored = bool(env and os.environ.get(env))
            state = {"state": ("present" if stored else ("missing" if env else "none")),
                     "source": ("environment" if stored else "none"),
                     "env": env, "required": key_required}
        if key_required and state["required"] and state["state"] != "present":
            problems.append("key %s is missing" % (state["env"] or "(no variable)"))
        if provider and not str(provider.get("base_url") or ""):
            problems.append("provider has no base URL")
        schedulable = not problems
        statuses[harness] = {
            "id": harness,
            "current_endpoint": declared_model,
            "declared_endpoint": model,
            "provider_id": provider_id,
            "provider": provider.get("provider") or default_provider,
            "route_provider": provider.get("provider") or default_provider,
            "route_model": model,
            "base_url": provider.get("base_url") or agent.get("api_base") or "",
            "api_protocol": provider.get("api_protocol") or "openai-chat",
            "model_applied": bool(route and provider and model),
            "enabled": enabled,
            "bound": route is not None and bool(route.get("provider_id")),
            "key_state": state["state"],
            "key_source": state["source"],
            "key_present": state["state"] == "present",
            "key_required": bool(state["required"]),
            "key_variable": state["env"] or None,
            "schedulable": schedulable,
            "sched": "routable" if schedulable else "blocked",
            "last_error": "; ".join(problems) or None,
            "source": "workflow" if route else "config",
            "declared": True,
        }
    routable = sum(1 for row in statuses.values() if row["schedulable"])
    return {"statuses": statuses, "routable": routable, "total": len(statuses),
            "agent_mode": agent_mode, "key_required": key_required,
            "providers_configured": len(providers),
            "checked_at": time.time(), "observed": True}
