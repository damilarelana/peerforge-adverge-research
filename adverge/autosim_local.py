"""Built-in deterministic local simulation/program-discovery fallback.

This is a bounded local engine used by the AutoSim broker when no external
``autosim`` runtime is available (or when ``AUTOSIM_BACKEND=local`` is chosen).
It is deliberately honest: every run record says ``backend: "local-deterministic"``
and names whether the dataset came from the application directory or from a
deterministic synthetic local fixture.  It does not claim to be the external
AutoSim program-synthesis loop.
"""
from __future__ import annotations

import csv
import json
import math
import hashlib
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

SCHEMA = "adverge-autosim-local/1"
BEST_ENGINE = "local-deterministic"
MAX_DATA_BYTES = 5 * 1024 * 1024


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _log(path: Optional[Path], line: str) -> None:
    if not path:
        return
    try:
        with path.open("a", encoding="utf-8") as stream:
            stream.write(line.rstrip() + "\n")
    except OSError:
        pass


def _candidate_files(app_dir: Path, dataset: str) -> List[Path]:
    name = str(dataset or "").strip()
    if not name or "/" in name or "\\" in name or ".." in Path(name).parts:
        return []
    roots = [app_dir, app_dir / "datasets", app_dir / "data",
             app_dir.parent / "datasets", app_dir.parent / "data"]
    names = [name] if Path(name).suffix else [name + ".json", name + ".jsonl", name + ".csv"]
    out: List[Path] = []
    for root in roots:
        for candidate_name in names:
            candidate = root / candidate_name
            if candidate.is_file() and candidate.stat().st_size <= MAX_DATA_BYTES:
                out.append(candidate)
    return out


def _load_points(path: Path) -> Tuple[List[float], List[float]]:
    if path.suffix.lower() == ".csv":
        rows = list(csv.reader(path.read_text(encoding="utf-8", errors="replace").splitlines()))
        xs: List[float] = []
        ys: List[float] = []
        for row in rows:
            if len(row) < 2:
                continue
            try:
                x, y = float(row[0]), float(row[1])
            except ValueError:
                continue
            xs.append(x); ys.append(y)
        return xs, ys
    if path.suffix.lower() == ".jsonl":
        docs = []
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, Mapping):
                docs.append(row)
    else:
        raw = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        if isinstance(raw, Mapping):
            if isinstance(raw.get("x"), list) and isinstance(raw.get("y"), list):
                return [float(v) for v in raw["x"]], [float(v) for v in raw["y"]]
            docs = raw.get("points") or raw.get("data") or raw.get("samples") or []
        else:
            docs = raw
    xs, ys = [], []
    if isinstance(docs, list):
        for row in docs:
            if not isinstance(row, Mapping):
                continue
            x = row.get("x", row.get("input", row.get("t")))
            y = row.get("y", row.get("output", row.get("value")))
            try:
                xs.append(float(x)); ys.append(float(y))
            except (TypeError, ValueError):
                continue
    return xs, ys


def _synthetic_points(dataset: str, count: int = 32) -> Tuple[List[float], List[float]]:
    seed = int(hashlib.sha256(str(dataset).encode("utf-8")).hexdigest()[:8], 16)
    xs, ys = [], []
    slope = 0.5 + (seed % 17) / 10.0
    intercept = -1.0 + ((seed // 17) % 21) / 10.0
    for index in range(max(8, min(128, count))):
        x = -2.0 + 4.0 * index / max(1, min(128, count) - 1)
        noise = math.sin(seed + index * 0.7) * 0.03
        xs.append(round(x, 6))
        ys.append(round(slope * x + intercept + noise, 6))
    return xs, ys


def _solve(matrix: List[List[float]], vector: List[float]) -> Optional[List[float]]:
    n = len(vector)
    a = [row[:] + [vector[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda row: abs(a[row][col]))
        if abs(a[pivot][col]) < 1e-12:
            return None
        a[col], a[pivot] = a[pivot], a[col]
        divisor = a[col][col]
        a[col] = [item / divisor for item in a[col]]
        for row in range(n):
            if row == col:
                continue
            factor = a[row][col]
            if factor:
                a[row] = [left - factor * right for left, right in zip(a[row], a[col])]
    return [a[i][-1] for i in range(n)]


def _fit_polynomial(xs: Sequence[float], ys: Sequence[float], degree: int) -> Optional[Dict[str, Any]]:
    if len(xs) < degree + 1:
        return None
    size = degree + 1
    matrix = [[sum((x ** (i + j)) for x in xs) for j in range(size)] for i in range(size)]
    vector = [sum((y * (x ** i)) for x, y in zip(xs, ys)) for i in range(size)]
    coeffs = _solve(matrix, vector)
    if coeffs is None:
        return None
    preds = [sum(c * (x ** i) for i, c in enumerate(coeffs)) for x in xs]
    mse = sum((p - y) ** 2 for p, y in zip(preds, ys)) / max(1, len(ys))
    return {"degree": degree, "coefficients": [round(c, 8) for c in coeffs],
            "mse": round(mse, 10), "rmse": round(math.sqrt(mse), 8),
            "predictions": [round(p, 6) for p in preds]}


def run_local(*, app_dir: Path | str, dataset: str, iterations: int = 2,
              kb_path: Optional[Path | str] = None, run_dir: Optional[Path | str] = None,
              run_id: str = "", log_path: Optional[Path | str] = None) -> Dict[str, Any]:
    """Run the bounded local fit and write the AutoSim-compatible run bundle."""
    app = Path(app_dir).expanduser()
    if not app.is_dir():
        raise ValueError("app is not a directory")
    run_root = Path(run_dir or app)
    run_root.mkdir(parents=True, exist_ok=True)
    kb = Path(kb_path) if kb_path else run_root / "kb.sqlite"
    kb.parent.mkdir(parents=True, exist_ok=True)
    log = Path(log_path) if log_path else None
    files = _candidate_files(app, dataset)
    source = "application"
    if files:
        try:
            xs, ys = _load_points(files[0])
            if len(xs) < 2:
                raise ValueError("fewer than two numeric points")
            dataset_path = str(files[0])
        except Exception:
            xs, ys = _synthetic_points(dataset)
            source = "synthetic-local"
            dataset_path = ""
    else:
        xs, ys = _synthetic_points(dataset)
        source = "synthetic-local"
        dataset_path = ""
    _log(log, "local engine: %s dataset=%s source=%s points=%d" % (BEST_ENGINE, dataset, source, len(xs)))
    attempts: List[Dict[str, Any]] = []
    best: Optional[Dict[str, Any]] = None
    for degree in range(0, max(1, min(5, int(iterations))) + 0):
        if degree > 3:
            break
        candidate = _fit_polynomial(xs, ys, degree)
        if candidate is None:
            continue
        attempts.append({"attempt": len(attempts) + 1, "degree": degree,
                         "rmse": candidate["rmse"], "coefficients": candidate["coefficients"]})
        _log(log, "attempt %d degree=%d rmse=%.8f" % (len(attempts), degree, candidate["rmse"]))
        if best is None or candidate["rmse"] < best["rmse"]:
            best = candidate
    if best is None:
        raise RuntimeError("local_fit_failed")
    summary = (
        "# Local deterministic discovery run\n\n"
        "- dataset: `%s`\n- source: `%s`\n- points: %d\n"
        "- best polynomial degree: %d\n- coefficients: `%s`\n- RMSE: %.8f\n\n"
        "This is the bounded local deterministic fit backend, not the external AutoSim program-synthesis loop.\n"
        % (dataset, source, len(xs), best["degree"], best["coefficients"], best["rmse"])
    )
    run_doc = {
        "schema": SCHEMA,
        "run_id": run_id,
        "engine": BEST_ENGINE,
        "dataset": dataset,
        "dataset_source": source,
        "dataset_path": dataset_path,
        "app": str(app),
        "iterations": max(1, int(iterations)),
        "attempts": attempts,
        "best": best,
        "status": "completed",
        "generated_at": _now(),
    }
    (run_root / "run.json").write_text(json.dumps(run_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    metrics = {"schema": SCHEMA, "points": len(xs), "attempts": len(attempts),
               "best_degree": best["degree"], "mse": best["mse"], "rmse": best["rmse"]}
    (run_root / "metrics.json").write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (run_root / "summary.md").write_text(summary, encoding="utf-8")
    payload = {"xs": xs, "ys": ys, "best": best, "summary": summary, "metrics": metrics,
               "dataset_source": source, "engine": BEST_ENGINE}
    (run_root / "local_viewer.html").write_text(local_viewer_html(payload), encoding="utf-8")
    with sqlite3.connect(str(kb)) as connection:
        connection.execute("CREATE TABLE IF NOT EXISTS runs (run_id TEXT PRIMARY KEY, engine TEXT, dataset TEXT, status TEXT, created_at TEXT)")
        connection.execute("CREATE TABLE IF NOT EXISTS results (run_id TEXT, attempt INTEGER, degree INTEGER, rmse REAL, coefficients TEXT)")
        connection.execute("INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?)",
                           (run_id, BEST_ENGINE, str(dataset), "completed", _now()))
        connection.execute("DELETE FROM results WHERE run_id = ?", (run_id,))
        for row in attempts:
            connection.execute("INSERT INTO results VALUES (?,?,?,?,?)",
                               (run_id, row["attempt"], row["degree"], row["rmse"],
                                json.dumps(row["coefficients"])))
        connection.commit()
    return {"ok": True, "run_id": run_id, "kb": str(kb), "run_dir": str(run_root),
            "summary": summary, "metrics": metrics, "best": best,
            "dataset_source": source, "engine": BEST_ENGINE}


def local_viewer_html(payload: Mapping[str, Any]) -> str:
    """A self-contained SVG viewer for a local deterministic run (no network)."""
    xs = list(payload.get("xs") or [])
    ys = list(payload.get("ys") or [])
    best = payload.get("best") if isinstance(payload.get("best"), Mapping) else {}
    coeffs = list(best.get("coefficients") or [0.0])
    if xs and ys:
        xmin, xmax = min(xs), max(xs)
        ymin, ymax = min(ys), max(ys)
        if xmax == xmin:
            xmax = xmin + 1.0
        if ymax == ymin:
            ymax = ymin + 1.0
        def sx(x: float) -> float:
            return 50.0 + (x - xmin) / (xmax - xmin) * 500.0
        def sy(y: float) -> float:
            return 300.0 - (y - ymin) / (ymax - ymin) * 240.0
        points = " ".join("%.2f,%.2f" % (sx(x), sy(y)) for x, y in zip(xs, ys))
        poly = " ".join("%.2f,%.2f" % (
            sx(x), sy(sum(c * (x ** i) for i, c in enumerate(coeffs)))) for x in xs)
    else:
        points = poly = ""
    return (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">"
        "<title>Local deterministic run</title><style>body{background:#0d0d13;color:#eee;font:14px system-ui;padding:20px}"
        "svg{background:#111827;border:1px solid #30363d}</style></head><body>"
        "<h1>Local deterministic run</h1><pre>%s</pre>"
        "<svg viewBox=\"0 0 600 340\" width=\"600\" height=\"340\" role=\"img\" aria-label=\"data and fit\">"
        "<polyline fill=\"none\" stroke=\"#58a6ff\" stroke-width=\"2\" points=\"%s\"/>"
        "<polyline fill=\"none\" stroke=\"#f59e0b\" stroke-width=\"2\" points=\"%s\"/>"
        "<text x=\"20\" y=\"330\" fill=\"#9ca3af\">dataset: %s · engine: %s</text></svg></body></html>"
        % (str(payload.get("summary") or "").replace("&", "&amp;").replace("<", "&lt;"), points, poly,
           str(payload.get("dataset_source") or ""), str(payload.get("engine") or BEST_ENGINE))
    )


__all__ = ["BEST_ENGINE", "MAX_DATA_BYTES", "SCHEMA", "local_viewer_html", "run_local"]
