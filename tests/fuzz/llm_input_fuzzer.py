"""Deterministic fuzzer for LLM-input validators (seeded, runnable CLI).

Absolute path:
    /opt/peerforge

Generates mutated inputs with a seeded :class:`random.Random` instance
(truncation, unicode edge cases, oversize payloads up to ``MAX_BYTES``
(200 KiB), control characters, empty/whitespace inputs) and feeds each
one to fail-open target validators. A validator must never raise: any
escaping exception is a crash, recorded as one JSONL line and counted
in the summary. The fuzzer itself treats crashes as findings, so one
bad input cannot abort the campaign (fail-open harness).

Run with ``python tests/fuzz/llm_input_fuzzer.py --cases 200 --seed 7``.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time

MAX_BYTES = 200 * 1024
DEFAULT_CASES = 200
DEFAULT_SEED = 20260928

UNICODE_PROBES = [
    "caf\u00e9",
    "\u202eRTL override",
    "\u200bzero-width-space",
    "\U0001f600 emoji",
    "e\u0301 combining mark",
    "\u0000 embedded nul as text",
    "\u2028 line separator",
    "\u2029 paragraph separator",
    "\ufffd replacement char",
    "\u00a0 non-breaking space",
]

CONTROL_PROBES = ["\x00", "\x01\x02\x03", "\x1b[31mred\x1b[0m", "\x7f", "\r", "\r\n", "\t", "\x0b\x0c"]

MUTATIONS = ("truncate", "unicode", "oversize", "control", "empty", "repeat", "splice")


def validate_prompt_length(text) -> dict:
    """Fail-open length gate: oversize input is refused, never raises."""
    try:
        if not isinstance(text, str):
            return {"ok": False, "reason": "non-string input refused"}
        size = len(text.encode("utf-8", errors="replace"))
        if size > MAX_BYTES:
            return {"ok": False, "reason": "input exceeds 200 KiB cap", "bytes": size}
        if not text.strip():
            return {"ok": False, "reason": "empty input refused"}
        return {"ok": True, "chars": len(text), "bytes": size}
    except Exception as exc:
        return {"ok": False, "reason": "internal error contained: %s" % type(exc).__name__}


def validate_json_envelope(text) -> dict:
    """Fail-open JSON envelope check: corrupt input refused, never raises."""
    try:
        if not isinstance(text, str):
            return {"ok": False, "reason": "non-string input refused"}
        if len(text.encode("utf-8", errors="replace")) > MAX_BYTES:
            return {"ok": False, "reason": "input exceeds 200 KiB cap"}
        if not text.strip():
            return {"ok": False, "reason": "empty input refused"}
        try:
            payload = json.loads(text)
        except ValueError:
            return {"ok": False, "reason": "malformed JSON refused"}
        if not isinstance(payload, dict):
            return {"ok": False, "reason": "top-level JSON must be an object"}
        return {"ok": True, "keys": sorted([str(key) for key in payload.keys()])}
    except Exception as exc:
        return {"ok": False, "reason": "internal error contained: %s" % type(exc).__name__}


def validate_symbol_name(text) -> dict:
    """Fail-open symbol gate: unsafe names refused, never raises."""
    try:
        if not isinstance(text, str):
            return {"ok": False, "reason": "non-string input refused"}
        cleaned = text.strip()
        if not cleaned:
            return {"ok": False, "reason": "empty symbol refused"}
        if len(cleaned.encode("utf-8", errors="replace")) > 256:
            return {"ok": False, "reason": "symbol exceeds 256 bytes"}
        for char in cleaned:
            if char.isspace() or char in "<>\"'&;|`${}\x00":
                return {"ok": False, "reason": "unsafe character refused"}
        return {"ok": True, "symbol": cleaned}
    except Exception as exc:
        return {"ok": False, "reason": "internal error contained: %s" % type(exc).__name__}


TARGETS = {
    "prompt_length": validate_prompt_length,
    "json_envelope": validate_json_envelope,
    "symbol_name": validate_symbol_name,
}

SEED_CORPUS = [
    '{"prompt": "summarise this report"}',
    "PART 241",
    "INV-2862",
    "Hello, world!",
    '{"role": "user", "content": "hi"}',
    "define the term precisely",
]


def mutate(rng: random.Random, seed_text: str) -> tuple[str, str]:
    """Apply one deterministic mutation; returns ``(kind, mutated)``."""
    kind = rng.choice(MUTATIONS)
    if kind == "truncate":
        cut = rng.randint(0, len(seed_text))
        return kind, seed_text[:cut]
    if kind == "unicode":
        probe = rng.choice(UNICODE_PROBES)
        at = rng.randint(0, len(seed_text))
        return kind, seed_text[:at] + probe + seed_text[at:]
    if kind == "oversize":
        unit = rng.choice([seed_text or "x", "\u00e9", "ab\x00cd"])
        repeats = MAX_BYTES // max(1, len(unit.encode("utf-8", errors="replace"))) + rng.randint(1, 64)
        grown = (unit * repeats)[: MAX_BYTES + rng.randint(1, 4096)]
        return kind, grown
    if kind == "control":
        probe = rng.choice(CONTROL_PROBES)
        at = rng.randint(0, len(seed_text))
        return kind, seed_text[:at] + probe + seed_text[at:]
    if kind == "empty":
        return kind, rng.choice(["", " ", "\t", "\n", "\r\n", "\u00a0"])
    if kind == "repeat":
        return kind, (seed_text or "x") * rng.randint(1, 5000)
    at = rng.randint(0, len(seed_text))
    other = rng.choice(SEED_CORPUS)
    cut = rng.randint(0, len(other))
    return kind, seed_text[:at] + other[:cut] + seed_text[at:]


def run_campaign(cases: int = DEFAULT_CASES, seed: int = DEFAULT_SEED, output: str | None = None) -> dict:
    """Run the fuzz campaign; returns a summary dict (never raises)."""
    if isinstance(cases, bool) or not isinstance(cases, int) or cases < 1:
        raise ValueError("cases must be an int >= 1")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an int")
    rng = random.Random(seed)
    records: list[dict] = []
    crashes = 0
    violations = 0
    for case in range(cases):
        seed_text = rng.choice(SEED_CORPUS)
        kind, mutated = mutate(rng, seed_text)
        raw_size = len(mutated.encode("utf-8", errors="replace"))
        if raw_size > MAX_BYTES:
            violations += 1
        for target_name in sorted(TARGETS.keys()):
            func = TARGETS[target_name]
            started = time.time()
            try:
                result = func(mutated)
                elapsed_ms = (time.time() - started) * 1000.0
                if not isinstance(result, dict) or "ok" not in result:
                    crashes += 1
                    records.append(
                        {
                            "case": case,
                            "seed": seed,
                            "mutation": kind,
                            "target": target_name,
                            "crashed": True,
                            "error": "validator returned a malformed verdict",
                            "elapsed_ms": elapsed_ms,
                        }
                    )
            except Exception as exc:
                elapsed_ms = (time.time() - started) * 1000.0
                crashes += 1
                records.append(
                    {
                        "case": case,
                        "seed": seed,
                        "mutation": kind,
                        "target": target_name,
                        "crashed": True,
                        "error": "%s: %s" % (type(exc).__name__, str(exc)[:300]),
                        "elapsed_ms": elapsed_ms,
                    }
                )
    summary = {
        "seed": seed,
        "cases": cases,
        "target_count": len(TARGETS),
        "crashes": crashes,
        "oversize_inputs_generated": violations,
        "max_bytes": MAX_BYTES,
        "ok": crashes == 0,
    }
    if output:
        parent = os.path.dirname(os.path.abspath(output))
        os.makedirs(parent, exist_ok=True)
        with open(output, "w", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record, sort_keys=True) + "\n")
            handle.write(json.dumps({"summary": summary}, sort_keys=True) + "\n")
        summary["output"] = output
        summary["records"] = len(records)
    return summary


def main(argv: list[str] | None = None) -> int:
    """CLI: run the deterministic fuzz campaign and print the summary."""
    parser = argparse.ArgumentParser(description="Seeded fuzzer for LLM-input validators")
    parser.add_argument("--cases", type=int, default=DEFAULT_CASES, help="mutated inputs to generate")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="deterministic seed")
    parser.add_argument("--output", default=None, help="JSONL path for crash records")
    args = parser.parse_args(argv)
    try:
        summary = run_campaign(cases=args.cases, seed=args.seed, output=args.output)
    except ValueError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    print(json.dumps(summary, sort_keys=True, indent=2))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
