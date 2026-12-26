#!/usr/bin/env python3
# adverge/core/skill_registry.py — v9.6 PART 291 (INV-5081..5084)
"""
Dynamic skill registry. Self-contained: loads typed skill manifests from
adverge/skills/*.json, assembles only required skills into the prompt.
INV-5081: context never contains undeclared skill definitions.
INV-5082: manifests loaded at runtime, never hardcoded in base prompt.
INV-5083: unknown skill name raises ValueError (fail-closed at assembly).
INV-5084: assembly is deterministic (sorted by skill name).
"""
import json
import hashlib
from pathlib import Path
from typing import Dict, List

SKILLS_DIR = Path("adverge/skills")
REQUIRED_KEYS = ("name", "description", "schema")


def _manifest_hash(manifest: Dict) -> str:
    raw = json.dumps(manifest, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def load_skill(skill_name: str, skills_dir: Path = SKILLS_DIR) -> Dict:
    """Load and validate one skill manifest. Raises ValueError if missing/invalid."""
    if not skill_name or "/" in skill_name or ".." in skill_name:
        raise ValueError(f"invalid skill name: {skill_name!r}")
    path = Path(skills_dir) / f"{skill_name}.json"
    if not path.is_file():
        raise ValueError(f"skill not found: {skill_name}")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise ValueError(f"skill unreadable: {skill_name}: {exc}") from exc
    for key in REQUIRED_KEYS:
        if key not in manifest or not manifest[key]:
            raise ValueError(f"skill {skill_name} missing required key: {key}")
    manifest["_hash"] = _manifest_hash({k: manifest[k] for k in REQUIRED_KEYS})
    manifest["_source"] = str(path)
    return manifest


def assemble_context(required_skills: List[str], skills_dir: Path = SKILLS_DIR) -> str:
    """Assemble prompt fragment containing exactly the required skills, sorted."""
    if not required_skills:
        return ""
    unique = sorted(set(required_skills))
    blocks = []
    for name in unique:
        manifest = load_skill(name, skills_dir)
        blocks.append(f"### {manifest['name']}\n{manifest['description']}\n{manifest['schema']}")
    return "\n\n".join(blocks)


def list_skills(skills_dir: Path = SKILLS_DIR) -> List[str]:
    """List available skill names (stem of *.json). Returns sorted list."""
    base = Path(skills_dir)
    if not base.is_dir():
        return []
    return sorted(p.stem for p in base.glob("*.json") if p.is_file())
