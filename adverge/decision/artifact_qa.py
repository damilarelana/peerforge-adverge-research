# adverge/decision/artifact_qa.py
"""Fixed perceptual questions for a rendered artifact. No deletion, no rewrite."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from .contract import Question, TypedDecisionBackend
from .policy import DecisionCache, evaluate


def artifact_questions(subject: str = "the requested subject") -> list[Question]:
    return [
        Question("yesno", "Is %s visibly present?" % subject),
        Question("yesno", "Are the labels readable and not clipped?"),
        Question("yesno", "Is the subject visually intact without merged or missing parts?"),
        Question("choice", "What should happen next?",
                 options=("accept", "regenerate", "human_review")),
    ]


def review_artifact(backend: TypedDecisionBackend, image_path: Path | str,
                    subject: str = "the requested subject", *,
                    min_confidence: float = 0.75,
                    cache: Optional[DecisionCache] = None) -> Dict[str, Any]:
    path = Path(image_path)
    if not path.is_file():
        return {"ok": False, "reason": "missing_image", "advisory": True,
                "results": []}
    if path.stat().st_size > 25 * 1024 * 1024:
        return {"ok": False, "reason": "image_too_large", "advisory": True,
                "results": []}
    result = evaluate(backend, path, artifact_questions(subject),
                      min_confidence=min_confidence, cache=cache)
    result.update({"advisory": True, "authorized_action": False,
                   "image_sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    return result
