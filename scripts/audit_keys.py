#!/usr/bin/env python3
"""Audit the secured key store against the providers each product routes to.

Never prints, logs or returns a key value. It answers three questions an
operator (and a test) can act on:

1. where is the store, what are its permissions, and is it inside a checkout
   (which the loader refuses to read)?
2. which provider slots does this product expect, and are they set?
3. with ``--probe``, does each provider record answer a one-word completion?
   Failures are reported as an error class and the first line of the message —
   provider/transport problems only, never the credential.

Exit codes: 0 when every expected slot is set and the store is safe, 1 when a
slot is missing or the store is unsafe, 2 on a usage error. ``--probe`` failures
are printed but advisory: a rate-limited or retired provider must not stop an
install.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from adverge.security import secrets_store  # noqa: E402

#: The provider slots the products route to when their records name one. A record
#: that expects a different env name is audited from the record itself.
EXPECTED_SLOTS = (
    "DEEPSEEK_API_KEY",
    "OPENROUTER_API_KEY",
    "AMD_API_KEY",
    "NVIDIA_API_KEY",
    "CLINE_API_KEY",
    "TOKEN_HABOUR_API_KEY",
)


def store_report() -> Dict[str, Any]:
    """Path, mode and in-checkout refusal state of the one shared store."""
    health = secrets_store.health()
    path = Path(str(health.get("path") or ""))
    return {
        "path": str(path),
        "exists": bool(health.get("exists")),
        "mode": health.get("mode"),
        "too_open": bool(health.get("too_open")),
        "in_checkout": bool(secrets_store.repo_root() in path.parents
                            if path.is_absolute() else False),
    }


def slot_report() -> Dict[str, bool]:
    return secrets_store.presence(EXPECTED_SLOTS)


def record_report() -> List[Dict[str, Any]]:
    """Provider records this product routes to and whether their key resolves."""
    rows: List[Dict[str, Any]] = []
    try:
        from adverge.routing import provider_store
        records = provider_store.records()
    except Exception:  # noqa: BLE001 - a product with another stack has no records
        return rows
    for record in records:
        env = str(record.get("api_key_env") or "")
        key = provider_store.resolve_agent_key(record)
        if not key and env:
            key = secrets_store.secret(env) or ""
        rows.append({"id": str(record.get("id") or ""),
                     "env": env or "(credential record)",
                     "set": bool(key)})
    return rows


def probe_report() -> List[Dict[str, Any]]:
    """One tiny completion per record; never includes the credential."""
    rows: List[Dict[str, Any]] = []
    try:
        from adverge.inference import chat
        from adverge.routing import provider_store
    except Exception:  # noqa: BLE001 - not every product uses this stack
        return rows
    try:
        secrets_store.load_env_file()
    except Exception:  # noqa: BLE001
        pass
    for record in provider_store.records():
        env = str(record.get("api_key_env") or "")
        key = provider_store.resolve_agent_key(record) or (
            secrets_store.secret(env) if env else "") or ""
        row: Dict[str, Any] = {"id": str(record.get("id") or "")}
        try:
            # 2048, not 16: a reasoning model spends output budget before its
            # visible answer, and a 16-token probe reports a false failure.
            chat.complete(record, "Reply with exactly: OK",
                          model=str(record.get("model") or ""), api_key=key,
                          max_tokens=2048, temperature=0.0, timeout=120.0)
            row["ok"] = True
        except Exception as exc:  # noqa: BLE001 - the class is the finding
            row["ok"] = False
            row["error"] = "%s: %s" % (type(exc).__name__,
                                       str(exc).split("\n")[0][:160])
        rows.append(row)
    return rows


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--probe", action="store_true",
                        help="also make one tiny completion per provider record")
    args = parser.parse_args(argv)
    store = store_report()
    slots = slot_report()
    records = record_report()
    probes = probe_report() if args.probe else []
    payload = {"store": store, "slots": slots, "records": records,
               "probes": probes}
    missing = [name for name, present in slots.items() if not present]
    failed_probes = [row for row in probes if not row.get("ok")]
    # Probes are advisory: a provider may be rate-limited, retired, or spend its
    # reasoning budget at that moment. The gate is the store posture and the
    # slots; a probe failure is reported (and visible) but does not fail the audit.
    ok = (not missing and not store.get("too_open")
          and not store.get("in_checkout"))
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print("store:", store["path"], "mode:", store["mode"],
              "too_open:", store["too_open"], "in_checkout:", store["in_checkout"])
        for name, present in slots.items():
            print("  %-24s %s" % (name, "set" if present else "MISSING"))
        for row in records:
            print("  provider %-14s env %-24s %s" % (
                row["id"], row["env"], "set" if row["set"] else "MISSING"))
        for row in probes:
            print("  probe %-14s %s" % (
                row["id"], "OK" if row.get("ok") else row.get("error")))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
