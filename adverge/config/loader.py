#!/usr/bin/env python3
# adverge/config/loader.py — config loader cache (PART 281 §281.13; restored missing leaf)
# Contract (determined by call sites):
#   read_global_config(path=None, force_reload=False) -> (dict, read_record)
#     - `read_record` says what actually happened: {"state", "path", "error"}
#         state "ok"          the file was read and parsed into an object
#         state "absent"      there is no file at the path (a first run)
#         state "unreadable"  the file exists and could not be read or parsed
#     - cached by resolved path together with its read record, so a second call
#       cannot disagree with the first about whether the file was readable
#   load_global_config(path=None, force_reload=False) -> dict
#     - path None  -> $ADVERGE_CONFIG, else <repo>/adverge/config.json
#     - cached by resolved path; second call returns cached object
#     - force_reload=True re-reads from disk and refreshes the cache
#     - returns {} for absent AND unreadable, because its callers predate the
#       distinction. A caller that must not treat "I could not read it" as
#       "there is nothing configured" calls read_global_config() and inspects
#       the state. PART 329 §329.2.
#   clear_config_cache() -> None (empties the cache)
# CHK-137/138. stdlib only. Never raises on missing file: returns {}.
# PART 329: unknown is not empty — a corrupt file is not a default config.

import json
import os
from pathlib import Path
from typing import Dict, Tuple

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "adverge" / "config.json"

# PART 337 §337.5: a packaged install lives under /usr/lib, which is read-only
# for the service (ProtectSystem=strict) and for every unprivileged CLI. The
# configuration is the one file the operator writes, so its path must be
# redirectable to a state directory. The wrapper and the unit set this; the
# default keeps a source checkout exactly where it was.
CONFIG_ENV = "ADVERGE_CONFIG"


def default_config_path() -> Path:
    """The configuration a write should target. Pure apart from the environment."""
    override = os.environ.get(CONFIG_ENV, "").strip()
    if not override:
        return DEFAULT_CONFIG
    candidate = Path(override).expanduser()
    return candidate if candidate.is_absolute() else ROOT / candidate

_cache: Dict[str, Dict] = {}
_reads: Dict[str, Dict] = {}

STATE_OK = "ok"
STATE_ABSENT = "absent"
STATE_UNREADABLE = "unreadable"


def _key(path: str | Path | None) -> str:
    if path is None:
        return str(default_config_path())
    return str(Path(path).resolve())


def _normalise_mode_block(config: Dict) -> None:
    """Rewrite mode spellings in place to their canonical ids.

    A mode is persisted in exactly one form. Configuration is a read ingress:
    `full_ac`, `FULL_AC`, `swarm-convergence` and `swarm_convergence` all mean
    the same mode, and every consumer that looks up `PLANS` or `MODES` must see
    the canonical id without each caller re-implementing the fold.
    """
    from adverge.modes.aliases import normalize_mode

    if "mode" in config and isinstance(config["mode"], str):
        config["mode"] = normalize_mode(config["mode"])
    pool = config.get("modes")
    if isinstance(pool, dict):
        config["modes"] = {normalize_mode(key): value
                           for key, value in pool.items()}


def read_global_config(
    path: str | Path | None = None, force_reload: bool = False
) -> Tuple[Dict, Dict]:
    """Return ``(config, read_record)``.

    ``read_record`` is one of::

        {"state": "ok",         "path": "...", "error": ""}
        {"state": "absent",     "path": "...", "error": ""}
        {"state": "unreadable", "path": "...", "error": "<sentence>"}

    The three states are deliberately not two. A missing file is a first run
    and the documented defaults apply. A file that is present and cannot be
    read — wrong permissions, a directory where a file belongs, invalid JSON,
    a JSON array where an object belongs — is not a default config: it is an
    operator edit that did not take effect, and every consumer that silently
    reads defaults would ignore budgets, providers and mode rules without
    saying so.
    """
    key = _key(path)
    if not force_reload and key in _cache:
        return _cache[key], _reads[key]

    target = Path(key)
    if not target.exists():
        config, read = {}, {"state": STATE_ABSENT, "path": key, "error": ""}
    else:
        try:
            raw = target.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            config = {}
            read = {"state": STATE_UNREADABLE, "path": key,
                    "error": "cannot read the file: %s" % exc}
        else:
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError as exc:
                config = {}
                read = {"state": STATE_UNREADABLE, "path": key,
                        "error": "invalid JSON at line %d column %d: %s"
                                 % (exc.lineno, exc.colno, exc.msg)}
            else:
                if isinstance(parsed, dict):
                    config = parsed
                    _normalise_mode_block(config)
                    read = {"state": STATE_OK, "path": key, "error": ""}
                else:
                    config = {}
                    read = {"state": STATE_UNREADABLE, "path": key,
                            "error": "top-level value is %s, not an object"
                                     % type(parsed).__name__}

    _cache[key] = config
    _reads[key] = read
    return config, read


def load_global_config(path: str | Path | None = None, force_reload: bool = False) -> Dict:
    """Load global JSON config with per-path caching.

    Compatibility surface: returns a dict, never raises, and returns ``{}``
    both when the file is absent and when it is unreadable. Code that must
    tell those apart calls :func:`read_global_config`. PART 329 §329.2.
    """
    return read_global_config(path, force_reload)[0]


def config_read_state(path: str | Path | None = None) -> Dict:
    """The read record for a path, from the cache when it holds one."""
    key = _key(path)
    if key in _reads:
        return dict(_reads[key])
    return dict(read_global_config(path)[1])


def clear_config_cache() -> None:
    """Empty the loader cache."""
    _cache.clear()
    _reads.clear()
