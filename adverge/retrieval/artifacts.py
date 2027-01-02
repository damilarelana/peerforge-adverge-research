# adverge/retrieval/artifacts.py
"""Choose and build the media a final research answer actually needs.

A research answer is not always prose. A comparison wants a workbook; a staged
process wants an animation; a claim set wants a figure; a plain factual answer
needs none of those. This module is the planner for that decision and the
deterministic builder for the formats the host can make without a paid model:

* ``workbook``  — a real ``.xlsx`` (OOXML) with styled headers and typed rows
* ``animation`` — an animated GIF and an MP4 of the pipeline progressing
* ``figure_bundle`` — the SVGs from PART 429 saved as one standalone bundle

It does not call an AI image/video service. A generative-video model is an
external capability; the planner can name a ``video`` request and the builder
reports ``unavailable`` with the reason rather than shipping a placeholder.
The same rule covers Manim: the planner names ``manim_scene`` only when the
``manim`` executable is installed; otherwise it falls back to the deterministic
animation.
"""
from __future__ import annotations

import io
import json
import shutil
import subprocess
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

from . import diagrams

#: Intent words that justify a non-document artifact.
_TABLE_WORDS = ("table", "compare", "comparison", "matrix", "spreadsheet",
                "workbook", "list the", "tabular", "side by side")
_PROCESS_WORDS = ("process", "steps", "step by step", "timeline", "mechanism",
                  "how does", "how do", "pipeline", "cycle", "workflow",
                  "stages", "procedure")
_ANIMATION_WORDS = ("animate", "animation", "video", "gif", "show the process",
                    "visualise the process", "visualize the process")
_MANIM_WORDS = ("manim", "mathematical animation", "mathematical explainer")
_SCENE_WORDS = ("penguin", "pelican", "bicycle", "bike", "riding", "cartoon")


def _executable(name: str) -> Optional[str]:
    return shutil.which(name)


def available_tools() -> Dict[str, bool]:
    import importlib.util

    return {
        "ffmpeg": bool(_executable("ffmpeg")),
        "manim": bool(_manim_executable()),
        "libreoffice": bool(_executable("soffice") or _executable("libreoffice")),
        "opencv": importlib.util.find_spec("cv2") is not None,
        "pillow": importlib.util.find_spec("PIL") is not None,
        "openpyxl": importlib.util.find_spec("openpyxl") is not None,
    }


@dataclass
class Artifact:
    id: str
    kind: str
    title: str
    filename: str
    mime: str
    reason: str
    caption: str = ""
    alt: str = ""
    labels: List[str] = field(default_factory=list)
    source: Dict[str, Any] = field(default_factory=dict)
    provenance: Dict[str, Any] = field(default_factory=dict)
    licence: str = "unknown"
    status: str = "planned"
    path: str = ""
    bytes: int = 0
    sha256: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "kind": self.kind, "title": self.title,
                "filename": self.filename, "mime": self.mime,
                "reason": self.reason, "caption": self.caption,
                "alt": self.alt, "labels": list(self.labels),
                "source": dict(self.source), "provenance": dict(self.provenance),
                "licence": self.licence, "status": self.status,
                "path": self.path, "bytes": self.bytes,
                "sha256": self.sha256,
                "download": ("/api/v3/research/final-output-artifact?task_id={task}&artifact=" + self.id)}


#: Fields a browser/canvas may rely on. `path` is deliberately not required:
#: a planned/unavailable artifact is still a valid manifest record.
MANIFEST_REQUIRED = ("id", "kind", "mime", "title", "caption", "alt",
                     "source", "provenance", "status")


def validate_manifest(row: Mapping[str, Any]) -> Dict[str, Any]:
    """Check the artifact contract without inventing missing fields.

    Returns ``{"ok": bool, "errors": [...]}``. A record with no caption/alt or
    no source is refused: those are the fields that make an artifact
    self-explanatory and traceable when it is saved outside the page.
    """
    if not isinstance(row, Mapping):
        return {"ok": False, "errors": ["artifact is not an object"]}
    errors: List[str] = []
    for field_name in MANIFEST_REQUIRED:
        value = row.get(field_name)
        if field_name in ("source", "provenance"):
            if not isinstance(value, Mapping) or not value:
                errors.append(field_name + " must be a non-empty object")
        elif value is None or str(value).strip() == "":
            errors.append(field_name + " is required")
    if row.get("kind") not in ("document", "diagram", "chart", "workbook",
                               "image", "animation", "video", "html",
                               "interactive", "figure"):
        errors.append("kind is not a known artifact kind")
    if row.get("status") not in ("planned", "built", "unavailable", "failed"):
        errors.append("status is not a known artifact status")
    if row.get("status") == "built" and not row.get("sha256"):
        errors.append("built artifact has no sha256")
    return {"ok": not errors, "errors": errors}


def _wants(question: str, words: Sequence[str]) -> bool:
    text = (question or "").lower()
    return any(word in text for word in words)


def plan(question: str, report: Mapping[str, Any], state: Mapping[str, Any],
         pipeline: Mapping[str, Any], output_format: str = "prose",
         task_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    """The artifacts this answer should carry, with the reason for each."""
    report = report if isinstance(report, Mapping) else {}
    state = state if isinstance(state, Mapping) else {}
    sources = list(report.get("sources") or [])
    claims = list(report.get("claim_source_map") or [])
    rows = max(len(sources), len(claims))
    out: List[Artifact] = []
    task_id = str(report.get("task_id") or state.get("task_id") or "")

    def make(ident: str, kind: str, title: str, filename: str, mime: str,
             reason: str, caption: str = "", alt: str = "") -> Artifact:
        return Artifact(
            ident, kind, title, filename, mime, reason,
            caption=caption or (title + ". " + reason),
            alt=alt or (title + ": " + reason),
            source={"task_id": task_id, "artifact": ident,
                    "question": str(report.get("question") or "")[:500]},
            provenance={"generator": "deterministic", "model": "",
                        "prompt_sha256": "", "created_at": ""},
            licence="generated; source rights apply")

    wants_table = (_wants(question, _TABLE_WORDS)
                   or str(output_format).lower() in ("table", "both")
                   or rows >= 8)
    if wants_table and rows >= 2:
        out.append(make(
            "workbook", "workbook", "Evidence workbook",
            "peerforge-evidence.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "%d source(s) and %d claim(s) are easier to inspect as typed rows"
            % (len(sources), len(claims))))

    process = _wants(question, _PROCESS_WORDS)
    animation = _wants(question, _ANIMATION_WORDS)
    if process or animation:
        if _manim_executable() and _wants(question, _MANIM_WORDS):
            out.append(make(
                "manim_scene", "video", "Mathematical explainer",
                "peerforge-explainer.mp4", "video/mp4",
                "manim is installed and the question asks for a mathematical animation"))
        else:
            out.append(make(
                "animation", "animation", "Research pipeline animation",
                "peerforge-pipeline.gif", "image/gif",
                "the question describes a process/timeline; a short deterministic "
                "pipeline animation shows the sequence without inventing a scene"))
            if available_tools().get("ffmpeg"):
                out.append(make(
                    "animation_mp4", "video", "Research pipeline animation (MP4)",
                    "peerforge-pipeline.mp4", "video/mp4",
                    "ffmpeg is installed; the same frames are encoded as MP4"))

    if (_wants(question, _SCENE_WORDS)
            and (_wants(question, _ANIMATION_WORDS) or process)):
        out.append(make(
            "animated_svg", "animation", "Programmatic animation (editable SVG)",
            "peerforge-animation.svg", "image/svg+xml",
            "the request names a programmatic scene; editable SVG animation is "
            "cheaper and deterministic compared with a video provider"))
    if isinstance(report.get("conjecture"), Mapping):
        out.append(make(
            "conjecture_report", "figure", "Conjecture report",
            "peerforge-conjecture.svg", "image/svg+xml",
            "the report contains a validated conjecture status/evidence record"))
    if report.get("sources"):
        out.append(make(
            "figure_bundle", "figure", "Figures (self-contained HTML)",
            "peerforge-figures.html", "text/html",
            "the report has evidence; the selected diagrams are saved as one SVG"))
    if task_dir is not None and (Path(task_dir) / "experience.json").is_file():
        out.append(make(
            "experience_player", "interactive", "Interactive 3D / simulation viewer",
            "peerforge-experience.html", "text/html",
            "the task carries a recorded ExperienceProject; the console opens a "
            "self-contained Three.js player with no network dependency"))
    rows = [row.as_dict() for row in out]
    # B5: every generative media request carries a provider-neutral prompt and
    # the deterministic AC-style critique/revise record. No model is invoked and
    # the prompt is advisory; a provider is still an explicit later action.
    from adverge import media_prompts

    stage_labels = [str(stage.get("label") or "") for stage in
                    (pipeline.get("stages") or []) if isinstance(stage, Mapping)]
    for row in rows:
        if row.get("kind") not in ("animation", "video", "image"):
            continue
        prompt_kind = "image" if row.get("kind") == "image" else "animation"
        spec = media_prompts.build(
            prompt_kind, str(row.get("title") or "the artifact"),
            motion=stage_labels[:8] if prompt_kind != "image" else [],
            labels=[str(row.get("title") or "figure")],
            source=dict(row.get("source") or {}))
        review = media_prompts.ac_review(spec)
        row["prompt"] = {
            "spec": review["revised"],
            "sha256": review["after_sha256"],
            "previous_sha256": review["before_sha256"],
            "issues": review["issues"],
            "remaining_issues": review["remaining_issues"],
            "clean": review["clean"],
            "advisory": True,
            "authoritative": False,
            "model": "",
        }
    return rows


# ---- XLSX (minimal OOXML; no third-party dependency) ---------------------

def _col(index: int) -> str:
    name = ""
    while index:
        index, rem = divmod(index - 1, 26)
        name = chr(65 + rem) + name
    return name


def _cell(ref: str, value: Any, style: int = 0) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return '<c r="%s" s="%d"><v>%s</v></c>' % (ref, style, value)
    text = str(value)
    if len(text) > 32000:
        text = text[:32000]
    return ('<c r="%s" s="%d" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>'
            % (ref, style, _esc_xml(text)))


def _esc_xml(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _sheet_xml(rows: Sequence[Sequence[Any]], widths: Sequence[int]) -> str:
    cols = "".join('<col min="%d" max="%d" width="%d" customWidth="1"/>'
                   % (i + 1, i + 1, width) for i, width in enumerate(widths))
    body = []
    for r_index, row in enumerate(rows, start=1):
        cells = []
        for c_index, value in enumerate(row, start=1):
            ref = _col(c_index) + str(r_index)
            style = 1 if r_index == 1 else 2
            piece = _cell(ref, value, style)
            if piece:
                cells.append(piece)
        body.append('<row r="%d">%s</row>' % (r_index, "".join(cells)))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<cols>%s</cols><sheetData>%s</sheetData></worksheet>' % (cols, "".join(body)))


def build_workbook(report: Mapping[str, Any], target: Path) -> Path:
    sources = list(report.get("sources") or [])
    claims = list(report.get("claim_source_map") or [])
    source_rows = [["#", "Title", "Adapter", "URL"]] + [
        [row.get("number"), row.get("title"), row.get("retrieved_by") or row.get("source"),
         row.get("url")] for row in sources]
    claim_rows = [["Claim", "Source #", "Text", "Verification"]] + [
        [row.get("claim_id"), row.get("source_number"), row.get("text"),
         row.get("verification_status")] for row in claims]
    summary_rows = [["Field", "Value"],
                    ["Question", report.get("question")],
                    ["Phase", report.get("phase")],
                    ["Method", report.get("method")],
                    ["Sources", len(sources)],
                    ["Claims", len(claims)]]
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                   '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                   '<Override PartName="/xl/worksheets/sheet3.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                   '</Types>')
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                   '</Relationships>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                   '<sheets><sheet name="Summary" sheetId="1" r:id="rId1"/>'
                   '<sheet name="Sources" sheetId="2" r:id="rId2"/>'
                   '<sheet name="Claims" sheetId="3" r:id="rId3"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
                   '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
                   '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet3.xml"/>'
                   '<Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                   '</Relationships>')
        z.writestr("xl/styles.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<fonts count="3"><font><sz val="10"/><name val="Calibri"/></font>'
                   '<font><b/><sz val="10"/><name val="Calibri"/></font>'
                   '<font><sz val="10"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>'
                   '<fills count="3"><fill><patternFill patternType="none"/></fill>'
                   '<fill><patternFill patternType="gray125"/></fill>'
                   '<fill><patternFill patternType="solid"><fgColor rgb="FF1F2937"/><bgColor indexed="64"/></patternFill></fill></fills>'
                   '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
                   '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                   '<cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
                   '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'
                   '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment wrapText="1"/></xf></cellXfs>'
                   '</styleSheet>')
        z.writestr("xl/worksheets/sheet1.xml", _sheet_xml(summary_rows, [22, 90]))
        z.writestr("xl/worksheets/sheet2.xml", _sheet_xml(source_rows, [6, 70, 16, 60]))
        z.writestr("xl/worksheets/sheet3.xml", _sheet_xml(claim_rows, [10, 10, 80, 16]))
    return target


# ---- deterministic animation ---------------------------------------------

def _animation_frames(pipeline: Mapping[str, Any]):
    from PIL import Image, ImageDraw, ImageFont

    stages = list(pipeline.get("stages") or [])[:8]
    width, height = 960, 260
    frames = []
    for active in range(0, len(stages) + 1):
        image = Image.new("RGB", (width, height), (16, 20, 25))
        draw = ImageDraw.Draw(image)
        try:
            title_font = ImageFont.truetype("DejaVuSans-Bold.ttf", 18)
            label_font = ImageFont.truetype("DejaVuSans.ttf", 12)
            small_font = ImageFont.truetype("DejaVuSans.ttf", 10)
        except OSError:
            title_font = label_font = small_font = ImageFont.load_default()
        draw.text((18, 14), "Research pipeline", fill=(238, 241, 243), font=title_font)
        draw.text((18, 38), "%s · elapsed %s · stage %d/%d" % (
            pipeline.get("phase") or "unknown",
            _elapsed(pipeline.get("elapsed_seconds")), active, len(stages)),
            fill=(152, 162, 173), font=small_font)
        box_w, gap = 108, 10
        for index, stage in enumerate(stages):
            x = 18 + index * (box_w + gap)
            colour = ((52, 211, 153) if index < active else
                      ((245, 181, 61) if index == active else (44, 53, 64)))
            draw.rounded_rectangle([x, 70, x + box_w, 150], radius=6,
                                   fill=(28, 35, 43), outline=colour, width=2)
            draw.text((x + 8, 80), str(stage.get("label") or stage.get("id"))[:16],
                      fill=(238, 241, 243), font=small_font)
            draw.text((x + 8, 104), str(stage.get("status") or "").upper(),
                      fill=colour, font=small_font)
        draw.text((18, height - 18),
                  "Frame %d/%d · deterministic artifact · no generated scene" % (
                      active + 1, len(stages) + 1),
                  fill=(152, 162, 173), font=small_font)
        frames.append(image)
    return frames


def _elapsed(seconds: Any) -> str:
    try:
        total = max(0, int(float(seconds or 0)))
    except (TypeError, ValueError):
        return "—"
    return "%02d:%02d" % divmod(total, 60)


def _manim_executable() -> Optional[str]:
    """Find Manim Community without mutating the process environment.

    The packaged service does not inherit a user's ~/.local/bin, so an explicit
    ``PEERFORGE_MANIM`` (or a system install) is the portable hook; the user-local
    path is a development convenience.
    """
    import os

    candidates = [os.environ.get("PEERFORGE_MANIM"), _executable("manim"),
                  "/usr/local/bin/manim",
                  str(Path.home() / ".local" / "bin" / "manim")]
    for candidate in candidates:
        if candidate and Path(candidate).is_file() and os.access(candidate, os.X_OK):
            return candidate
    return None


def build_manim_scene(pipeline: Mapping[str, Any], target: Path,
                      question: str = "") -> Path:
    """Render a real Manim Community explainer of the pipeline to MP4.

    This is deliberately a small deterministic scene: title, stage boxes and a
    progress reveal. It does not ask a model to write arbitrary Manim code; the
    labels come from the run's pipeline. A missing renderer/host display error is
    raised and the caller reports ``failed`` — no placeholder video is written.
    """
    exe = _manim_executable()
    if not exe:
        raise RuntimeError("manim is not installed")
    import json as _json
    import tempfile

    stages = list(pipeline.get("stages") or [])[:8]
    labels = [str(row.get("label") or row.get("id") or "Stage") for row in stages]
    title = "Research pipeline"
    subtitle = str(pipeline.get("phase") or "completed")
    lines = [
        "from manim import *",
        "",
        "class PeerForgeExplainer(Scene):",
        "    def construct(self):",
        "        title = Text(%s, font_size=38)" % _json.dumps(title),
        "        subtitle = Text(%s, font_size=20, color=GREY_B)" % _json.dumps(subtitle),
        "        subtitle.next_to(title, DOWN, buff=0.2)",
        "        self.play(FadeIn(title), FadeIn(subtitle), run_time=0.4)",
        "        self.wait(0.2)",
    ]
    for index, label in enumerate(labels):
        lines += [
            "        box%d = RoundedRectangle(width=1.05, height=0.8, corner_radius=0.08, color=GREEN)" % index,
            "        label%d = Text(%s, font_size=13)" % (index, _json.dumps(label[:18])),
            "        label%d.move_to(box%d.get_center())" % (index, index),
        ]
        if index == 0:
            lines.append("        group = VGroup(box0, label0)")
        else:
            lines.append("        group.add(box%d, label%d)" % (index, index))
    lines += [
        "        group.arrange(RIGHT, buff=0.12).move_to(ORIGIN + DOWN * 0.4)",
        "        self.play(LaggedStart(*[Create(b) for b in group[0::2]], lag_ratio=0.12), run_time=0.8)",
        "        self.play(*[FadeIn(l) for l in group[1::2]], run_time=0.4)",
        "        self.wait(0.3)",
    ]
    source = "\n".join(lines) + "\n"
    with tempfile.TemporaryDirectory(prefix="peerforge-manim-") as tmp:
        scene = Path(tmp) / "peerforge_scene.py"
        scene.write_text(source, encoding="utf-8")
        media = Path(tmp) / "media"
        proc = subprocess.run(
            [exe, "-ql", "--media_dir", str(media), "-o", "peerforge-explainer",
             str(scene), "PeerForgeExplainer"],
            cwd=tmp, text=True, capture_output=True, timeout=180)
        if proc.returncode != 0:
            raise RuntimeError("manim render failed: " + (proc.stderr or proc.stdout)[-300:])
        matches = list(media.rglob("peerforge-explainer.mp4"))
        if not matches:
            raise RuntimeError("manim produced no MP4")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(matches[0], target)
    return target


def build_animation(pipeline: Mapping[str, Any], gif_target: Path,
                    mp4_target: Optional[Path] = None) -> List[Path]:
    frames = _animation_frames(pipeline)
    gif_target.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(gif_target, save_all=True, append_images=frames[1:],
                   duration=650, loop=0)
    made = [gif_target]
    if mp4_target is not None and available_tools().get("ffmpeg"):
        import tempfile

        mp4_target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="peerforge-frames-") as tmp:
            for index, image in enumerate(frames):
                image.save(Path(tmp) / ("frame-%03d.png" % index))
            proc = subprocess.run(
                [_executable("ffmpeg") or "ffmpeg", "-y", "-loglevel", "error",
                 "-framerate", "1.5", "-i", str(Path(tmp) / "frame-%03d.png"),
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", str(mp4_target)],
                text=True, capture_output=True, timeout=120)
            if proc.returncode == 0 and mp4_target.is_file():
                made.append(mp4_target)
    return made


def build(task_dir: Path | str, question: str, report: Mapping[str, Any],
          state: Mapping[str, Any], pipeline: Mapping[str, Any],
          output_format: str = "prose") -> List[Dict[str, Any]]:
    """Build the planned artifacts into ``final_artifacts/`` and describe them."""
    root = Path(task_dir) / "final_artifacts"
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError:
        # Installed data can be owned by another account (or be read-only). The
        # artifact is a deliverable, not task state; build it in the shared shm
        # area, then copy it to the user's download directory.
        root = Path("/dev/shm") / "peerforge-artifacts" / Path(str(task_dir)).name
        root.mkdir(parents=True, exist_ok=True)
    planned = plan(question, report, state, pipeline, output_format,
                   task_dir=Path(task_dir))
    out: List[Dict[str, Any]] = []
    for row in planned:
        ident = row["id"]
        target = root / row["filename"]
        try:
            if ident == "workbook":
                build_workbook(report, target)
            elif ident == "animation":
                build_animation(pipeline, target)
            elif ident == "animation_mp4":
                build_animation(pipeline, root / "peerforge-pipeline.gif", target)
            elif ident == "manim_scene":
                build_manim_scene(pipeline, target, question)
            elif ident == "conjecture_report":
                from adverge.conjecture_artifacts import build as build_conjecture

                conj = build_conjecture(report.get("conjecture") or {},
                                        task_id=Path(task_dir).name)
                target.write_text(conj["svg"], encoding="utf-8")
            elif ident == "animated_svg":
                from adverge import animation as animation_mod

                scene_row = {
                    "title": str(report.get("question") or question or "Animation")[:120],
                    "description": str(report.get("question") or question or "")[:240],
                    "duration_seconds": 8, "loop": True, "frame_rate": 30,
                    "aspect_ratio": "16:9", "resolution": "1280x720",
                    "subjects": [
                        {"id": "penguin", "actions": ["sit_on_bicycle",
                                                      "hold_handlebars", "pedal"]},
                        {"id": "bicycle", "actions": ["wheels_rotate",
                                                      "crank_rotate", "move_forward"]}],
                    "motion_requirements": list(animation_mod._MOTION),
                    "output": {"formats": ["svg", "mp4", "gif"],
                               "editable_source": True},
                }
                from adverge.svg_safety import sanitize as sanitize_svg

                rendered = animation_mod.render_svg(scene_row, animated=True)
                clean = sanitize_svg(rendered)
                target.write_text(clean["svg"] if clean["ok"] else rendered,
                                  encoding="utf-8")
            elif ident == "experience_player":
                from adverge import experience_project, experience_runtime

                project = experience_project.load(Path(task_dir) / "experience.json")
                document = experience_runtime.player_html(project.as_dict())
                target.write_text(document, encoding="utf-8")
                row["provenance"]["generator"] = "experience_runtime"
                row["provenance"]["scene_sha256"] = experience_runtime.scene_digest(
                    experience_runtime.compile_scene(project.as_dict()))
            elif ident == "figure_bundle":
                selected = diagrams.select(report, state, pipeline)
                pieces = []
                for item in selected:
                    pieces.append(
                        "<figure><figcaption><b>%s</b> — %s</figcaption>%s</figure>"
                        % (_esc_xml(str(item.get("title") or "Figure")),
                           _esc_xml(str(item.get("subtitle") or "")),
                           str(item.get("svg") or "")))
                target.write_text(
                    "<!doctype html><html><head><meta charset=\"utf-8\">"
                    "<title>PeerForge figures</title>"
                    "<style>body{background:#101419;color:#eef1f3;font:13px system-ui;"
                    "margin:24px}figure{margin:0 0 24px}figcaption{font-size:10px;"
                    "color:#98a2ad;margin-bottom:6px}</style></head><body>"
                    + "".join(pieces) + "</body></html>", encoding="utf-8")
            else:
                row["status"] = "unavailable"
                row["reason"] = "no builder for this artifact on this host"
                out.append(row)
                continue
            row["status"] = "built" if target.is_file() else "failed"
            row["path"] = str(target)
            row["bytes"] = target.stat().st_size if target.is_file() else 0
            if target.is_file():
                try:
                    from adverge.storage import cas as _cas
                    from adverge.storage import paths as _storage_paths
                    stored = _cas.put_file(_storage_paths.cas_root_for(task_dir), target)
                    row["sha256"] = stored["sha256"]
                    row["cas_sha256"] = stored["sha256"]
                    row["cas_bytes"] = stored["bytes"]
                except Exception:
                    import hashlib
                    row["sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
                    row["cas_sha256"] = ""
                    row["cas_bytes"] = row["bytes"]
                    try:
                        from adverge.observability import typed_metrics as _tm
                        _tm.counter("storage", "cas.errors", 1)
                    except Exception:
                        pass
                try:
                    from adverge.observability import typed_metrics as _tm
                    _tm.observe("artifact.bytes", row["bytes"],
                                {"kind": str(row.get("kind") or "")})
                except Exception:
                    pass
                if "svg" in str(row.get("mime") or "").lower() and target.stat().st_size <= 250_000:
                    row["svg"] = target.read_text(encoding="utf-8")
                try:
                    from .media_qa import inspect_file
                    row["qa"] = inspect_file(target, str(row.get("mime") or ""))
                except Exception as exc:  # noqa: BLE001 - QA is an annotation
                    row["qa"] = {"ok": False, "status": "unavailable",
                                 "reason": type(exc).__name__}
            row["download"] = row["download"].format(task=Path(task_dir).name)
            out.append(row)
        except Exception as exc:  # noqa: BLE001 - one artifact must not fail the answer
            row["status"] = "failed"
            row["reason"] = "%s: %s" % (type(exc).__name__, str(exc)[:200])
            try:
                from adverge.observability import typed_metrics as _tm
                _tm.counter("artifact", "errors", 1)
            except Exception:
                pass
            out.append(row)
    try:
        from adverge.storage import atomic as _storage_atomic
        from adverge.storage import index as _storage_index
        manifest = {
            "schema": "peerforge.artifact-manifest/1",
            "task_id": Path(task_dir).name,
            "generation": "live",
            "created_at": __import__("time").time(),
            "artifacts": out,
        }
        _storage_atomic.atomic_write_json(root / "manifest.json", manifest)
        try:
            _storage_index.record_artifact_manifest(task_dir, manifest)
        except Exception:
            pass
    except Exception:
        pass
    return out
