"""Complexity routing thresholds with honest calibrated/uncalibrated status.

Absolute path:
    /opt/peerforge

Thresholds map tier names to ascending float cutoffs loaded from a
``thresholds.json`` document of the form ``{"tiers": {name: cutoff}}``.
The scaler starts uncalibrated; ``calibrate`` updates cutoffs from
measured ``(complexity, tier)`` observations and flips the status to
calibrated only when every tier has at least ``min_samples``
measurements. ``route`` picks a tier deterministically from the
current cutoffs. ``status`` always reports the calibration state
explicitly.

This module never imports from ``adverge/core`` and uses only the
Python standard library.
"""

from __future__ import annotations

import json
import math
import os

DEFAULT_TIERS = {"simple": 0.33, "standard": 0.66}


def _check_tiers(tiers: dict) -> dict[str, float]:
    if not isinstance(tiers, dict) or len(tiers) == 0:
        raise ValueError("tiers must be a non-empty dict of name -> cutoff")
    cleaned: dict[str, float] = {}
    for name, cutoff in tiers.items():
        if not isinstance(name, str) or not name:
            raise ValueError("tier names must be non-empty strings")
        try:
            value = float(cutoff)
        except (TypeError, ValueError) as exc:
            raise ValueError("cutoff for tier '%s' must be numeric" % name) from exc
        if math.isnan(value) or math.isinf(value):
            raise ValueError("cutoff for tier '%s' must be finite" % name)
        cleaned[name] = value
    ordered = sorted(cleaned.items(), key=lambda item: (item[1], item[0]))
    for first, second in zip(ordered, ordered[1:]):
        if second[0] <= first[0]:
            raise ValueError("tier cutoffs must be strictly increasing; '%s' and '%s' collide" % (first[0], second[0]))
    return dict(ordered)


def load_thresholds(path: str) -> dict:
    """Load and validate a thresholds document; errors are explicit."""
    if not isinstance(path, str) or not path:
        raise ValueError("path must be a non-empty string")
    if not os.path.exists(path):
        return {"tiers": None, "error": "thresholds file does not exist: %s" % path}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError as exc:
        return {"tiers": None, "error": "cannot read thresholds file: %s" % exc}
    if not text.strip():
        return {"tiers": None, "error": "thresholds file is empty"}
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, ValueError) as exc:
        return {"tiers": None, "error": "thresholds file is corrupt JSON: %s" % exc}
    if not isinstance(data, dict) or not isinstance(data.get("tiers"), dict):
        return {"tiers": None, "error": "thresholds document must be an object with a 'tiers' object"}
    try:
        tiers = _check_tiers(data["tiers"])
    except ValueError as exc:
        return {"tiers": None, "error": str(exc)}
    return {"tiers": tiers, "error": None}


def save_thresholds(path: str, tiers: dict) -> dict:
    """Validate then atomically persist tiers; returns an explicit report."""
    if not isinstance(path, str) or not path:
        raise ValueError("path must be a non-empty string")
    cleaned = _check_tiers(tiers)
    parent = os.path.dirname(os.path.abspath(path))
    try:
        os.makedirs(parent, exist_ok=True)
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"tiers": cleaned}, sort_keys=True, indent=2) + "\n")
        os.replace(tmp_path, path)
    except OSError as exc:
        return {"saved": False, "path": path, "error": str(exc)}
    return {"saved": True, "path": path, "tiers": dict(cleaned)}


class ComplexityScaler:
    """Deterministic complexity router with explicit calibration state."""

    def __init__(self, tiers: dict | None = None) -> None:
        self._tiers = _check_tiers(dict(tiers) if tiers is not None else dict(DEFAULT_TIERS))
        self._calibrated = False
        self._n_measurements = 0

    def load(self, path: str) -> dict:
        """Load cutoffs from file; invalid files leave current tiers intact."""
        report = load_thresholds(path)
        if report["tiers"] is None:
            return {"loaded": False, "tiers": dict(self._tiers), "error": report["error"]}
        self._tiers = dict(report["tiers"])
        self._calibrated = False
        return {"loaded": True, "tiers": dict(self._tiers), "error": None}

    def save(self, path: str) -> dict:
        """Persist current cutoffs; returns the save report."""
        return save_thresholds(path, self._tiers)

    def route(self, complexity_score) -> dict:
        """Pick the first tier whose cutoff covers the score, else the top tier."""
        try:
            score = float(complexity_score)
        except (TypeError, ValueError) as exc:
            raise ValueError("complexity_score must be numeric") from exc
        if math.isnan(score) or math.isinf(score):
            raise ValueError("complexity_score must be finite")
        ordered = sorted(self._tiers.items(), key=lambda item: (item[1], item[0]))
        for name, cutoff in ordered:
            if score <= cutoff:
                return {"tier": name, "score": score, "cutoff": cutoff, "calibrated": self._calibrated}
        top, cutoff = ordered[-1]
        return {"tier": top, "score": score, "cutoff": cutoff, "calibrated": self._calibrated}

    def calibrate(self, trial_data, min_samples: int = 3) -> dict:
        """Update cutoffs from ``(complexity, tier)`` measurements.

        Each tier keeps the max observed complexity of the tier below as
        its new cutoff (midpoint between consecutive tier maxima, last
        tier keeps the global max). Status flips to calibrated only
        when every tier has at least ``min_samples`` observations;
        otherwise it stays uncalibrated with an explicit reason.
        """
        try:
            required = int(min_samples)
        except (TypeError, ValueError) as exc:
            raise ValueError("min_samples must be a positive int") from exc
        if required < 1:
            raise ValueError("min_samples must be a positive int")
        if trial_data is None:
            raise ValueError("trial_data must be a sequence, not None")
        try:
            rows = list(trial_data)
        except TypeError as exc:
            raise ValueError("trial_data must be a sequence") from exc
        if len(rows) == 0:
            raise ValueError("trial_data must not be empty")
        per_tier: dict[str, list[float]] = {name: [] for name in self._tiers}
        for entry in rows:
            if not isinstance(entry, dict):
                raise ValueError("each measurement must be a dict with 'complexity' and 'tier'")
            tier = entry.get("tier")
            if tier not in per_tier:
                raise ValueError("unknown tier '%r'; known: %s" % (tier, sorted(per_tier.keys())))
            try:
                value = float(entry.get("complexity"))
            except (TypeError, ValueError) as exc:
                raise ValueError("measurement complexity must be numeric") from exc
            if math.isnan(value) or math.isinf(value):
                raise ValueError("measurement complexity must be finite")
            per_tier[tier].append(value)
        counts = {name: len(values) for name, values in per_tier.items()}
        self._n_measurements += len(rows)
        short = sorted([name for name, total in counts.items() if total < required])
        if short:
            return {
                "calibrated": False,
                "tiers": dict(self._tiers),
                "counts": counts,
                "reason": "uncalibrated: tiers below min_samples %d: %s" % (required, short),
            }
        ordered = sorted(self._tiers.keys(), key=lambda name: (self._tiers[name], name))
        maxima = {name: max(per_tier[name]) for name in ordered}
        updated: dict[str, float] = {}
        for position, name in enumerate(ordered):
            if position < len(ordered) - 1:
                nxt = ordered[position + 1]
                updated[name] = (maxima[name] + maxima[nxt]) / 2.0
            else:
                updated[name] = maxima[name]
        self._tiers = _check_tiers(updated)
        self._calibrated = True
        return {
            "calibrated": True,
            "tiers": dict(self._tiers),
            "counts": counts,
            "reason": "calibrated from %d measurements" % len(rows),
        }

    def status(self) -> dict:
        """Explicit calibration state plus current cutoffs."""
        state = "calibrated" if self._calibrated else "uncalibrated"
        return {
            "status": state,
            "calibrated": self._calibrated,
            "tiers": dict(self._tiers),
            "n_measurements": self._n_measurements,
        }
