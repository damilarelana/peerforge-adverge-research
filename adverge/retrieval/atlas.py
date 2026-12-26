# adverge/retrieval/atlas.py
import hashlib
import json
import re
import time
from pathlib import Path

from adverge.paths import state_location
from typing import Dict, List, Optional

_STOP = frozenset(
    "a an and are as at be by do does for from how in is it of on or that the "
    "this to was were what when which who why with".split())


def _tokens(text: str) -> List[str]:
    return [t for t in re.findall(r"[a-z0-9]+", (text or "").lower())
            if t not in _STOP and len(t) > 1]


def _embed(text: str) -> List[float]:
    """A deterministic 128-dimension signed bag-of-words vector.

    The earlier draft hashed the whole question and used raw sha256 bytes as
    coordinates; two different questions then sat at a Euclidean distance of
    about 4.6, so the `distance < 0.3` rule could never fire and the Atlas was
    dead code. Feature hashing over normalised content words keeps the vector
    deterministic on every host while making related questions close under
    normalised cosine distance, which is what the region rule needs.
    """
    vec = [0.0] * 128
    for token in _tokens(text):
        digest = int(hashlib.sha256(token.encode()).hexdigest()[:8], 16)
        vec[digest % 128] += 1.0 if (digest >> 8) & 1 else -1.0
    norm = sum(v * v for v in vec) ** 0.5
    return [v / norm for v in vec] if norm else [0.0] * 128


def _distance(a: List[float], b: List[float]) -> float:
    """Normalised cosine distance in [0, 1]; 0 is identical, 1 is opposite.

    `(1 - cosine) / 2` keeps the spec's `distance < 0.3` threshold meaningful
    for the feature-hashed vector: two questions that share their content
    words land near 0.25, while unrelated questions sit near 0.5.
    """
    if not a or not b or len(a) != len(b):
        return 1.0
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    if not na or not nb:
        return 1.0
    cosine = max(-1.0, min(1.0, dot / (na * nb)))
    return (1.0 - cosine) / 2.0


class BlindSpotAtlas:
    def __init__(self, config: Dict):
        b = config.get("retrieval", {}).get("blind_spots", {})
        self.enabled = b.get("enabled", True)
        self.data_dir = Path(b["data_dir"]) if b.get("data_dir") else state_location("adverge/retrieval/blind_spots")
        self.data_dir.mkdir(parents=True, exist_ok=True)
        # `min_confidence` named nothing the Atlas computed; the region rule
        # is a distance, so the key is the distance it is compared against.
        self.distance_threshold = float(b.get("distance_threshold", 0.3))
        self.warn_count = int(b.get("warn_count", 3))
        self.refuse_count = int(b.get("refuse_count", 5))
        self.refuse_enabled = bool(b.get("refuse_on_high_confidence", False))

    @staticmethod
    def _embed(question: str) -> List[float]:
        return _embed(question)

    def log_failure(self, question: str, category: str,
                    failure_type: str, details: Dict) -> str:
        if not self.enabled:
            return ""
        emb = _embed(question)
        signature = " ".join(sorted(set(_tokens(question))))
        rid = "REG-" + hashlib.sha256(
            f"{category}|{failure_type}|{signature}".encode()).hexdigest()[:12]
        path = self.data_dir / f"{rid}.json"
        if path.exists():
            data = json.loads(path.read_text())
            data["count"] += 1
            data["last_seen"] = time.time()
            data["sample_details"] = (data.get("sample_details", []) + [details])[-5:]
        else:
            data = {"region_id": rid, "question": question[:200],
                    "category": category, "failure_type": failure_type,
                    "embedding": emb, "count": 1,
                    "first_seen": time.time(), "last_seen": time.time(),
                    "sample_details": [details]}
        path.write_text(json.dumps(data, indent=2))
        return rid

    def query(self, question: str, category: str) -> Optional[List[Dict]]:
        if not self.enabled:
            return None
        emb = _embed(question)
        hits: List[Dict] = []
        for f in self.data_dir.glob("*.json"):
            try:
                d = json.loads(f.read_text())
            except Exception:
                continue
            if d.get("category") != category:
                continue
            center = d.get("embedding") or []
            if len(center) != len(emb):
                continue
            dist = _distance(emb, center)
            if dist < self.distance_threshold:
                hits.append({**d, "distance": dist})
        if not hits:
            return None
        hits.sort(key=lambda h: h["distance"])
        return hits
