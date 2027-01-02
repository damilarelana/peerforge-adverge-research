#!/usr/bin/env python3
# adverge/architecture/layer_test.py — v9.2 PART 281
# Assert every import respects the layer discipline declared in layers.yaml.
# Invariants: INV-4876 (test exists), INV-4877 (fail-closed on violation)

import sys
from pathlib import Path

from adverge.paths import readonly_asset
from typing import Dict, List, Optional, Set, Tuple

try:
    import yaml
except ImportError:
    yaml = None

from adverge.architecture.cycle_detector import scan_imports, _package_of


def _load_layers(layers_path: Path) -> Dict[str, int]:
    """Return {package: layer_index}. Lower index = more foundational."""
    if yaml is None:
        raise RuntimeError("PyYAML is required for layer_test (already a spec dependency)")
    data = yaml.safe_load(layers_path.read_text(encoding="utf-8"))
    pkg_to_idx: Dict[str, int] = {}
    for idx, layer in enumerate(data.get("layers", [])):
        for pkg in layer.get("packages", []):
            pkg_to_idx[pkg] = idx
    return pkg_to_idx


def _allowlist(layers_path: Path) -> List[Dict[str, str]]:
    if yaml is None:
        return []
    data = yaml.safe_load(layers_path.read_text(encoding="utf-8"))
    return list(data.get("allowlist", []) or [])


def _is_allowlisted(src_pkg: str, tgt_pkg: str, allow: List[Dict[str, str]]) -> bool:
    for entry in allow:
        if entry.get("source") == src_pkg and entry.get("target") == tgt_pkg:
            return True
    return False


def check_layers(root: Path, layers_path: Path) -> Tuple[bool, List[str]]:
    """
    Returns (passed, messages). `passed=True` means every edge respects the rule
    or is explicitly allowlisted.
    """
    pkg_to_idx = _load_layers(layers_path)
    allow = _allowlist(layers_path)
    edges, _ = scan_imports(root)
    violations: List[str] = []

    for e in edges:
        if e.is_type_checking_only:
            continue
        src_pkg = _package_of(e.source_module, set(pkg_to_idx.keys()))
        tgt_pkg = _package_of(e.target_module, set(pkg_to_idx.keys()))
        if src_pkg is None or tgt_pkg is None:
            continue
        if _is_allowlisted(src_pkg, tgt_pkg, allow):
            continue
        src_idx = pkg_to_idx[src_pkg]
        tgt_idx = pkg_to_idx[tgt_pkg]
        # Rule: source layer index must be >= target layer index
        # (i.e. a higher-layer module may import a lower-layer module).
        # Equal is allowed only when src_pkg == tgt_pkg (same package).
        if src_idx < tgt_idx:
            violations.append(
                f"{e.source_module} (L{src_idx}) imports {e.target_module} (L{tgt_idx}) "
                f"at {e.file}:{e.lineno}"
            )
        elif src_idx == tgt_idx and src_pkg != tgt_pkg:
            violations.append(
                f"{e.source_module} (L{src_idx}) imports sibling-package {e.target_module} "
                f"(L{tgt_idx}) at {e.file}:{e.lineno}"
            )
    return (len(violations) == 0), violations


def main(argv: Optional[List[str]] = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    root = Path(argv[0]) if argv else Path("adverge")
    layers_path = Path(argv[1]) if len(argv) > 1 else readonly_asset("adverge", "architecture", "layers.yaml")
    passed, violations = check_layers(root, layers_path)
    if passed:
        print("layer discipline: OK")
        return 0
    print(f"layer discipline: {len(violations)} violation(s)")
    for v in violations:
        print(f"  {v}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
