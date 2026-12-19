# adverge/decision/backends.py
"""Fake backend for tests and an optional Glance backend that never auto-downloads."""
from __future__ import annotations

import importlib.util
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .contract import DecisionResult, Question


class FakeBackend:
    name = "fake"
    model_id = "fake-v1"
    revision = "test"

    def __init__(self, answers: Optional[Sequence[Dict[str, Any]]] = None,
                 available: bool = True, fail: bool = False):
        self.answers = list(answers or [])
        self._available = available
        self.fail = fail

    def available(self) -> Dict[str, Any]:
        return {"ok": self._available,
                "reason": "" if self._available else "fake_unavailable"}

    def ask(self, state, questions, timeout: float = 10.0) -> List[DecisionResult]:
        if self.fail:
            raise RuntimeError("backend failure")
        out = []
        for index, question in enumerate(questions):
            row = self.answers[index] if index < len(self.answers) else {}
            out.append(DecisionResult(
                question=question.question,
                answer=row.get("answer"),
                probs=dict(row.get("probs") or {}),
                confidence=row.get("confidence"),
                kind=question.kind, backend=self.name,
                model_id=self.model_id, revision=self.revision,
                latency_ms=float(row.get("latency_ms") or 0.0)))
        return out


class GlanceBackend:
    """Optional real backend.

    Refuses unless: `glance` is importable, a local model directory is configured,
    the non-commercial licence is acknowledged, and download is explicitly
    allowed. `Glance.tiny()` is never used.
    """
    name = "glance"
    revision = "4B-preview"

    def __init__(self, model_path: Optional[str] = None,
                 acknowledge_non_commercial: bool = False,
                 allow_download: bool = False):
        self.model_path = model_path or os.environ.get("PEERFORGE_GLANCE_MODEL", "")
        self.acknowledge_non_commercial = bool(acknowledge_non_commercial)
        self.allow_download = bool(allow_download)
        self.model_id = self.model_path or "Vision-Decision/Glance-4B-preview"

    def available(self) -> Dict[str, Any]:
        if not importlib.util.find_spec("glance"):
            return {"ok": False, "reason": "glance_not_installed"}
        if not self.acknowledge_non_commercial:
            return {"ok": False, "reason": "non_commercial_licence_not_acknowledged"}
        if not self.model_path:
            return {"ok": False, "reason": "model_weights_not_configured"}
        if not self.allow_download and not Path(self.model_path).exists():
            return {"ok": False, "reason": "weights_not_local"}
        return {"ok": True, "reason": ""}

    def ask(self, state, questions: Sequence[Question],
            timeout: float = 10.0) -> List[DecisionResult]:
        status = self.available()
        if not status["ok"]:
            raise RuntimeError(status["reason"])
        from glance import Choice, Glance, Score, YesNo  # type: ignore

        started = time.time()
        model = Glance.from_pretrained(self.model_id)
        mapped = []
        for question in questions:
            if question.kind == "yesno":
                mapped.append(YesNo(question.question))
            elif question.kind == "choice":
                mapped.append(Choice(question.question, list(question.options)))
            elif question.kind == "score":
                mapped.append(Score(question.question, list(question.levels)))
            else:
                raise ValueError("unsupported typed question: " + question.kind)
        raw = model.ask(str(state), mapped, max_vis_tokens=2048)
        rows = raw if isinstance(raw, list) else [raw]
        out = []
        for question, item in zip(questions, rows):
            data = item.__dict__ if hasattr(item, "__dict__") else {}
            probs = {str(k): float(v) for k, v in (data.get("probs") or {}).items()}
            answer = data.get("answer")
            candidate = [abs(value) for value in probs.values()]
            confidence = None
            if len(candidate) == 2:
                confidence = max(candidate)
            elif probs:
                confidence = min(1.0, max(candidate))
            out.append(DecisionResult(
                question=question.question, answer=answer, probs=probs,
                confidence=confidence, kind=question.kind, backend=self.name,
                model_id=self.model_id, revision=self.revision,
                latency_ms=(time.time() - started) * 1000.0))
        return out


class MiniJevBackend:
    """Optional small-model backend: mini-Jev-multimodal (Qwen3-VL-2B).

    Output mapping: Glance `yesno` -> mini-Jev `noul`; `choice` -> choice;
    `score` -> score. `box` is refused: mini-Jev has no box head. The adapter is
    deliberately optional and never downloads on import/availability.
    """
    name = "mini_jev"
    revision = "2b"
    model_id = "AstitwaAgarwal/multimodal-jev"

    def __init__(self, model_path: Optional[str] = None,
                 allow_download: bool = False, n_perm: int = 4):
        self.model_path = model_path or os.environ.get("PEERFORGE_MINI_JEV_MODEL", "")
        self.allow_download = bool(allow_download)
        self.n_perm = max(1, int(n_perm))

    def available(self) -> Dict[str, Any]:
        if not importlib.util.find_spec("jev"):
            return {"ok": False, "reason": "mini_jev_not_installed"}
        if not self.model_path and not self.allow_download:
            return {"ok": False, "reason": "model_weights_not_configured"}
        if self.model_path and not Path(self.model_path).exists() and not self.allow_download:
            return {"ok": False, "reason": "weights_not_local"}
        return {"ok": True, "reason": ""}

    @staticmethod
    def _confidence(kind: str, data: Dict[str, Any]) -> Optional[float]:
        probs = data.get("probabilities") or {}
        values = [float(value) for value in probs.values()]
        if kind == "noul":
            value = data.get("noul")
            return max(float(value), 1.0 - float(value)) if value is not None else None
        return max(values) if values else None

    @classmethod
    def _convert(cls, questions: Sequence[Question],
                 answers: Dict[str, Dict[str, Any]]) -> List[DecisionResult]:
        out = []
        for index, question in enumerate(questions):
            data = answers.get("q%d" % index) or {}
            kind = "yesno" if question.kind == "yesno" else question.kind
            if question.kind == "yesno":
                answer = "yes" if float(data.get("noul") or 0.0) >= 0.5 else "no"
                probs = {answer: float(data.get("noul") or 0.0),
                         "no" if answer == "yes" else "yes":
                         1.0 - float(data.get("noul") or 0.0)}
            else:
                answer = data.get("choice")
                probs = {str(k): float(v) for k, v in
                         (data.get("probabilities") or {}).items()}
            out.append(DecisionResult(
                question=question.question, answer=answer, probs=probs,
                confidence=cls._confidence("noul" if kind == "yesno" else kind, data), kind=question.kind,
                backend=cls.name, model_id=cls.model_id, revision=cls.revision))
        return out

    def ask(self, state, questions: Sequence[Question],
            timeout: float = 10.0) -> List[DecisionResult]:
        status = self.available()
        if not status["ok"]:
            raise RuntimeError(status["reason"])
        from jev.decide import Decider  # type: ignore

        images = []
        text_state = state
        if isinstance(state, (str, Path)):
            path = Path(state)
            if path.is_file():
                images = [str(path)]
                text_state = ""
        payload: Dict[str, Any] = {}
        for index, question in enumerate(questions):
            if question.kind == "box":
                raise ValueError("mini-Jev has no box head")
            qid = "q%d" % index
            if question.kind == "yesno":
                payload[qid] = {"type": "noul", "instructions": question.question}
            elif question.kind == "choice":
                payload[qid] = {"type": "choice", "instructions": question.question,
                                "criteria": {key: key for key in question.options}}
            elif question.kind == "score":
                payload[qid] = {"type": "score", "instructions": question.question,
                                "criteria": {key: key for key in question.levels}}
            else:
                raise ValueError("unsupported typed question: " + question.kind)
        model = Decider.from_pretrained(self.model_path or self.model_id)
        result = model.decide(text_state, payload, images=images or None,
                              n_perm=self.n_perm)
        return self._convert(questions, result.get("answers") or {})


class OllamaTypedBackend:
    """Typed decisions through the already-running Ollama engine.

    Resource-reuse path: no second inference engine and no custom checkpoint.
    The model (`qwen3-vl:2b-instruct` by default) is an explicit `ollama pull`;
    this backend never pulls/loads a model on import or availability.
    """
    name = "ollama_typed"
    revision = "qwen3-vl"

    def __init__(self, model: str = "qwen3-vl:2b-instruct",
                 base_url: str = "http://127.0.0.1:11434",
                 timeout: float = 120.0, keep_alive: str = "0",
                 transport: Optional[Any] = None):
        self.model_id = str(model)
        self.base_url = str(base_url).rstrip("/")
        self.timeout = float(timeout)
        self.keep_alive = str(keep_alive)
        self._transport = transport

    def _get(self, path: str) -> Dict[str, Any]:
        import urllib.request
        url = self.base_url + path
        if self._transport is not None:
            return self._transport.get_json(url, self.timeout)
        with urllib.request.urlopen(url, timeout=self.timeout) as response:
            return __import__("json").loads(response.read().decode("utf-8"))

    def _post(self, path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        import json
        import urllib.request
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.base_url + path, data=data,
            headers={"Content-Type": "application/json"})
        if self._transport is not None:
            return self._transport.post_json(self.base_url + path, payload,
                                             self.timeout)
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def available(self) -> Dict[str, Any]:
        try:
            tags = self._get("/api/tags")
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": "ollama_unreachable:" + type(exc).__name__}
        names = {str(row.get("name")) for row in tags.get("models") or []}
        if self.model_id not in names and (self.model_id + ":latest") not in names:
            return {"ok": False, "reason": "model_not_pulled"}
        return {"ok": True, "reason": ""}

    @staticmethod
    def _prompt(question: Question) -> tuple[str, Dict[str, str]]:
        if question.kind == "yesno":
            options = {"yes": "yes", "no": "no"}
            return ("%s\nAnswer with exactly one token: yes or no.\nAnswer:" %
                    question.question, options)
        if question.kind == "choice":
            options = {chr(65 + i): str(label)
                       for i, label in enumerate(question.options)}
            listing = "\n".join("%s. %s" % (key, value)
                                for key, value in options.items())
            return ("%s\n%s\nAnswer with exactly one letter.\nAnswer:" %
                    (question.question, listing), options)
        if question.kind == "score":
            options = {chr(65 + i): str(label)
                       for i, label in enumerate(question.levels)}
            listing = "\n".join("%s. %s" % (key, value)
                                for key, value in options.items())
            return ("%s\n%s\nAnswer with exactly one letter.\nAnswer:" %
                    (question.question, listing), options)
        raise ValueError("unsupported typed question: " + question.kind)

    @staticmethod
    def _read_logprob(body: Dict[str, Any], options: Dict[str, str]) -> Dict[str, Any]:
        rows = body.get("logprobs") or []
        if not rows:
            raise ValueError("no_logprobs")
        first = rows[0]
        tops = first.get("top_logprobs") or []
        probs: Dict[str, float] = {}
        for row in tops:
            token = str(row.get("token") or "").strip().lower()
            for key, value in options.items():
                if token in (key.lower(), str(value).lower()):
                    import math
                    probs[key] = probs.get(key, 0.0) + math.exp(float(row.get("logprob") or -100.0))
        if not probs:
            token = str(first.get("token") or "").strip().lower()
            for key, value in options.items():
                if token in (key.lower(), str(value).lower()):
                    import math
                    probs[key] = math.exp(float(first.get("logprob") or -100.0))
        if not probs:
            raise ValueError("answer_token_not_in_options")
        top = max(probs, key=probs.get)
        total = sum(probs.values())
        return {"key": top, "label": options[top],
                "probs": {options[k]: round(v / total, 6) for k, v in probs.items()},
                "confidence": round(probs[top] / total, 6)}

    def ask(self, state, questions: Sequence[Question],
            timeout: float = 10.0) -> List[DecisionResult]:
        status = self.available()
        if not status["ok"]:
            raise RuntimeError(status["reason"])
        import base64
        images = []
        text_state = state
        if isinstance(state, (str, Path)):
            path = Path(state)
            if path.is_file():
                images = [base64.b64encode(path.read_bytes()).decode("ascii")]
                text_state = ""
        out = []
        for question in questions:
            prompt, options = self._prompt(question)
            payload: Dict[str, Any] = {
                "model": self.model_id, "prompt": prompt, "stream": False,
                "logprobs": True, "top_logprobs": 20,
                "options": {"temperature": 0, "num_predict": 2},
                "keep_alive": self.keep_alive,
            }
            if images:
                payload["images"] = images
            body = self._post("/api/generate", payload)
            parsed = self._read_logprob(body, options)
            out.append(DecisionResult(
                question=question.question, answer=parsed["label"],
                probs=parsed["probs"], confidence=parsed["confidence"],
                kind=question.kind, backend=self.name,
                model_id=self.model_id, revision=self.revision))
        return out


VISION_PREFERRED = "qwen3-vl:2b-instruct"
VISION_SUB2B_FALLBACK = "decider-2b-vision:latest"


def select_vision_backend(preferred: str = VISION_PREFERRED,
                          fallback: str = VISION_SUB2B_FALLBACK,
                          probe: bool = True) -> Dict[str, Any]:
    """Choose the typed vision engine: qwen first, then the measured sub-2B.

    The sub-2B fallback is 1.88B parameters and vision-capable. It is a fallback,
    not a calibration winner: the measured 5-per-class run scored accuracy 1.0
    with Brier 0.0378, while qwen scored accuracy 1.0 with Brier 0.0. The returned
    record says which route was chosen and why; an absent pair is typed.
    """
    for model, role in ((preferred, "preferred"), (fallback, "sub2b_fallback")):
        backend = OllamaTypedBackend(model=model)
        status = backend.available() if probe else {"ok": True, "reason": ""}
        if status.get("ok"):
            return {"ok": True, "backend": backend, "model": model,
                    "role": role, "reason": "",
                    "calibration": ("measured_5_per_class" if role == "sub2b_fallback"
                                    else "measured_5_per_class")}
    return {"ok": False, "unavailable": True,
            "reason": "no_vision_backend", "models": [preferred, fallback]}
