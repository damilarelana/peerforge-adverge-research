"""Executable final verification stacked onto the adversarial workflow gate.

Non-math work is a pure pass-through (``status="not_applicable"``).  For
math-shaped work this gate adds the executable half of the OpenStriker release
gates to the existing critic/formal gate rather than creating a parallel
pipeline:

* dual-mode Python exact-verifier replay (``-I -B`` and ``-O``) with a memory
  cap, timeout and JSON-float guard;
* Lean 4 build and optional ``#print axioms`` allowlist audit;
* cross-family Hostile Striker receipt and isolated Blind Referee receipt
  validation (mutation controls, clean-room checker SHA-256, input isolation).

A clean result still is not a theorem-truth oracle; the statement-to-proof
mapping remains the Blind Referee's job and is recorded in residual trust.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from adverge.adversarial import formal_strictness as _formal

SCHEMA = "adverge.final_verification/1"
FONT_STRICTNESS = "final_verification"
STANDARD_AXIOMS = frozenset({"propext", "Classical.choice", "Quot.sound"})
JSON_FLOAT_EXIT = 97
JSON_FLOAT_GUARD = """
import json, os, runpy, sys
original_init = json.JSONDecoder.__init__
def reject(token):
    sys.stderr.write("JSON decoding produced a float from the number " + token[:60] + chr(10))
    sys.stderr.flush()
    os._exit(97)
def guarded_init(self, **kwargs):
    for name in ("parse_float", "parse_constant"):
        if kwargs.get(name) is None:
            kwargs[name] = reject
    original_init(self, **kwargs)
json.JSONDecoder.__init__ = guarded_init
json._default_decoder = json.JSONDecoder()
runpy.run_path(sys.argv.pop(1), run_name="__main__")
"""
DEPENDS_RE = re.compile(r"'([^\n]+)' depends on axioms:\s*\[([^\]]*)\]")
NO_AXIOMS_RE = re.compile(r"'([^\n]+)' does not depend on any axioms")
VERIFIER_PATH_RE = re.compile(r"(?:verify|verifier|check|certificate|cert|proof|exact|audit)", re.I)
ISOLATED_EXTENSIONS = {
    ".tex", ".csv", ".tsv", ".json", ".txt", ".dat", ".cert", ".npz",
    ".npy", ".yaml", ".yml", ".gz", ".zip",
}
HOSTILE_NAMES = (
    "hostile_striker.json",
    "referee/hostile_striker.json",
    "verification/hostile_striker.json",
)
BLIND_NAMES = (
    "blind_referee.json",
    "referee/blind_referee.json",
    "verification/blind_referee.json",
)

RESIDUAL_STATEMENT_MAPPING = (
    "Static and executable checks do not prove that the formal statement "
    "matches the prose theorem; that requires the Blind Referee receipt."
)


def _config_block(config: Optional[Mapping[str, Any]]) -> Mapping[str, Any]:
    if not isinstance(config, Mapping):
        return {}
    direct = config.get("final_verification")
    if isinstance(direct, Mapping):
        return direct
    gate = config.get("adversarial_gate")
    if isinstance(gate, Mapping) and isinstance(gate.get("final_verification"), Mapping):
        return gate["final_verification"]
    return {}


def _int_setting(block: Mapping[str, Any], key: str, default: int, minimum: int = 1) -> int:
    value = block.get(key, default)
    try:
        return max(minimum, int(value))
    except (TypeError, ValueError):
        return default


def _float_setting(block: Mapping[str, Any], key: str, default: float, minimum: float = 0.1) -> float:
    value = block.get(key, default)
    try:
        return max(minimum, float(value))
    except (TypeError, ValueError):
        return default


def _digest(*parts: Any) -> str:
    payload = "|".join(str(part) for part in parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _violation(*, category: str, title: str, file: str = "", line: int = 0,
               clause: str = "", impact: str = "", remediation: str = "",
               evidence: str = "", severity: str = "high",
               source: str = "final_verification") -> Dict[str, Any]:
    material = "%s|%s|%s|%s|%s" % (category, title, clause, file, line)
    return {
        "id": "final-%s" % _digest(material)[:12],
        "severity": severity,
        "category": category,
        "title": title,
        "file": file,
        "line": int(line or 0),
        "contract": clause,
        "impact": impact,
        "remediation": remediation,
        "test_requirement": "Re-run the workflow gate after correcting the final verification artifact.",
        "evidence": str(evidence or "")[:400],
        "lane": FONT_STRICTNESS,
        "deterministic": True,
        "sources": [FONT_STRICTNESS, source],
    }


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _minimal_env() -> Dict[str, str]:
    keys = ("PATH", "HOME", "TMPDIR", "TEMP", "TMP", "LANG", "LC_ALL", "SYSTEMROOT")
    env = {key: os.environ[key] for key in keys if key in os.environ}
    env.setdefault("PYTHONHASHSEED", "0")
    return env


def _preexec_memory(limit_bytes: int):
    if os.name != "posix":
        return None
    try:
        import resource
    except ImportError:
        return None

    def _preexec() -> None:
        try:
            resource.setrlimit(resource.RLIMIT_AS, (limit_bytes, limit_bytes))
        except (ValueError, OSError):
            if sys.platform != "darwin":
                raise

    return _preexec


def _imports_json(path: Path) -> bool:
    try:
        import ast
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"), filename=str(path))
    except (SyntaxError, ValueError, OSError):
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(a.name.split(".")[0] == "json" for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "json":
            return True
    return False


def _run_command(argv: Sequence[str], *, cwd: Path, timeout_s: float,
                 mem_mb: int = 240, extra_env: Optional[Mapping[str, str]] = None
                 ) -> Dict[str, Any]:
    env = _minimal_env()
    env.update(dict(extra_env or {}))
    preexec = _preexec_memory(mem_mb * 1024 * 1024) if mem_mb > 0 else None
    started = time.monotonic()
    try:
        proc = subprocess.run(
            list(argv), cwd=str(cwd), env=env, capture_output=True,
            timeout=max(0.1, timeout_s), preexec_fn=preexec,
        )
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "returncode": None,
            "timeout": True,
            "elapsed_s": round(time.monotonic() - started, 3),
            "stdout_sha256": "",
            "stdout_tail": "",
            "stderr_tail": "timed out after %.1fs" % timeout_s,
        }
    except OSError as exc:
        return {
            "ok": False,
            "returncode": None,
            "timeout": False,
            "elapsed_s": round(time.monotonic() - started, 3),
            "stdout_sha256": "",
            "stdout_tail": "",
            "stderr_tail": "%s: %s" % (type(exc).__name__, exc),
        }
    stdout = proc.stdout or b""
    stderr = (proc.stderr or b"").decode("utf-8", errors="replace")
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "timeout": False,
        "elapsed_s": round(time.monotonic() - started, 3),
        "stdout_sha256": hashlib.sha256(stdout).hexdigest(),
        "stdout_tail": stdout.decode("utf-8", errors="replace")[-1000:],
        "stderr_tail": stderr[-1200:],
        "json_float_exit": proc.returncode == JSON_FLOAT_EXIT,
    }


def replay_python_verifier(path: Path, *, timeout_s: float = 60.0,
                           mem_mb: int = 240) -> Dict[str, Any]:
    """Replay one exact verifier under normal and optimized isolated modes."""
    path = Path(path).resolve()
    if not path.is_file() or path.is_symlink():
        return {"ok": False, "file": str(path), "modes": [],
                "errors": ["verifier file is missing or a symlink"]}
    modes: List[Dict[str, Any]] = []
    errors: List[str] = []
    flags = [("normal", ["-I", "-B"]), ("optimized", ["-I", "-B", "-O"])]
    for label, mode_flags in flags:
        result = _run_command(
            [sys.executable, *mode_flags, str(path)],
            cwd=path.parent, timeout_s=timeout_s, mem_mb=mem_mb)
        result["mode"] = label
        modes.append(result)
        if result.get("timeout"):
            errors.append("%s replay timed out after %.1fs" % (label, timeout_s))
        elif not result.get("ok"):
            errors.append("%s replay exited %s: %s" % (
                label, result.get("returncode"), result.get("stderr_tail", "")))
    if len(modes) == 2 and not errors:
        if modes[0].get("stdout_sha256") != modes[1].get("stdout_sha256"):
            errors.append(
                "stdout mismatch between normal (%s) and -O (%s)" % (
                    str(modes[0].get("stdout_sha256") or "")[:16],
                    str(modes[1].get("stdout_sha256") or "")[:16]))
    if _imports_json(path):
        guard = _run_command(
            [sys.executable, "-I", "-B", "-c", JSON_FLOAT_GUARD, str(path)],
            cwd=path.parent, timeout_s=timeout_s, mem_mb=mem_mb)
        guard["mode"] = "json-float-check"
        modes.append(guard)
        if guard.get("json_float_exit"):
            errors.append(
                "JSON decoding produced a float; pass parse_float=Fraction or store values as 'p/q' strings")
        elif guard.get("timeout"):
            errors.append("json-float-check timed out after %.1fs" % timeout_s)
        elif not guard.get("ok"):
            errors.append("json-float-check exited %s: %s" % (
                guard.get("returncode"), guard.get("stderr_tail", "")))
    return {
        "ok": not errors,
        "file": str(path),
        "modes": modes,
        "errors": errors,
    }


def parse_axiom_report(text: str) -> Dict[str, List[str]]:
    report: Dict[str, List[str]] = {m.group(1): [] for m in NO_AXIOMS_RE.finditer(text or "")}
    for match in DEPENDS_RE.finditer(text or ""):
        report[match.group(1)] = [a.strip() for a in match.group(2).split(",") if a.strip()]
    return report


def check_axioms_text(text: str) -> List[str]:
    report = parse_axiom_report(text)
    if not report:
        return ["no `#print axioms` report found; the audit file checked nothing"]
    errors: List[str] = []
    for decl, axioms in sorted(report.items()):
        extra = sorted(set(axioms) - STANDARD_AXIOMS)
        if extra:
            errors.append("%s depends on non-standard axiom(s): %s" % (decl, ", ".join(extra)))
    return errors


def _find_lake_project(task_dir: Path, lean_files: Sequence[Path]) -> Path:
    base = task_dir.resolve()
    for lean in lean_files:
        current = lean.resolve().parent
        while True:
            if any((current / name).is_file() for name in
                   ("lakefile.lean", "lakefile.toml", "lean-toolchain")):
                return current
            if current == base or current.parent == current:
                break
            current = current.parent
    return base


def _find_audit_file(task_dir: Path, project_root: Path,
                     configured: str = "") -> Optional[Path]:
    candidates: List[Path] = []
    if configured:
        raw = Path(configured).expanduser()
        candidates.append(raw if raw.is_absolute() else task_dir / raw)
    for base in (project_root, task_dir):
        for rel in ("Audit.lean", "audit.lean", "verify/lean4/Audit.lean",
                    "lean4/Audit.lean"):
            candidates.append(base / rel)
    for path in candidates:
        if path.is_file() and not path.is_symlink():
            return path.resolve()
    return None


def check_lean_project(task_dir: Path, *, timeout_s: float = 120.0,
                       mem_mb: int = 0, require_lake: bool = True,
                       require_axiom_audit: bool = True,
                       audit_file: str = "") -> Dict[str, Any]:
    scope = _formal.detect_formal_scope(task_dir=task_dir)
    lean_sources = [Path(s["path"]) for s in scope.get("sources") or []
                    if s.get("kind") == "lean"]
    if not lean_sources:
        return {"applicable": False, "status": "not_applicable", "checks": [],
                "errors": [], "warnings": [], "project_root": ""}
    project_root = _find_lake_project(task_dir, lean_sources)
    errors: List[str] = []
    warnings: List[str] = []
    checks: List[Dict[str, Any]] = []
    lake = shutil.which("lake")
    lake_build: Dict[str, Any] = {}
    axiom_audit: Dict[str, Any] = {"status": "not_run"}
    project_files = [project_root / name for name in
                     ("lakefile.lean", "lakefile.toml", "lean-toolchain")]
    has_project = any(path.is_file() for path in project_files)
    if not lake:
        if require_lake:
            errors.append("Lean toolchain 'lake' not found on PATH")
        else:
            warnings.append("Lean toolchain 'lake' not found; build skipped")
        checks.append({"name": "lean_build", "status": "unavailable",
                       "files": [str(p.name) for p in lean_sources]})
    elif not has_project:
        errors.append("no lakefile.lean/lakefile.toml/lean-toolchain found for Lean project")
        checks.append({"name": "lean_build", "status": "failed",
                       "files": [str(p.name) for p in lean_sources]})
    else:
        lake_build = _run_command(
            [lake, "build"], cwd=project_root, timeout_s=timeout_s,
            mem_mb=mem_mb, extra_env={"LEAN_NUM_THREADS": "1"})
        if lake_build.get("timeout"):
            errors.append("lake build timed out after %.1fs" % timeout_s)
        elif not lake_build.get("ok"):
            errors.append("lake build exited %s: %s" % (
                lake_build.get("returncode"), lake_build.get("stderr_tail", "")))
        checks.append({
            "name": "lean_build",
            "status": "passed" if lake_build.get("ok") else "failed",
            "returncode": lake_build.get("returncode"),
            "elapsed_s": lake_build.get("elapsed_s"),
        })
        audit = _find_audit_file(task_dir, project_root, audit_file or "")
        if audit is None:
            if require_axiom_audit:
                errors.append("no Audit.lean with #print axioms found for Lean project")
                axiom_audit = {"status": "missing",
                               "reason": "no Audit.lean found"}
            else:
                axiom_audit = {"status": "not_run",
                               "reason": "no Audit.lean found"}
                warnings.append("no Audit.lean found; kernel axiom audit was not run")
        else:
            audit_run = _run_command(
                [lake, "env", "lean", str(audit)], cwd=project_root,
                timeout_s=timeout_s, mem_mb=mem_mb,
                extra_env={"LEAN_NUM_THREADS": "1"})
            combined = (audit_run.get("stdout_tail", "") + "\n" +
                        audit_run.get("stderr_tail", ""))
            if audit_run.get("timeout"):
                errors.append("Lean axiom audit timed out after %.1fs" % timeout_s)
                axiom_audit = {"status": "timeout", "file": str(audit)}
            elif not audit_run.get("ok"):
                errors.append("Lean axiom audit failed: %s" % audit_run.get("stderr_tail", ""))
                axiom_audit = {"status": "failed", "file": str(audit),
                               "returncode": audit_run.get("returncode")}
            else:
                axiom_errors = check_axioms_text(combined)
                errors.extend("Lean axiom audit: %s" % err for err in axiom_errors)
                axiom_audit = {
                    "status": "passed" if not axiom_errors else "failed",
                    "file": str(audit),
                    "declarations": sorted(parse_axiom_report(combined).keys()),
                    "errors": axiom_errors,
                }
            checks.append({"name": "lean_axiom_audit",
                           "status": axiom_audit.get("status")})
    return {
        "applicable": True,
        "status": "passed" if not errors else "failed",
        "project_root": str(project_root),
        "checks": checks,
        "lake_build": lake_build,
        "axiom_audit": axiom_audit,
        "errors": errors,
        "warnings": warnings,
    }


def _resolve_inside(task_dir: Path, value: Any) -> Optional[Path]:
    text = str(value or "").strip()
    if not text:
        return None
    raw = Path(text).expanduser()
    if raw.is_absolute():
        return None
    if ".." in raw.parts:
        return None
    candidate = (task_dir / raw).resolve()
    try:
        candidate.relative_to(task_dir.resolve())
    except ValueError:
        return None
    return candidate


def _load_receipt(task_dir: Optional[Path],
                  names: Sequence[str]) -> Tuple[Optional[Dict[str, Any]], str]:
    if task_dir is None:
        return None, "no task directory"
    base = Path(task_dir)
    for rel in names:
        path = base / rel
        if not path.is_file() or path.is_symlink():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return None, "%s is not valid JSON: %s" % (rel, exc)
        if isinstance(payload, Mapping):
            payload = dict(payload)
            payload.setdefault("_receipt_path", str(path))
            return payload, ""
        return None, "%s must contain a JSON object" % rel
    return None, "receipt not found"


def _mutation_counts(payload: Any) -> Tuple[int, int]:
    if isinstance(payload, Mapping):
        total = payload.get("total", payload.get("controls_total", 0))
        rejected = payload.get("rejected", payload.get("controls_rejected", 0))
        try:
            return int(total or 0), int(rejected or 0)
        except (TypeError, ValueError):
            return 0, 0
    if isinstance(payload, list):
        total = len(payload)
        rejected = sum(1 for row in payload
                       if isinstance(row, Mapping) and bool(row.get("rejected")))
        return total, rejected
    return 0, 0


def validate_hostile_receipt(receipt: Mapping[str, Any], task_dir: Path,
                             *, min_controls: int = 10,
                             builder_family: str = "") -> List[str]:
    errors: List[str] = []
    verdict = str(receipt.get("verdict") or "").upper()
    if verdict != "PASS":
        errors.append("Hostile Striker verdict is %s; publication requires PASS" % (verdict or "MISSING"))
    builder = str(receipt.get("builder_family") or "").strip()
    family = str(receipt.get("model_family") or "").strip()
    if not builder:
        errors.append("Hostile Striker receipt carries no builder_family")
    if not family:
        errors.append("Hostile Striker receipt carries no model_family")
    if builder and family and builder.casefold() == family.casefold():
        errors.append("Hostile Striker must come from a different model family than the builder (%s)" % family)
    if builder_family and builder and builder.casefold() != builder_family.casefold():
        errors.append("Hostile Striker builder_family %r does not match recorded builder family %r"
                      % (builder, builder_family))
    total, rejected = _mutation_counts(receipt.get("mutation_controls"))
    if total < min_controls:
        errors.append("Hostile Striker reports %d mutation controls; minimum is %d" % (total, min_controls))
    if total and rejected != total:
        errors.append("Hostile Striker mutation controls rejected %d/%d; require 100%%" % (rejected, total))
    verifier_sha = str(receipt.get("verifier_sha256") or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", verifier_sha):
        errors.append("Hostile Striker receipt carries no valid verifier_sha256")
    verifier_path = _resolve_inside(task_dir, receipt.get("verifier_path"))
    if verifier_path is not None and verifier_path.is_file() and verifier_sha:
        actual = _file_sha256(verifier_path)
        if actual != verifier_sha:
            errors.append("Hostile Striker verifier_sha256 does not match verifier_path")
    return errors


def validate_blind_receipt(receipt: Mapping[str, Any], task_dir: Path,
                           *, min_controls: int = 5) -> List[str]:
    errors: List[str] = []
    verdict = str(receipt.get("verdict") or "").upper()
    if verdict != "ACCEPT":
        errors.append("Blind Referee verdict is %s; publication requires ACCEPT" % (verdict or "MISSING"))
    if receipt.get("independent_of_author") is not True:
        errors.append("Blind Referee receipt must attest independent_of_author=true")
    if receipt.get("author_code_visible") is True:
        errors.append("Blind Referee must not see author code or working scripts")
    inputs = receipt.get("isolated_inputs")
    if not isinstance(inputs, list) or not inputs:
        errors.append("Blind Referee receipt carries no isolated_inputs list")
    else:
        names = [str(item or "").strip().replace("\\", "/") for item in inputs]
        if not any(Path(name).name == "paper.tex" for name in names):
            errors.append("Blind Referee isolated_inputs must include paper.tex")
        for name in names:
            if not name or name.startswith("/") or ".." in Path(name).parts:
                errors.append("Blind Referee isolated input path is unsafe: %r" % name)
                continue
            suffix = Path(name).suffix.lower()
            if suffix not in ISOLATED_EXTENSIONS:
                errors.append("Blind Referee isolated input includes non-paper/raw file: %s" % name)
    script = _resolve_inside(task_dir, receipt.get("clean_room_script"))
    checker_sha = str(receipt.get("checker_sha256") or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", checker_sha):
        errors.append("Blind Referee receipt carries no valid checker_sha256")
    if script is None or not script.is_file():
        errors.append("Blind Referee clean_room_script is missing or escapes the task directory")
    elif checker_sha:
        actual = _file_sha256(script)
        if actual != checker_sha:
            errors.append("Blind Referee checker_sha256 does not match clean_room_script")
    margins = receipt.get("reproduced_margins")
    if margins in (None, "", [], {}):
        errors.append("Blind Referee receipt carries no reproduced_margins")
    total, rejected = _mutation_counts(receipt.get("negative_controls"))
    if total < min_controls:
        errors.append("Blind Referee reports %d negative controls; minimum is %d" % (total, min_controls))
    if total and rejected != total:
        errors.append("Blind Referee negative controls rejected %d/%d; require 100%%" % (rejected, total))
    return errors


def evaluate_referee_receipts(task_dir: Optional[Path], *, config: Optional[Mapping[str, Any]] = None,
                              builder_family: str = "") -> Dict[str, Any]:
    block = _config_block(config)
    if block.get("enabled") is False or block.get("require_referee") is False:
        return {"schema": SCHEMA, "status": "not_required", "ok": True,
                "violations": [], "checks": [], "hostile": {}, "blind": {}}
    min_hostile = _int_setting(block, "min_hostile_controls", 10, 1)
    min_blind = _int_setting(block, "min_blind_controls", 5, 1)
    violations: List[Dict[str, Any]] = []
    hostile, hostile_err = _load_receipt(task_dir, HOSTILE_NAMES)
    blind, blind_err = _load_receipt(task_dir, BLIND_NAMES)
    checks: List[Dict[str, Any]] = []
    if hostile is None:
        violations.append(_violation(
            category="final_verification",
            title="Hostile Striker receipt is missing",
            clause="math work requires a cross-family Hostile Striker receipt with k/k mutation controls",
            impact="No independent adversarial attack exists for this mathematical result.",
            remediation="Run a Hostile Striker from a different model family and save hostile_striker.json with verdict PASS, model family, verifier SHA-256 and k/k mutation controls.",
            evidence=hostile_err, source="hostile_striker"))
        checks.append({"name": "hostile_striker", "status": "missing"})
    else:
        errors = validate_hostile_receipt(
            hostile, Path(task_dir) if task_dir is not None else Path("."),
            min_controls=min_hostile, builder_family=builder_family)
        for err in errors:
            violations.append(_violation(
                category="final_verification",
                title="Hostile Striker receipt failed: %s" % err,
                clause="math work requires an independent cross-family attack with 100% mutation rejection",
                impact="An adversarial gap or weaker control could let an invalid result pass.",
                remediation="Re-run the Hostile Striker attack and record a compliant hostile_striker.json receipt.",
                evidence=str(hostile.get("_receipt_path") or ""), source="hostile_striker"))
        checks.append({"name": "hostile_striker",
                       "status": "passed" if not errors else "failed"})
    if blind is None:
        violations.append(_violation(
            category="final_verification",
            title="Blind Referee receipt is missing",
            clause="math work requires an isolated clean-room Blind Referee receipt reproducing every claim",
            impact="The delivered proof/claims have no independent clean-room reproduction.",
            remediation="Run a cold-start Blind Referee in an isolated directory containing only paper.tex/raw certificates and save blind_referee.json with verdict ACCEPT, checker SHA-256, reproduced margins and k/k negative controls.",
            evidence=blind_err, source="blind_referee"))
        checks.append({"name": "blind_referee", "status": "missing"})
    else:
        errors = validate_blind_receipt(
            blind, Path(task_dir) if task_dir is not None else Path("."),
            min_controls=min_blind)
        for err in errors:
            violations.append(_violation(
                category="final_verification",
                title="Blind Referee receipt failed: %s" % err,
                clause="math work requires an isolated clean-room reproduction with a matching checker SHA-256",
                impact="The formal statement, checker and prose claims have not been independently reconciled.",
                remediation="Re-run the cold-start Blind Referee and record a compliant blind_referee.json receipt.",
                evidence=str(blind.get("_receipt_path") or ""), source="blind_referee"))
        checks.append({"name": "blind_referee",
                       "status": "passed" if not errors else "failed"})
    return {
        "schema": SCHEMA,
        "status": "passed" if not violations else "findings",
        "ok": not violations,
        "violations": violations,
        "checks": checks,
        "hostile": {"path": hostile.get("_receipt_path") if hostile else "",
                    "verdict": hostile.get("verdict") if hostile else "",
                    "model_family": hostile.get("model_family") if hostile else ""},
        "blind": {"path": blind.get("_receipt_path") if blind else "",
                  "verdict": blind.get("verdict") if blind else "",
                  "checker_sha256": blind.get("checker_sha256") if blind else ""},
    }


def evaluate_final_verification(*, artifact_text: str = "",
                                task_dir: Optional[Path] = None,
                                config: Optional[Mapping[str, Any]] = None,
                                task_description: str = "",
                                builder_family: str = "") -> Dict[str, Any]:
    """Run math-scoped executable verification; pass through non-math work."""
    block = _config_block(config)
    if block.get("enabled") is False or os.environ.get("ADVERGE_FINAL_VERIFICATION", "").strip().lower() in {
            "0", "false", "off", "no"}:
        return {"schema": SCHEMA, "applicable": False, "status": "disabled",
                "ok": True, "blocked": False, "violations": [], "checks": [],
                "sources": [], "signals": [], "residual_trust": []}
    if isinstance(config, Mapping) and config.get("_skip_final_verification"):
        return {"schema": SCHEMA, "applicable": False, "status": "disabled",
                "ok": True, "blocked": False, "violations": [], "checks": [],
                "sources": [], "signals": [], "residual_trust": []}
    scope = _formal.detect_formal_scope(artifact_text, task_dir, task_description)
    if not scope["applicable"]:
        return {
            "schema": SCHEMA, "applicable": False, "status": "not_applicable",
            "ok": True, "blocked": False, "violations": [], "checks": [],
            "sources": [], "signals": [], "residual_trust": [],
        }
    timeout_s = _float_setting(block, "timeout_s", 60.0)
    lean_timeout_s = _float_setting(block, "lean_timeout_s", 120.0)
    mem_mb = _int_setting(block, "mem_mb", 240, 0)
    require_lake = block.get("require_lake", True) is not False
    require_axiom_audit = block.get("require_axiom_audit", True) is not False
    require_referee = block.get("require_referee", True) is not False
    violations: List[Dict[str, Any]] = []
    checks: List[Dict[str, Any]] = []
    replay_results: List[Dict[str, Any]] = []
    residual = [
        "Executable replay checks determinism and exact arithmetic of supplied verifiers, not truth of the theorem.",
        RESIDUAL_STATEMENT_MAPPING,
    ]
    python_sources = [Path(s["path"]) for s in scope.get("sources") or []
                      if s.get("kind") == "python"]
    if python_sources and block.get("python_replay", True) is not False:
        for path in python_sources:
            replay = replay_python_verifier(path, timeout_s=timeout_s, mem_mb=mem_mb)
            replay_results.append(replay)
            if not replay.get("ok"):
                for err in replay.get("errors") or ["verifier replay failed"]:
                    violations.append(_violation(
                        category="final_verification",
                        title="Exact verifier replay failed: %s" % err,
                        file=Path(path).name,
                        clause="exact verifiers must exit 0 identically under python3 -I -B and -O with no JSON float",
                        impact="A verifier whose output changes under -O or emits float JSON is not a stable exact certificate.",
                        remediation="Use integer/Fraction arithmetic, explicit error exits instead of asserts, and parse JSON with Fraction.",
                        evidence=err, source="zero_float_audit.py --replay"))
            checks.append({
                "name": "python_verifier_replay",
                "status": "passed" if replay.get("ok") else "failed",
                "file": Path(path).name,
                "modes": len(replay.get("modes") or []),
                "errors": len(replay.get("errors") or []),
            })
        residual.append("Replay used -I -B with a %d MiB RLIMIT_AS cap; no network access is required or granted by the gate." % mem_mb)
    elif python_sources:
        checks.append({"name": "python_verifier_replay", "status": "disabled"})

    lean_result = check_lean_project(
        Path(task_dir) if task_dir is not None else Path("."),
        timeout_s=lean_timeout_s, mem_mb=mem_mb,
        require_lake=require_lake, require_axiom_audit=require_axiom_audit,
        audit_file=str(block.get("lean_audit_file") or ""))
    if lean_result.get("applicable"):
        checks.extend(lean_result.get("checks") or [])
        for err in lean_result.get("errors") or []:
            violations.append(_violation(
                category="final_verification",
                title="Lean verification failed: %s" % err,
                clause="Lean sources must build under the kernel and pass #print axioms allowlist",
                impact="A proof that does not build or depends on non-standard axioms is not kernel-verified.",
                remediation="Fix the Lean build/axiom audit and re-run the gate.",
                evidence=err, source="lean4/check_lean_project.sh"))
        for warning in lean_result.get("warnings") or []:
            residual.append(str(warning))

    referee_result: Dict[str, Any] = {"status": "not_required", "ok": True, "violations": []}
    if require_referee:
        referee_result = evaluate_referee_receipts(
            task_dir, config=config, builder_family=builder_family)
        if referee_result.get("status") not in {"not_required", "disabled"}:
            violations.extend(referee_result.get("violations") or [])
            checks.extend(referee_result.get("checks") or [])
    else:
        residual.append("Blind Referee/Hostile Striker receipt requirement is disabled by configuration.")

    return {
        "schema": SCHEMA,
        "applicable": True,
        "status": "passed" if not violations else "findings",
        "ok": not violations,
        "blocked": bool(violations),
        "violations": violations,
        "checks": checks,
        "sources": [{"kind": s.get("kind"), "rel": s.get("rel")} for s in scope.get("sources") or []],
        "signals": scope.get("signals") or [],
        "python_replay": replay_results,
        "lean": lean_result,
        "referee": referee_result,
        "residual_trust": residual,
    }


def prepare_blind_referee_dir(task_dir: Path, destination: Path) -> Dict[str, Any]:
    """Copy only paper.tex plus raw data/certificate files into an isolated dir."""
    src = Path(task_dir).resolve()
    dst = Path(destination).resolve()
    dst.mkdir(parents=True, exist_ok=True)
    manifest: List[Dict[str, str]] = []
    skipped: List[str] = []
    for path in _formal._iter_task_files(src):
        rel = path.relative_to(src).as_posix()
        name = path.name
        if any(part in {"__pycache__", ".git", ".lake"} for part in Path(rel).parts):
            continue
        allowed = name == "paper.tex" or path.suffix.lower() in ISOLATED_EXTENSIONS
        if not allowed:
            skipped.append(rel)
            continue
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
        manifest.append({"rel": rel, "sha256": _file_sha256(target)})
    return {"source": str(src), "destination": str(dst),
            "files": manifest, "skipped": skipped,
            "paper_present": any(row["rel"] == "paper.tex" for row in manifest)}


def hostile_striker_prompt(paper_title: str = "", verifier_path: str = "") -> str:
    return (
        "# Hostile Striker — adversarial mathematical audit\n"
        "You are from a DIFFERENT model family than the proof author. Assume the "
        "proof and verifier are wrong until you falsify every step.\n"
        "Check prior art/statement alignment, every inequality/rounding/limit, and "
        "the exact verifier (zero-float, branch boundaries, index alignment).\n"
        "Run at least 10 independent negative mutation controls against the "
        "certificate and require 100%% rejection. Return JSON: verdict PASS, "
        "builder_family, model_family, verifier_path, verifier_sha256, "
        "mutation_controls {total, rejected}, and findings.\n"
        "Paper: %s\nVerifier: %s\n" % (paper_title or "(unspecified)", verifier_path or "(unspecified)")
    )


def blind_referee_prompt(paper_title: str = "") -> str:
    return (
        "# Cold-Start Blind Referee — clean-room reproduction\n"
        "You see ONLY paper.tex and raw data/certificate files. You have no "
        "access to author code or draft notes. Re-implement every claimed bound "
        "from scratch with integer/Fraction arithmetic and no float/asserts. "
        "Run at least 5 negative control categories and require 100%% rejection.\n"
        "Return JSON: verdict ACCEPT, independent_of_author true, "
        "isolated_inputs, clean_room_script, checker_sha256, reproduced_margins, "
        "negative_controls {total, rejected}, wall_time_s, peak_rss_mb, findings.\n"
        "Paper: %s\n" % (paper_title or "(unspecified)")
    )
