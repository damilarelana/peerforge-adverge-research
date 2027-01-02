#!/usr/bin/env python3
"""The one local-model policy shared by all five PeerForge applications.

The policy is ``config/local_model_policy.json`` in every repository, byte-
identical and pinned by ``tests/test_local_model_policy.py`` in the research
tree. It answers three questions that used to be answered by five different
config files:

* which local model is active, and at what window (4K, not 8K);
* which small models are the fallback roster (MiniCPM5 then LFM2.5);
* which engine is manual and exclusive (Strata at 8K, never a fallback).

The loader is standard-library only and never reads a credential. A malformed
policy raises :class:`PolicyError` with the field named.

    python3 scripts/local_model_policy.py show [--json]
    python3 scripts/local_model_policy.py validate
    python3 scripts/local_model_policy.py context ENGINE MODEL
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATH = ROOT / "config" / "local_model_policy.json"
ENV = "PEERFORGE_LOCAL_POLICY"
LOCAL_ENGINES = ("ollama", "llamacpp", "vllm")
CLOUD_PROVIDERS = ("token-harbour", "nvidia", "amd", "openrouter")


class PolicyError(ValueError):
    """A policy value was refused; the message names the field."""

    def __init__(self, message: str, field: str = "policy"):
        super().__init__(message)
        self.field = field


def path(override: Optional[Path | str] = None) -> Path:
    if override:
        return Path(override)
    env = os.environ.get(ENV, "").strip()
    return Path(env).expanduser() if env else DEFAULT_PATH


def _positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise PolicyError("%s must be a positive integer" % field, field)
    return value


def validate(payload: Any) -> Dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise PolicyError("the policy is not an object")
    for key in ("schema_version", "active", "fallback_roster", "context",
                "strata", "providers"):
        if key not in payload:
            raise PolicyError("missing %s" % key, key)
    if payload.get("schema_version") != 1:
        raise PolicyError("schema_version must be 1", "schema_version")
    active = payload.get("active")
    if not isinstance(active, Mapping):
        raise PolicyError("active must be an object", "active")
    engine = str(active.get("engine") or "")
    model = str(active.get("model") or "")
    if not engine or not model:
        raise PolicyError("active.engine and active.model are required", "active")
    window = _positive_int(active.get("context_window"), "active.context_window")
    context = payload.get("context")
    if not isinstance(context, Mapping):
        raise PolicyError("context must be an object", "context")
    local = _positive_int(context.get("local_window"), "context.local_window")
    ceiling = _positive_int(context.get("local_ceiling"), "context.local_ceiling")
    if local > ceiling:
        raise PolicyError("context.local_window exceeds local_ceiling",
                          "context.local_window")
    fallback = payload.get("fallback_roster")
    if not isinstance(fallback, list) or not fallback:
        raise PolicyError("fallback_roster must be a non-empty list",
                          "fallback_roster")
    for index, item in enumerate(fallback):
        if not isinstance(item, str) or not item.strip():
            raise PolicyError("fallback_roster[%d] must be a model id" % index,
                              "fallback_roster")
    strata = payload.get("strata")
    if not isinstance(strata, Mapping):
        raise PolicyError("strata must be an object", "strata")
    _positive_int(strata.get("context_window"), "strata.context_window")
    if strata.get("exclusive") is not True:
        raise PolicyError("strata.exclusive must be true", "strata.exclusive")
    if strata.get("fallback") is not False:
        raise PolicyError("strata.fallback must be false", "strata.fallback")
    providers = payload.get("providers")
    if not isinstance(providers, Mapping):
        raise PolicyError("providers must be an object", "providers")
    for name in LOCAL_ENGINES:
        entry = providers.get(name)
        if not isinstance(entry, Mapping):
            raise PolicyError("missing local provider %s" % name, "providers")
        _positive_int(entry.get("context_window"), "providers.%s.context_window" % name)
        if int(entry["context_window"]) > ceiling:
            raise PolicyError("providers.%s.context_window exceeds the local ceiling"
                              % name, "providers.%s.context_window" % name)
    for name in CLOUD_PROVIDERS:
        entry = providers.get(name)
        if not isinstance(entry, Mapping):
            raise PolicyError("missing cloud provider %s" % name, "providers")
        if not str(entry.get("base_url") or "").startswith("https://"):
            raise PolicyError("providers.%s.base_url must be https" % name,
                              "providers.%s.base_url" % name)
    if window > ceiling:
        raise PolicyError("active.context_window exceeds the local ceiling", "active")
    return dict(payload)


def load(override: Optional[Path | str] = None) -> Dict[str, Any]:
    target = path(override)
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PolicyError("cannot read %s: %s" % (target, exc)) from exc
    return validate(payload)


def context_window(engine: str, model: str = "",
                   override: Optional[Path | str] = None) -> int:
    payload = load(override)
    active = payload["active"]
    if engine == active.get("engine") and (not model or model == active.get("model")):
        return int(active["context_window"])
    entry = payload["providers"].get(engine) or {}
    window = entry.get("context_window")
    if window:
        return int(window)
    if engine == "strata":
        return int(payload["strata"]["context_window"])
    return int(payload["context"]["unknown_local_window"])


def summary(override: Optional[Path | str] = None) -> Dict[str, Any]:
    payload = load(override)
    return {
        "active": payload["active"],
        "fallback_roster": payload["fallback_roster"],
        "context": payload["context"],
        "strata": payload["strata"],
        "providers": sorted(payload["providers"]),
    }


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("show", "validate", "context"))
    parser.add_argument("engine", nargs="?")
    parser.add_argument("model", nargs="?")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--policy", default=None)
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        if args.command == "validate":
            load(args.policy)
            print("local model policy: valid")
            return 0
        if args.command == "context":
            if not args.engine:
                parser.error("context needs ENGINE [MODEL]")
            print(context_window(args.engine, args.model or "", args.policy))
            return 0
        data = summary(args.policy)
        if args.json:
            print(json.dumps(data, indent=2, sort_keys=True))
        else:
            print("active: %s/%s @ %s" % (
                data["active"]["engine"], data["active"]["model"],
                data["active"]["context_window"]))
            print("fallback: %s" % ", ".join(data["fallback_roster"]))
            print("strata: %s @ %s (exclusive=%s, fallback=%s)" % (
                data["strata"]["mode"], data["strata"]["context_window"],
                data["strata"]["exclusive"], data["strata"]["fallback"]))
            print("providers: %s" % ", ".join(data["providers"]))
    except PolicyError as exc:
        print("local model policy: %s" % exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
