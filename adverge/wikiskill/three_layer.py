"""WikiSkill three-layer knowledge architecture (PART 269).

Absolute path:
    /opt/peerforge

Layer-1 raw evidence, layer-2 structured claims, layer-3 composed knowledge.
Unknown claim_class treated as weakest and ranked last. Stdlib only.
"""

from __future__ import annotations

STRENGTH = {"evidence": 3, "claim": 2, "composed": 1}


def compose(evidence: list[dict]) -> dict:
    """Compose layers; unknown classes rank last explicitly."""
    if not isinstance(evidence, list):
        raise ValueError("evidence must be a list")
    layer1 = [e for e in evidence if isinstance(e, dict)]
    layer2 = sorted(
        layer1,
        key=lambda e: STRENGTH.get(str(e.get("claim_class", "unknown")), 0),
        reverse=True,
    )
    layer3 = {"count": len(layer2), "top": layer2[0] if layer2 else None}
    return {"layer1": layer1, "layer2": layer2, "layer3": layer3}
