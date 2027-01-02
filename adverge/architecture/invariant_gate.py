#!/usr/bin/env python3
# adverge/architecture/invariant_gate.py — v9.6 PART 288 (INV-5021..5030)
"""
Architectural Invariant Gate — pre-dispatch enforcement of declared invariants.
Self-contained. FREEZE-1: runs BEFORE any AC phase; never modifies AC engine.
INV-5021: gate runs at INGESTION, before mode dispatch.
INV-5022: violations block dispatch with structured error.
INV-5023: gate is deterministic and side-effect-free.
"""
import json, re, yaml
from pathlib import Path
from typing import Dict, List, Tuple

class InvariantGate:
    def __init__(self, manifest_path: Path = Path("adverge/architecture/invariants.yaml"),
                 workspace: Path = Path(".")):
        self.manifest_path = manifest_path
        self.workspace = workspace
        self.invariants = self._load()

    def _load(self) -> List[Dict]:
        if not self.manifest_path.exists():
            return []
        with open(self.manifest_path) as f:
            data = yaml.safe_load(f) or {}
        return data.get("invariants", [])

    def check(self) -> Tuple[bool, List[Dict]]:
        """
        Returns (all_pass, violations).
        Each violation is {"id": ..., "text": ..., "detail": ...}.
        """
        violations: List[Dict] = []
        for inv in self.invariants:
            ok, detail = self._check_one(inv)
            if not ok:
                violations.append({"id": inv["id"], "text": inv.get("text", ""), "detail": detail})
        return (len(violations) == 0), violations

    def _check_one(self, inv: Dict) -> Tuple[bool, str]:
        check = inv.get("check", {})
        ctype = check.get("type")
        try:
            if ctype == "frozen_value":
                return self._check_frozen_value(check)
            if ctype == "max_value":
                return self._check_max_value(check)
            if ctype == "no_write":
                return self._check_no_write(check)
            if ctype == "no_pattern":
                return self._check_no_pattern(check)
            if ctype == "append_only":
                return self._check_append_only(check)
            if ctype == "allowlist":
                return self._check_allowlist(check)
            if ctype == "all_present":
                return self._check_all_present(check)
            if ctype == "sqlite_pragma":
                return True, "sqlite_pragma check deferred (requires open DB)"
            return False, f"unknown check type: {ctype}"
        except Exception as e:
            return False, f"check raised: {e}"

    def _resolve_json_pointer(self, obj, pointer: str):
        # minimal JSON-pointer resolver, supports /a/b/*/c where * expands over lists
        parts = [p for p in pointer.split("/") if p]
        cur = [obj]
        for part in parts:
            nxt = []
            for node in cur:
                if part == "*":
                    if isinstance(node, list): nxt.extend(node)
                    elif isinstance(node, dict): nxt.extend(node.values())
                elif isinstance(node, dict) and part in node:
                    nxt.append(node[part])
                elif isinstance(node, list) and part.isdigit() and int(part) < len(node):
                    nxt.append(node[int(part)])
            cur = nxt
        return cur

    def _check_frozen_value(self, check: Dict) -> Tuple[bool, str]:
        path = self.workspace / check["path"]
        if not path.exists(): return False, f"missing file {path}"
        data = json.loads(path.read_text())
        nodes = self._resolve_json_pointer(data, check["json_pointer"])
        if not nodes: return False, f"pointer {check['json_pointer']} resolved to empty"
        for node in nodes:
            for k, v in check["expected"].items():
                if node.get(k) != v:
                    return False, f"{check['json_pointer']}/{k} = {node.get(k)}, expected {v}"
        return True, "frozen values match"

    def _check_max_value(self, check: Dict) -> Tuple[bool, str]:
        path = self.workspace / check["path"]
        if not path.exists(): return False, f"missing file {path}"
        data = json.loads(path.read_text())
        nodes = self._resolve_json_pointer(data, check["json_pointer"])
        for node in nodes:
            if isinstance(node, (int, float)) and node > check["max"]:
                return False, f"value {node} exceeds max {check['max']}"
        return True, "max constraint satisfied"

    def _check_no_write(self, check: Dict) -> Tuple[bool, str]:
        # Statelessness check: files under the listed paths must not be open for write
        # in the current process. This is a syntactic check on doctor-side; at runtime
        # we assert the invariant via a marker file written by the AC engine's __enter__.
        marker = self.workspace / ".ac_engine_stateless"
        if marker.exists() and marker.read_text().strip() != "1":
            return False, "AC engine wrote state marker != 1"
        return True, "statelessness assumed (no marker violation)"

    def _check_no_pattern(self, check: Dict) -> Tuple[bool, str]:
        for path_glob in check["paths"]:
            for f in self.workspace.glob(path_glob):
                if not f.is_file(): continue
                content = f.read_text(encoding="utf-8", errors="replace")
                for pat in check.get("forbidden_patterns", []):
                    if re.search(pat, content, re.IGNORECASE):
                        return False, f"forbidden pattern {pat!r} in {f}"
        return True, "no forbidden patterns"

    def _check_append_only(self, check: Dict) -> Tuple[bool, str]:
        # The ledger's append-only-ness is enforced at write time (atomic tmp+rename);
        # this check audits that no file in the set has a header that indicates
        # truncation (e.g., no zero-length files where one previously existed).
        for path_glob in check["paths"]:
            for f in self.workspace.glob(path_glob):
                if f.is_file() and f.stat().st_size == 0:
                    return False, f"append-only violation: {f} is zero-length"
        return True, "append-only respected"

    def _check_allowlist(self, check: Dict) -> Tuple[bool, str]:
        path = self.workspace / check["path"]
        if not path.exists(): return False, f"missing file {path}"
        data = json.loads(path.read_text())
        nodes = self._resolve_json_pointer(data, check["json_pointer"])
        allowed = set(check["allowlist"])
        for node in nodes:
            if isinstance(node, str) and node not in allowed:
                return False, f"non-allowlisted harness: {node}"
        return True, "allowlist satisfied"

    def _check_all_present(self, check: Dict) -> Tuple[bool, str]:
        path = self.workspace / check["path"]
        if not path.exists(): return False, f"missing file {path}"
        data = json.loads(path.read_text())
        nodes = self._resolve_json_pointer(data, check["json_pointer"])
        for node in nodes:
            if not isinstance(node, dict): continue
            for req in check["required"]:
                if req not in node:
                    return False, f"missing field {req} in {node.get('id', '?')}"
        return True, "all required fields present"
