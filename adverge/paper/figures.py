"""Deterministic scientific figure rendering for manuscript bundles.

Data figures are emitted as PGFPlots/TikZ axes so colour, legends, error bars,
heatmaps and 3D surfaces compile inside the same ``pdflatex`` run without a
Python plotting dependency or shell escape.  Qualitative images are *never
invented*: an ``image`` figure must name a recorded asset inside the task
directory (PNG/JPG/PDF), which is hashed into the manuscript manifest and
copied into the temporary compile directory for ``\\includegraphics``.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .latex import escape_latex
from . import assets as _assets
from . import renders as _renders

PLOT_KINDS = ("bar", "grouped_bar", "stacked_bar", "line", "scatter",
              "heatmap", "surface")
SUPPORTED_KINDS = PLOT_KINDS + ("multi_panel", "image", "render", "video")
ASSET_EXTENSIONS = (".png", ".jpg", ".jpeg", ".pdf")
VIDEO_EXTENSIONS = _assets.VIDEO_EXTENSIONS
POSTER_EXTENSIONS = (".png", ".jpg", ".jpeg")
DEFAULT_COLORS = ("blue!75!black", "orange!85!black", "green!55!black",
                  "red!70!black", "purple!70!black", "teal!70!black")
_SAFE_COLOR = re.compile(r"^[A-Za-z0-9!._/-]+$")


def figure_kind(figure: Mapping[str, Any]) -> str:
    """Resolve the figure kind, keeping legacy bare figures as bars."""
    raw = str(figure.get("kind") or "").strip().lower()
    if raw:
        return raw
    if figure.get("generator") or figure.get("spec") is not None:
        return "render"
    if figure.get("asset_id"):
        return "image"
    if figure.get("asset"):
        return "image"
    if figure.get("panels"):
        return "multi_panel"
    if figure.get("z") is not None:
        return "surface"
    if figure.get("matrix") is not None:
        return "heatmap"
    if figure.get("x") is not None and figure.get("y") is not None:
        return "line"
    if figure.get("series"):
        return "bar"
    return "bar"


def uses_pgfplots(figure: Mapping[str, Any]) -> bool:
    kind = figure_kind(figure)
    if kind in PLOT_KINDS:
        return True
    if kind == "multi_panel":
        return any(uses_pgfplots(row) for row in _rows(figure.get("panels")))
    return False


def uses_graphicx(figure: Mapping[str, Any]) -> bool:
    kind = figure_kind(figure)
    if kind in ("image", "render", "video"):
        return True
    if kind == "multi_panel":
        return any(uses_graphicx(row) for row in _rows(figure.get("panels")))
    return False


def _rows(value: Any) -> List[Mapping[str, Any]]:
    return [row for row in (value or []) if isinstance(row, Mapping)]


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        text = str(value).strip().replace(",", "").rstrip("%")
        if not re.fullmatch(r"-?\d+(?:\.\d+)?", text):
            return None
        try:
            number = float(text)
        except ValueError:
            return None
    return number if number == number and number not in (float("inf"), float("-inf")) else None


def _fmt(value: float) -> str:
    return ("%.10g" % float(value))


def _color(figure: Mapping[str, Any], index: int) -> str:
    supplied = figure.get("colors")
    if isinstance(supplied, (list, tuple)) and supplied:
        candidate = str(supplied[index % len(supplied)])
        if _SAFE_COLOR.fullmatch(candidate):
            return candidate
    return DEFAULT_COLORS[index % len(DEFAULT_COLORS)]


def _colormap(figure: Mapping[str, Any]) -> str:
    candidate = str(figure.get("colormap") or "viridis").strip()
    return candidate if _SAFE_COLOR.fullmatch(candidate) else "viridis"


def _label(value: Any) -> str:
    return escape_latex(str(value if value is not None else ""))


def _axis_options(figure: Mapping[str, Any], *, extra: Sequence[str] = ()) -> List[str]:
    opts: List[str] = ["width=0.88\\linewidth", "height=5.4cm"]
    if figure.get("title"):
        opts.append("title={%s}" % _label(figure.get("title")))
    if figure.get("xlabel"):
        opts.append("xlabel={%s}" % _label(figure.get("xlabel")))
    if figure.get("ylabel"):
        opts.append("ylabel={%s}" % _label(figure.get("ylabel")))
    if figure.get("zlabel"):
        opts.append("zlabel={%s}" % _label(figure.get("zlabel")))
    if figure.get("logx"):
        opts.append("xmode=log")
    if figure.get("logy"):
        opts.append("ymode=log")
    if figure.get("grid", True):
        opts.append("grid=major")
        opts.append("major grid style={gray!25}")
    if figure.get("legend", True):
        opts.append("legend style={font=\\scriptsize, draw=none, fill=none}")
    if figure.get("ymin") is not None and _number(figure.get("ymin")) is not None:
        opts.append("ymin=%s" % _fmt(_number(figure.get("ymin")) or 0.0))
    if figure.get("ymax") is not None and _number(figure.get("ymax")) is not None:
        opts.append("ymax=%s" % _fmt(_number(figure.get("ymax")) or 0.0))
    opts.extend(extra)
    return opts


def _series_values(row: Mapping[str, Any]) -> List[Any]:
    for key in ("values", "y", "data"):
        if isinstance(row.get(key), (list, tuple)):
            return list(row.get(key))
    return []


def _series_x(row: Mapping[str, Any], count: int, figure: Mapping[str, Any]) -> List[Any]:
    for key in ("x", "xs"):
        if isinstance(row.get(key), (list, tuple)):
            return list(row.get(key))
    if isinstance(figure.get("x"), (list, tuple)):
        return list(figure.get("x"))
    labels = figure.get("labels")
    if isinstance(labels, (list, tuple)) and labels:
        return list(range(min(count, len(labels)))) if count else []
    return list(range(count))


def _parse_series(figure: Mapping[str, Any], kind: str,
                  blockers: List[str]) -> Optional[List[Dict[str, Any]]]:
    ident = str(figure.get("id") or "figure")
    raw_series = figure.get("series")
    if not isinstance(raw_series, (list, tuple)) or not raw_series:
        if kind in ("line", "scatter") and figure.get("y") is not None:
            raw_series = [{"name": figure.get("title") or "series",
                           "x": figure.get("x"),
                           "y": figure.get("y")}]
        else:
            blockers.append("empty_figure:%s" % ident)
            return None
    labels = figure.get("labels")
    if kind in ("bar", "grouped_bar", "stacked_bar") and (
            not isinstance(labels, (list, tuple)) or not labels):
        blockers.append("empty_figure:%s" % ident)
        return None
    parsed: List[Dict[str, Any]] = []
    for index, raw in enumerate(raw_series):
        if isinstance(raw, Mapping):
            row = dict(raw)
        elif isinstance(raw, (list, tuple)):
            row = {"name": "series %d" % (index + 1), "values": list(raw)}
        else:
            blockers.append("non_numeric_figure:%s" % ident)
            return None
        values = _series_values(row)
        if not values:
            blockers.append("non_numeric_figure:%s" % ident)
            return None
        numbers = [_number(value) for value in values]
        if any(value is None for value in numbers):
            blockers.append("non_numeric_figure:%s" % ident)
            return None
        xs = _series_x(row, len(numbers), figure)
        if xs and len(xs) < len(numbers):
            blockers.append("non_numeric_figure:%s" % ident)
            return None
        x_numbers = [_number(value) for value in xs]
        if xs and any(value is None for value in x_numbers):
            # Categorical values are okay for lines when labels were supplied.
            if not isinstance(labels, (list, tuple)) or not labels:
                blockers.append("non_numeric_figure:%s" % ident)
                return None
            x_numbers = list(range(len(numbers)))
        errors_raw = row.get("errors")
        if errors_raw is None:
            errors_raw = row.get("error") or row.get("std")
        errors: List[float] = []
        if isinstance(errors_raw, (list, tuple)):
            for item in list(errors_raw)[:len(numbers)]:
                parsed_error = _number(item)
                if parsed_error is None:
                    blockers.append("non_numeric_figure:%s" % ident)
                    return None
                errors.append(abs(parsed_error))
        parsed.append({"name": str(row.get("name") or "series %d" % (index + 1)),
                       "values": [float(value) for value in numbers],
                       "x": [float(value) for value in x_numbers] if x_numbers else [],
                       "errors": errors,
                       "marker": str(row.get("marker") or "")})
    return parsed


def _coordinates(points: Sequence[Tuple[str, float]], errors: Sequence[float]) -> str:
    chunks: List[str] = []
    for index, (x, y) in enumerate(points):
        error = errors[index] if index < len(errors) else 0.0
        if error:
            chunks.append("(%s,%s) += (0,%s)" % (x, _fmt(y), _fmt(error)))
        else:
            chunks.append("(%s,%s)" % (x, _fmt(y)))
    return " ".join(chunks)


def _error_options(row: Mapping[str, Any]) -> str:
    errors = row.get("errors") or []
    return ", error bars/.cd, y dir=both, y explicit" if any(errors) else ""


def _render_bar(figure: Mapping[str, Any], kind: str,
                blockers: List[str]) -> Optional[str]:
    parsed = _parse_series(figure, kind, blockers)
    if not parsed:
        return None
    labels = [str(item) for item in (figure.get("labels") or [])]
    ident = str(figure.get("id") or "figure")
    for row in parsed:
        if len(row["values"]) != len(labels):
            blockers.append("figure_length_mismatch:%s" % ident)
            return None
    opts = _axis_options(figure, extra=[
        "ybar" if kind != "stacked_bar" else "ybar stacked",
        "xtick={%s}" % ",".join(str(i) for i in range(len(labels))),
        "xticklabels={%s}" % ",".join(_label(item) for item in labels),
        "x tick label style={font=\\scriptsize, rotate=0, align=center}",
        "enlarge x limits=0.08",
        "bar width=9pt",
    ])
    lines = ["\\begin{tikzpicture}", "\\begin{axis}[%s]" % ", ".join(opts)]
    for index, row in enumerate(parsed):
        color = _color(figure, index)
        points = [(str(item), value) for item, value in enumerate(row["values"])]
        lines.append("\\addplot[fill=%s, draw=%s!80!black%s] coordinates {%s};"
                     % (color, color, _error_options(row),
                        _coordinates(points, row["errors"])))
        lines.append("\\addlegendentry{%s}" % _label(row["name"]))
    lines.extend(["\\end{axis}", "\\end{tikzpicture}"])
    return "\n".join(lines)


def _render_line_scatter(figure: Mapping[str, Any], kind: str,
                         blockers: List[str]) -> Optional[str]:
    parsed = _parse_series(figure, kind, blockers)
    if not parsed:
        return None
    ident = str(figure.get("id") or "figure")
    labels = [str(item) for item in (figure.get("labels") or [])]
    extra: List[str] = []
    if labels:
        count = max(len(row["values"]) for row in parsed)
        extra += ["xtick={%s}" % ",".join(str(i) for i in range(count)),
                  "xticklabels={%s}" % ",".join(_label(item) for item in labels[:count]),
                  "x tick label style={font=\\scriptsize, rotate=0, align=center}"]
    opts = _axis_options(figure, extra=extra)
    lines = ["\\begin{tikzpicture}", "\\begin{axis}[%s]" % ", ".join(opts)]
    for index, row in enumerate(parsed):
        color = _color(figure, index)
        if len(row["x"]) < len(row["values"]):
            blockers.append("figure_length_mismatch:%s" % ident)
            return None
        points = [(_fmt(x), y) for x, y in zip(row["x"][:len(row["values"])], row["values"])]
        style = "only marks, mark=*" if kind == "scatter" else "mark=%s, thick" % (row["marker"] or "*")
        lines.append("\\addplot[%s, color=%s%s] coordinates {%s};"
                     % (style, color, _error_options(row),
                        _coordinates(points, row["errors"])))
        lines.append("\\addlegendentry{%s}" % _label(row["name"]))
    lines.extend(["\\end{axis}", "\\end{tikzpicture}"])
    return "\n".join(lines)


def _render_heatmap(figure: Mapping[str, Any], blockers: List[str]) -> Optional[str]:
    ident = str(figure.get("id") or "figure")
    matrix = figure.get("matrix")
    if not isinstance(matrix, (list, tuple)) or not matrix:
        blockers.append("empty_figure:%s" % ident)
        return None
    rows: List[List[float]] = []
    for raw_row in matrix:
        if not isinstance(raw_row, (list, tuple)):
            blockers.append("non_numeric_figure:%s" % ident)
            return None
        values = [_number(item) for item in raw_row]
        if any(value is None for value in values):
            blockers.append("non_numeric_figure:%s" % ident)
            return None
        rows.append([float(value) for value in values])
    cols = len(rows[0]) if rows else 0
    if not cols or any(len(row) != cols for row in rows):
        blockers.append("figure_matrix_ragged:%s" % ident)
        return None
    if len(rows) < 2 or cols < 2:
        blockers.append("figure_matrix_too_small:%s" % ident)
        return None
    x_labels = figure.get("x_labels")
    y_labels = figure.get("y_labels")
    opts = _axis_options(figure, extra=[
        "colorbar" if figure.get("colorbar", True) else "",
        "colormap/%s" % _colormap(figure),
        "xtick={%s}" % ",".join(str(i) for i in range(cols)),
        "ytick={%s}" % ",".join(str(i) for i in range(len(rows))),
    ] + ([("xticklabels={%s}" % ",".join(_label(item) for item in x_labels))] if isinstance(x_labels, (list, tuple)) and x_labels else [])
      + ([("yticklabels={%s}" % ",".join(_label(item) for item in y_labels))] if isinstance(y_labels, (list, tuple)) and y_labels else []))
    coords = []
    for y, row in enumerate(rows):
        for x, value in enumerate(row):
            coords.append("(%d,%d) [%s]" % (x, y, _fmt(value)))
    lines = ["\\begin{tikzpicture}", "\\begin{axis}[%s]" % ", ".join(item for item in opts if item)]
    lines.append("\\addplot[matrix plot*, mesh/cols=%d, mesh/rows=%d, point meta=explicit, shader=flat] coordinates {%s};"
                 % (cols, len(rows), " ".join(coords)))
    lines.extend(["\\end{axis}", "\\end{tikzpicture}"])
    return "\n".join(lines)


def _render_surface(figure: Mapping[str, Any], blockers: List[str]) -> Optional[str]:
    ident = str(figure.get("id") or "figure")
    matrix = figure.get("z")
    if not isinstance(matrix, (list, tuple)) or not matrix:
        blockers.append("empty_figure:%s" % ident)
        return None
    rows: List[List[float]] = []
    for raw_row in matrix:
        if not isinstance(raw_row, (list, tuple)):
            blockers.append("non_numeric_figure:%s" % ident)
            return None
        values = [_number(item) for item in raw_row]
        if any(value is None for value in values):
            blockers.append("non_numeric_figure:%s" % ident)
            return None
        rows.append([float(value) for value in values])
    cols = len(rows[0]) if rows else 0
    if not cols or any(len(row) != cols for row in rows):
        blockers.append("figure_matrix_ragged:%s" % ident)
        return None
    if len(rows) < 2 or cols < 2:
        blockers.append("figure_matrix_too_small:%s" % ident)
        return None
    xs = figure.get("x")
    ys = figure.get("y")
    xs = [_number(item) for item in xs] if isinstance(xs, (list, tuple)) and xs else list(range(cols))
    ys = [_number(item) for item in ys] if isinstance(ys, (list, tuple)) and ys else list(range(len(rows)))
    if any(value is None for value in xs) or any(value is None for value in ys) or len(xs) != cols or len(ys) != len(rows):
        blockers.append("figure_length_mismatch:%s" % ident)
        return None
    opts = _axis_options(figure, extra=[
        "colorbar" if figure.get("colorbar", True) else "",
        "colormap/%s" % _colormap(figure),
    ])
    table = []
    for y_index, row in enumerate(rows):
        for x_index, value in enumerate(row):
            table.append("%s %s %s" % (_fmt(float(xs[x_index])), _fmt(float(ys[y_index])), _fmt(value)))
    lines = ["\\begin{tikzpicture}", "\\begin{axis}[view={-35}{25}, %s]" % ", ".join(item for item in opts if item)]
    lines.append("\\addplot3[surf, shader=interp, mesh/rows=%d, mesh/cols=%d, colormap/%s, colorbar] table[row sep=\\\\] {%s \\\\};"
                 % (len(rows), cols, _colormap(figure), " \\\\ ".join(table)))
    lines.extend(["\\end{axis}", "\\end{tikzpicture}"])
    return "\n".join(lines)


def _resolve_asset(figure: Mapping[str, Any], task_dir: Optional[Path | str],
                   blockers: List[str], records: List[Dict[str, Any]]) -> Optional[str]:
    ident = str(figure.get("id") or "figure")
    raw = str(figure.get("asset") or "").strip()
    if not raw:
        blockers.append("figure_asset_missing:%s" % ident)
        return None
    if task_dir is None:
        blockers.append("figure_asset_no_task_dir:%s" % ident)
        return None
    root = Path(task_dir).resolve()
    candidate = Path(raw)
    if candidate.is_absolute() or any(ch in raw for ch in "{}\n\r"):
        blockers.append("figure_asset_outside_task:%s" % ident)
        return None
    resolved = (root / candidate).resolve()
    try:
        relative = resolved.relative_to(root).as_posix()
    except ValueError:
        blockers.append("figure_asset_outside_task:%s" % ident)
        return None
    if not resolved.is_file():
        blockers.append("figure_asset_missing:%s:%s" % (ident, raw))
        return None
    if resolved.suffix.lower() not in ASSET_EXTENSIONS:
        blockers.append("figure_asset_unsupported:%s:%s" % (ident, resolved.suffix.lower()))
        return None
    digest = hashlib.sha256(resolved.read_bytes()).hexdigest()
    expected = str(figure.get("sha256") or "").strip().lower()
    if expected and expected != digest:
        blockers.append("figure_asset_hash_mismatch:%s" % ident)
        return None
    records.append({"id": ident, "kind": "image", "asset": relative,
                    "sha256": digest, "bytes": resolved.stat().st_size,
                    "media_type": "image", "synthetic": False})
    return relative


def _roundtrip_asset_file(root: Path, relative: str, expected_sha: str,
                          blockers: List[str], prefix: str,
                          ident: str) -> Optional[Tuple[str, str, int]]:
    """Resolve one relative file inside ``root`` and verify its digest."""
    candidate = Path(str(relative or ""))
    if not relative or candidate.is_absolute() or any(ch in str(relative) for ch in "{}\n\r"):
        blockers.append("%s_outside_task:%s" % (prefix, ident))
        return None
    resolved = (root / candidate).resolve()
    try:
        relative_path = resolved.relative_to(root).as_posix()
    except ValueError:
        blockers.append("%s_outside_task:%s" % (prefix, ident))
        return None
    if not resolved.is_file():
        blockers.append("%s_missing:%s:%s" % (prefix, ident, relative))
        return None
    digest = hashlib.sha256(resolved.read_bytes()).hexdigest()
    if expected_sha and expected_sha != digest:
        blockers.append("%s_hash_mismatch:%s" % (prefix, ident))
        return None
    return relative_path, digest, resolved.stat().st_size


def _ingested_record(figure: Mapping[str, Any], task_dir: Optional[Path | str],
                     blockers: List[str]) -> Optional[Tuple[Path, Dict[str, Any], str, Path]]:
    asset_id = str(figure.get("asset_id") or "").strip()
    if not asset_id:
        return None
    ident = str(figure.get("id") or "figure")
    if task_dir is None:
        blockers.append("figure_asset_no_task_dir:%s" % ident)
        return None
    root = Path(task_dir).resolve()
    try:
        record = _assets.get_asset(root, asset_id)
    except _assets.AssetError:
        blockers.append("figure_asset_manifest_invalid:%s" % ident)
        return None
    if record is None:
        blockers.append("figure_asset_id_unknown:%s:%s" % (ident, asset_id))
        return None
    declared_asset = str(figure.get("asset") or "").strip()
    if declared_asset and declared_asset != str(record.get("asset") or ""):
        blockers.append("figure_asset_manifest_mismatch:%s" % ident)
        return None
    declared_sha = str(figure.get("sha256") or "").strip().lower()
    if declared_sha and declared_sha != str(record.get("sha256") or "").strip().lower():
        blockers.append("figure_asset_hash_mismatch:%s" % ident)
        return None
    return root, record, ident, root


def _asset_provenance(record: Mapping[str, Any]) -> Dict[str, Any]:
    provenance = record.get("provenance")
    return dict(provenance) if isinstance(provenance, Mapping) else {}


def _include_graphics(figure: Mapping[str, Any], relative: str) -> str:
    opts: List[str] = []
    if figure.get("width"):
        opts.append("width=%s" % str(figure.get("width")))
    else:
        opts.append("width=0.88\\linewidth")
    if figure.get("height"):
        opts.append("height=%s" % str(figure.get("height")))
    option_text = ("[%s]" % ",".join(opts)) if opts else ""
    return "\\includegraphics%s{\\detokenize{%s}}" % (option_text, relative)


def _render_image(figure: Mapping[str, Any], task_dir: Optional[Path | str],
                  blockers: List[str], records: List[Dict[str, Any]]) -> Optional[str]:
    ident = str(figure.get("id") or "figure")
    if str(figure.get("asset_id") or "").strip():
        resolved = _ingested_record(figure, task_dir, blockers)
        if resolved is None:
            return None
        root, record, ident, _ = resolved
        media_type = str(record.get("media_type") or "image").lower()
        if media_type != "image":
            blockers.append("figure_asset_media_mismatch:%s:%s" % (ident, media_type))
            return None
        checked = _roundtrip_asset_file(
            root, str(record.get("asset") or ""),
            str(record.get("sha256") or "").strip().lower(),
            blockers, "figure_asset", ident)
        if checked is None:
            return None
        relative, digest, size = checked
        records.append({"id": ident, "kind": "image", "asset": relative,
                        "sha256": digest, "bytes": size,
                        "asset_id": str(record.get("id") or ""),
                        "media_type": "image", "synthetic": False,
                        "recorded_kind": str(record.get("kind") or "image"),
                        "width": record.get("width"),
                        "height": record.get("height"),
                        "provenance": _asset_provenance(record)})
        return _include_graphics(figure, relative)
    relative = _resolve_asset(figure, task_dir, blockers, records)
    if relative is None:
        return None
    return _include_graphics(figure, relative)


def _render_video(figure: Mapping[str, Any], task_dir: Optional[Path | str],
                  blockers: List[str], records: List[Dict[str, Any]]) -> Optional[str]:
    ident = str(figure.get("id") or "figure")
    root: Optional[Path] = None
    record: Optional[Dict[str, Any]] = None
    if str(figure.get("asset_id") or "").strip():
        resolved = _ingested_record(figure, task_dir, blockers)
        if resolved is None:
            return None
        root, record, ident, _ = resolved
        if str(record.get("media_type") or "").lower() != "video":
            blockers.append("figure_asset_media_mismatch:%s:%s"
                            % (ident, str(record.get("media_type") or "unknown")))
            return None
        checked_video = _roundtrip_asset_file(
            root, str(record.get("asset") or ""),
            str(record.get("sha256") or "").strip().lower(),
            blockers, "figure_asset", ident)
        if checked_video is None:
            return None
        poster_raw = str(figure.get("poster") or record.get("poster") or "").strip()
        if not poster_raw:
            blockers.append("figure_video_no_poster:%s" % ident)
            return None
        expected_poster = str(
            figure.get("poster_sha256") or record.get("poster_sha256") or ""
        ).strip().lower()
        checked_poster = _roundtrip_asset_file(
            root, poster_raw, expected_poster, blockers, "figure_video_poster", ident)
        if checked_poster is None:
            return None
        poster_relative, poster_digest, poster_bytes = checked_poster
        if Path(poster_relative).suffix.lower() not in POSTER_EXTENSIONS:
            blockers.append("figure_video_poster_unsupported:%s" % ident)
            return None
        records.append({
            "id": ident, "kind": "video", "asset": checked_video[0],
            "sha256": checked_video[1], "bytes": checked_video[2],
            "poster": poster_relative, "poster_sha256": poster_digest,
            "poster_bytes": poster_bytes, "asset_id": str(record.get("id") or ""),
            "media_type": "video", "synthetic": False,
            "duration_seconds": record.get("duration_seconds"),
            "frames": record.get("frames"),
            "width": record.get("width"), "height": record.get("height"),
            "provenance": _asset_provenance(record)})
        body = _include_graphics(figure, poster_relative)
        detail = [str(record.get("duration_seconds") or "").strip(),
                  str(record.get("asset") or "")]
        provenance = _asset_provenance(record)
        if provenance.get("source_uri"):
            detail.append(str(provenance.get("source_uri")))
        detail = [part for part in detail if part]
        if detail:
            body += "\n\\par\\smallskip{\\footnotesize %s}" % escape_latex(
                "Recorded video: " + ", ".join(detail))
        return body
    if task_dir is None:
        blockers.append("figure_asset_no_task_dir:%s" % ident)
        return None
    root = Path(task_dir).resolve()
    raw = str(figure.get("asset") or "").strip()
    poster_raw = str(figure.get("poster") or "").strip()
    if not raw:
        blockers.append("figure_asset_missing:%s" % ident)
        return None
    if Path(raw).suffix.lower() not in VIDEO_EXTENSIONS:
        blockers.append("figure_asset_unsupported:%s:%s"
                        % (ident, Path(raw).suffix.lower()))
        return None
    checked_video = _roundtrip_asset_file(
        root, raw, str(figure.get("sha256") or "").strip().lower(),
        blockers, "figure_asset", ident)
    if checked_video is None:
        return None
    if not poster_raw:
        blockers.append("figure_video_no_poster:%s" % ident)
        return None
    if Path(poster_raw).suffix.lower() not in POSTER_EXTENSIONS:
        blockers.append("figure_video_poster_unsupported:%s" % ident)
        return None
    checked_poster = _roundtrip_asset_file(
        root, poster_raw, str(figure.get("poster_sha256") or "").strip().lower(),
        blockers, "figure_video_poster", ident)
    if checked_poster is None:
        return None
    from adverge.retrieval.media_qa import inspect_file
    qa = inspect_file(root / checked_video[0], str(figure.get("mime") or "video/mp4"))
    if not qa.get("ok") or qa.get("status") != "structure_verified":
        blockers.append("figure_video_invalid:%s:%s" % (ident, qa.get("reason") or qa.get("status")))
        return None
    records.append({
        "id": ident, "kind": "video", "asset": checked_video[0],
        "sha256": checked_video[1], "bytes": checked_video[2],
        "poster": checked_poster[0], "poster_sha256": checked_poster[1],
        "poster_bytes": checked_poster[2], "media_type": "video",
        "synthetic": False,
        "duration_seconds": qa.get("duration_seconds"),
        "frames": qa.get("frames"),
        "width": qa.get("width"), "height": qa.get("height"),
        "provenance": {}})
    body = _include_graphics(figure, checked_poster[0])
    body += "\n\\par\\smallskip{\\footnotesize %s}" % escape_latex(
        "Recorded video: " + checked_video[0])
    return body


def render_plot(figure: Mapping[str, Any], *, task_dir: Optional[Path | str] = None,
                blockers: Optional[List[str]] = None,
                records: Optional[List[Dict[str, Any]]] = None) -> str:
    """Render one figure body (or image) without the outer figure float."""
    blockers = blockers if blockers is not None else []
    records = records if records is not None else []
    kind = figure_kind(figure)
    ident = str(figure.get("id") or "figure")
    if not str(figure.get("kind") or "").strip() and str(figure.get("asset_id") or "").strip():
        resolved_kind = _ingested_record(figure, task_dir, blockers)
        if resolved_kind is None:
            return ""
        kind = ("video" if str(resolved_kind[1].get("media_type") or "").lower() == "video"
                else "image")
    if kind not in SUPPORTED_KINDS:
        blockers.append("unsupported_figure_kind:%s:%s" % (ident, kind))
        return ""
    if kind == "image":
        return _render_image(figure, task_dir, blockers, records) or ""
    if kind == "video":
        return _render_video(figure, task_dir, blockers, records) or ""
    if kind == "render":
        relative = _renders.generate_render(figure, task_dir=task_dir,
                                            blockers=blockers, records=records)
        if relative is None:
            return ""
        return _include_graphics(figure, relative)
    if kind in ("bar", "grouped_bar", "stacked_bar"):
        body = _render_bar(figure, kind, blockers)
    elif kind in ("line", "scatter"):
        body = _render_line_scatter(figure, kind, blockers)
    elif kind == "heatmap":
        body = _render_heatmap(figure, blockers)
    elif kind == "surface":
        body = _render_surface(figure, blockers)
    else:
        body = _render_multi_panel(figure, task_dir, blockers, records)
    if body:
        records.append({"id": ident, "kind": kind,
                        "source": [str(item) for item in (figure.get("source") or [])]})
    return body or ""


def _render_multi_panel(figure: Mapping[str, Any], task_dir: Optional[Path | str],
                        blockers: List[str], records: List[Dict[str, Any]]) -> Optional[str]:
    panels = _rows(figure.get("panels"))
    if not panels:
        blockers.append("empty_figure:%s" % (figure.get("id") or "figure"))
        return None
    rendered: List[str] = []
    for index, panel in enumerate(panels):
        child = dict(panel)
        child.setdefault("id", "%s-p%d" % (figure.get("id") or "figure", index + 1))
        if not child.get("source"):
            child["source"] = list(figure.get("source") or [])
        body = render_plot(child, task_dir=task_dir, blockers=blockers, records=records)
        if not body:
            continue
        caption = str(panel.get("caption") or panel.get("title") or "")
        mark = "(%s)" % chr(ord("a") + index % 26)
        rendered.append("\\begin{minipage}[t]{0.48\\linewidth}\\centering\n%s\n\\par\\smallskip\\footnotesize %s %s\n\\end{minipage}"
                        % (body, _label(mark), _label(caption)))
    if not rendered:
        return None
    rows = ["\\hfill\n".join(rendered[i:i + 2]) for i in range(0, len(rendered), 2)]
    return "\\begin{tabular}{@{}c@{\\hspace{0.02\\linewidth}}c@{}}\n%s\n\\end{tabular}" % " \\\\[2mm]\n".join(rows)


def render_figure(figure: Mapping[str, Any], *,
                  task_dir: Optional[Path | str] = None,
                  blockers: Optional[List[str]] = None,
                  records: Optional[List[Dict[str, Any]]] = None) -> str:
    """Render one figure as a complete LaTeX float, or '' when blocked."""
    blockers = blockers if blockers is not None else []
    records = records if records is not None else []
    ident = str(figure.get("id") or "figure")
    body = render_plot(figure, task_dir=task_dir, blockers=blockers, records=records)
    if not body:
        return ""
    label = str(figure.get("label") or "fig:" + re.sub(r"[^A-Za-z0-9_.:-]+", "-", ident))
    caption = escape_latex(str(figure.get("caption") or "Recorded data figure."))
    return "\n".join(["\\begin{figure}[htbp]", "\\centering", body,
                      "\\caption{%s}" % caption, "\\label{%s}" % label,
                      "\\end{figure}", ""])
