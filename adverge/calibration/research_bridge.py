#!/usr/bin/env python3
# adverge/calibration/research_bridge.py — v9.8 PART 290 (INV-5079..5080)
"""
Research bridge: extracts failure topics from the blind-spot atlas (Part 152)
for use in targeted research queries. Self-contained: blind-spot atlas format
is {"regions": [{"failure_modes": [...], ...}]}.
"""
import json
from pathlib import Path
from typing import List

ATLAS_PATH = Path("adverge/blind_spots/atlas.json")

def get_failure_topics(max_topics: int = 3) -> List[str]:
    """INV-5079: reads blind-spot atlas. INV-5080: bounded to max_topics."""
    if not ATLAS_PATH.exists():
        return []
    try:
        data = json.loads(ATLAS_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []
    topics: List[str] = []
    for region in data.get("regions", []):
        for mode in region.get("failure_modes", []):
            if mode and mode not in topics:
                topics.append(str(mode))
            if len(topics) >= max_topics:
                return topics
    return topics[:max_topics]
