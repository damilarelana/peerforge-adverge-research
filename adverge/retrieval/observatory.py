# adverge/retrieval/observatory.py
import hashlib
import json
import time
from pathlib import Path

from adverge.paths import state_location
from typing import Dict, List


def _stable_hash(text: str) -> int:
    """A process-independent 32-bit hash.

    `hash()` is salted per process, so the draft wrote a different
    `query_hash` on every run for the same query; a pattern recorded in one
    run could not be joined to the same query in the next."""
    return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16)


class ResearchPatternObservatory:
    def __init__(self, config: Dict):
        o = config.get("retrieval", {}).get("observatory", {})
        self.enabled = o.get("enabled", True)
        self.data_dir = Path(o["data_dir"]) if o.get("data_dir") else state_location("adverge/retrieval/pattern_data")
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.min_samples = int(o.get("min_samples", 5))

    def collect(self, session: Dict) -> str:
        """Extract research patterns from a completed session. Returns path or ''."""
        if not self.enabled:
            return ""
        record = {
            "session_id": session.get("task_id", "")[:64],
            "timestamp": time.time(),
            "adapter_patterns": self._adapters(session),
            "grounding_patterns": self._grounding(session),
            "refutation_patterns": self._refutation(session),
        }
        path = self.data_dir / f"{int(time.time() * 1000)}.json"
        try:
            path.write_text(json.dumps(record, indent=2))
        except OSError:
            # A failed write is reported by the caller as observatory:"failed";
            # it must not take the research run down with it (INV-5756).
            return ""
        return str(path)

    def _adapters(self, session: Dict) -> List[Dict]:
        out = []
        for sub in session.get("sub_questions", []):
            for rd in sub.get("rounds", []):
                for rec in rd.get("records", []):
                    out.append({
                        "query_hash": _stable_hash(str(rd.get("queries", []))),
                        "adapter": rec.get("retrieved_by", "unknown"),
                        "verdict": rec.get("verdict", "unknown"),
                        "evidence_level": rec.get("evidence_level", 0),
                    })
        return out

    def _grounding(self, session: Dict) -> List[Dict]:
        counts = {"grounded": 0, "unverified": 0, "hypothetical": 0, "malformed": 0}
        for sub in session.get("sub_questions", []):
            for claim in sub.get("claims", []):
                counts[claim.get("tier", "unverified")] = \
                    counts.get(claim.get("tier", "unverified"), 0) + 1
        return [{"tier": k, "count": v} for k, v in counts.items() if v]

    def _refutation(self, session: Dict) -> List[Dict]:
        out = []
        for sub in session.get("sub_questions", []):
            for rd in sub.get("rounds", []):
                if rd.get("round") != 3:
                    continue
                hits = [r for r in rd.get("records", [])
                        if r.get("verdict") == "ok"] if rd.get("contradicts") else []
                queries = rd.get("queries", []) or [""]
                for q in queries:
                    out.append({"query_hash": _stable_hash(q),
                                "contradicting_hits": len(hits)})
        return out

    def patterns_for(self, category: str, k: int = 3) -> List[Dict]:
        """Top-k adapters for this category, deterministic tiebreak."""
        files = sorted(self.data_dir.glob("*.json"))
        if len(files) < self.min_samples:
            return []
        stats: Dict[str, Dict[str, int]] = {}
        for f in files:
            try:
                rec = json.loads(f.read_text())
            except Exception:
                continue
            for a in rec.get("adapter_patterns", []):
                if a.get("verdict") != "ok":
                    continue
                s = stats.setdefault(a["adapter"], {"count": 0, "high_quality": 0})
                s["count"] += 1
                if a.get("evidence_level") in (1, 2):
                    s["high_quality"] += 1
        ranked = sorted(
            stats.items(),
            key=lambda kv: (-kv[1]["count"], -kv[1]["high_quality"], kv[0]))
        return [{"adapter": k, **v} for k, v in ranked[:k]
                if v["count"] >= self.min_samples]
