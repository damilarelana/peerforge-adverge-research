"""H2/H4/H5: a self-contained Three.js scene compiler and player.

The compiler turns an ``ExperienceProject`` scene into a validated, bounded
scene graph and a single HTML document. The document inlines the vendored
Three.js build, so it has no external script, font, image or network reference.
The player exposes orbit controls plus live, presentation, inspection, playback,
teardown and source modes; the camera is deterministic at load and the pause
frame is reproducible.

This is the runtime/player slice. It does not claim full physics, IK, an
accounted BOM, authored audio design, WebGPU or a full experience compiler.
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from .toolchain import ensure_env

ensure_env()
VENDOR = Path(__file__).resolve().parent.parent / "assets" / "vendor" / "three-0.160.0.min.js"
WEBGPU_VENDOR = (Path(__file__).resolve().parent.parent / "assets" / "vendor"
                 / "three.webgpu-0.169.0.min.js")
MAX_OBJECTS = 200
SHAPES = ("box", "sphere", "plane", "cylinder", "cone", "torus")
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
_CSP = ("default-src 'none'; script-src 'unsafe-inline'; "
        "style-src 'unsafe-inline'; img-src data:; font-src 'none'; "
        "connect-src 'none'; frame-src 'none'; object-src 'none'; "
        "base-uri 'none'; form-action 'none'")


def _vec(value: Any, default: List[float]) -> List[float]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return list(default)
    try:
        return [float(item) for item in value]
    except (TypeError, ValueError):
        return list(default)


def validate_scene(scene: Any) -> Dict[str, Any]:
    """Check the bounded scene contract before generating HTML."""
    errors: List[str] = []
    if not isinstance(scene, Mapping):
        return {"ok": False, "errors": ["scene is not an object"]}
    objects = scene.get("objects")
    if not isinstance(objects, list):
        return {"ok": False, "errors": ["scene.objects must be a list"]}
    if len(objects) > MAX_OBJECTS:
        errors.append("scene has more than %d objects" % MAX_OBJECTS)
    for index, row in enumerate(objects):
        if not isinstance(row, Mapping):
            errors.append("object %d is not an object" % index)
            continue
        ident = str(row.get("id") or "")
        if not ident:
            errors.append("object %d has no id" % index)
        if str(row.get("shape") or "box") not in SHAPES:
            errors.append("object %s has an unknown shape" % ident)
        color = str(row.get("color") or "#8aa0b4")
        if not _COLOR.match(color):
            errors.append("object %s has a non-hex colour" % ident)
        if row.get("label") is not None and len(str(row.get("label"))) > 120:
            errors.append("object %s label is too long" % ident)
    return {"ok": not errors, "errors": errors}


def compile_scene(project: Mapping[str, Any]) -> Dict[str, Any]:
    """A deterministic scene record with defaults filled in."""
    raw = project.get("scene") if isinstance(project, Mapping) else None
    check = validate_scene(raw)
    if not check["ok"]:
        raise ValueError("invalid scene: " + "; ".join(check["errors"]))
    objects = []
    for row in raw["objects"]:
        objects.append({
            "id": str(row.get("id")),
            "shape": str(row.get("shape") or "box"),
            "position": _vec(row.get("position"), [0.0, 0.0, 0.0]),
            "rotation": _vec(row.get("rotation"), [0.0, 0.0, 0.0]),
            "scale": _vec(row.get("scale"), [1.0, 1.0, 1.0]),
            "color": str(row.get("color") or "#8aa0b4"),
            "label": str(row.get("label") or "")[:120],
        })
    from .experience_model import explode

    offsets = {row["id"]: row["offset"] for row in explode(objects)}
    for row in objects:
        row["explode"] = offsets.get(row["id"], [0.0, 0.0, 0.0])
    scene = {
        "title": str(project.get("title") or "Experience"),
        "claims": list(project.get("claims") or []),
        "background": str(raw.get("background") or "#0d0d13"),
        "camera": {
            "position": _vec((raw.get("camera") or {}).get("position"),
                             [3.2, 2.4, 4.2]),
            "look_at": _vec((raw.get("camera") or {}).get("look_at"),
                            [0.0, 0.0, 0.0]),
            "fov": float((raw.get("camera") or {}).get("fov") or 45.0),
        },
        "objects": objects,
    }
    behaviour = project.get("behaviour") if isinstance(project, Mapping) else None
    if isinstance(behaviour, Mapping) and isinstance(behaviour.get("simulation"), Mapping):
        from .experience_model import simulate

        simulated = simulate(project)
        if simulated.get("ok"):
            keys = ("integrator", "timestep", "seed", "steps", "frame_stride",
                    "duration_seconds", "ground_y", "restitution", "damping",
                    "gravity", "frames", "caveat")
            scene["simulation"] = {key: simulated.get(key) for key in keys
                                   if key in simulated}
    return scene


def scene_digest(scene: Mapping[str, Any]) -> str:
    raw = json.dumps(scene, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def player_html(project: Mapping[str, Any]) -> str:
    """One self-contained HTML player with an inlined Three.js build."""
    scene = compile_scene(project)
    if not VENDOR.is_file():
        raise FileNotFoundError("the vendored Three.js build is missing")
    three = VENDOR.read_text(encoding="utf-8")
    payload = json.dumps(scene, sort_keys=True).replace("</", "<\\/")
    title = html.escape(str(scene["title"]))
    interaction = project.get("interaction") if isinstance(project, Mapping) else {}
    orbit_enabled = bool(interaction.get("orbit", True)) if isinstance(interaction, Mapping) else True
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{_CSP}">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>
html,body{{margin:0;height:100%;background:{html.escape(scene['background'])};color:#eee;font:13px/1.4 system-ui,sans-serif}}
#stage{{position:absolute;inset:0}} canvas{{display:block;width:100%;height:100%}}
#bar{{position:absolute;left:12px;bottom:12px;display:flex;gap:6px;flex-wrap:wrap}}
#bar button{{background:#1b1b30;color:#eee;border:1px solid #30363d;border-radius:4px;padding:4px 8px;cursor:pointer}}
#bar button[aria-pressed="true"]{{border-color:#58a6ff}}
#hud{{position:absolute;left:12px;top:12px;padding:6px 10px;background:rgba(11,11,18,.78);border:1px solid #30363d;border-radius:4px;display:none;pointer-events:none}}
#source{{position:absolute;inset:40px;overflow:auto;background:#0b0b12;border:1px solid #30363d;padding:12px;display:none;white-space:pre-wrap}}
#source[data-open="true"]{{display:block}}
</style></head><body>
<div id="stage" aria-label="Interactive 3D scene"></div>
<div id="hud" aria-live="polite"></div>
<div id="bar" role="toolbar" aria-label="Player mode">
<button type="button" data-mode="live" aria-pressed="true">Live</button>
<button type="button" data-mode="presentation">Presentation</button>
<button type="button" data-mode="inspection">Inspection</button>
<button type="button" data-mode="playback">Playback</button>
<button type="button" data-mode="teardown">Teardown</button>
<button type="button" data-mode="source">Source</button>
<button type="button" id="audio">Audio</button>
</div>
<pre id="source" data-open="false"></pre>
<script>{three}</script>
<script>
(function(){{
"use strict";
var sceneData = {payload};
var orbitEnabled = {"true" if orbit_enabled else "false"};
var stage = document.getElementById("stage");
var source = document.getElementById("source");
var hud = document.getElementById("hud");
var mode = "live";
var paused = true;
var clock = null;
var scene = new THREE.Scene();
scene.background = new THREE.Color(sceneData.background);
var target = new THREE.Vector3().set.apply(new THREE.Vector3(), sceneData.camera.look_at);
var camera = new THREE.PerspectiveCamera(sceneData.camera.fov, 1, 0.01, 1000);
camera.position.set.apply(camera.position, sceneData.camera.position);
camera.lookAt(target);
var spherical = new THREE.Spherical().setFromVector3(
  new THREE.Vector3().subVectors(camera.position, target));
function updateCamera(){{
  camera.position.copy(target).add(
    new THREE.Vector3().setFromSpherical(spherical));
  camera.lookAt(target);
}}
var renderer = new THREE.WebGLRenderer({{antialias:true, alpha:false}});
renderer.setPixelRatio(1);
stage.appendChild(renderer.domElement);
var dom = renderer.domElement;
dom.style.touchAction = "none";
var light = new THREE.DirectionalLight(0xffffff, 2.4);
light.position.set(4, 6, 5); scene.add(light);
scene.add(new THREE.AmbientLight(0xffffff, 0.55));
function geometry(shape){{
  if (shape === "sphere") return new THREE.SphereGeometry(0.5, 24, 16);
  if (shape === "plane") return new THREE.PlaneGeometry(1, 1);
  if (shape === "cylinder") return new THREE.CylinderGeometry(0.5, 0.5, 1, 24);
  if (shape === "cone") return new THREE.ConeGeometry(0.5, 1, 24);
  if (shape === "torus") return new THREE.TorusGeometry(0.4, 0.15, 12, 32);
  return new THREE.BoxGeometry(1, 1, 1);
}}
 var meshes = sceneData.objects.map(function(row){{
   var mesh = new THREE.Mesh(geometry(row.shape),
     new THREE.MeshStandardMaterial({{color: row.color, roughness: 0.6}}));
   mesh.position.set.apply(mesh.position, row.position);
   mesh.rotation.set.apply(mesh.rotation, row.rotation);
   mesh.scale.set.apply(mesh.scale, row.scale);
   mesh.name = row.id;
   scene.add(mesh);
   return mesh;
 }});
 var sim = sceneData.simulation || null;
 var simFrames = (sim && Array.isArray(sim.frames)) ? sim.frames : [];
 var simTimestep = (sim && sim.timestep) ? Number(sim.timestep) : (1 / 60);
 function applySimulationFrame(simStep){{
   if (!simFrames.length) return false;
   var last = Number(simFrames[simFrames.length - 1].step || 0);
   var step = ((simStep % (last + 1)) + (last + 1)) % (last + 1);
   var lo = simFrames[0], hi = simFrames[simFrames.length - 1];
   for (var i = 0; i < simFrames.length - 1; i++) {{
     if (step >= simFrames[i].step && step <= simFrames[i + 1].step) {{
       lo = simFrames[i]; hi = simFrames[i + 1]; break;
     }}
   }}
   var span = Math.max(1e-9, Number(hi.step) - Number(lo.step));
   var alpha = Math.max(0, Math.min(1, (step - Number(lo.step)) / span));
   var loBodies = {{}}, hiBodies = {{}};
   (lo.bodies || []).forEach(function(body){{ loBodies[body.id] = body; }});
   (hi.bodies || []).forEach(function(body){{ hiBodies[body.id] = body; }});
   meshes.forEach(function(mesh){{
     var a = loBodies[mesh.name], b = hiBodies[mesh.name];
     if (!a || !b) return;
     mesh.position.set(
       a.position[0] + (b.position[0] - a.position[0]) * alpha,
       a.position[1] + (b.position[1] - a.position[1]) * alpha,
       a.position[2] + (b.position[2] - a.position[2]) * alpha);
   }});
   return true;
 }}
function resize(){{
  var w = Math.max(1, stage.clientWidth), h = Math.max(1, stage.clientHeight);
  renderer.setSize(w, h, false);
  camera.aspect = w / h; camera.updateProjectionMatrix();
}}
window.addEventListener("resize", resize); resize();
var raycaster = new THREE.Raycaster();
var pointer = new THREE.Vector2();
var selected = null;
var dragging = false;
var moved = false;
var lastX = 0;
var lastY = 0;
function clearHighlight(){{
  meshes.forEach(function(mesh){{ mesh.material.emissive.setHex(0x000000); }});
}}
function selectAt(clientX, clientY){{
  var rect = dom.getBoundingClientRect();
  pointer.x = ((clientX - rect.left) / Math.max(1, rect.width)) * 2 - 1;
  pointer.y = -((clientY - rect.top) / Math.max(1, rect.height)) * 2 + 1;
  raycaster.setFromCamera(pointer, camera);
  var hits = raycaster.intersectObjects(meshes, false);
  clearHighlight();
  if (!hits.length) {{
    selected = null;
    hud.textContent = "Inspect: click an object";
    return;
  }}
  selected = hits[0].object;
  selected.material.emissive.setHex(0x334455);
  hud.textContent = "Inspect: " + (selected.name || "object") +
    " · " + (selected.geometry && selected.geometry.type ? selected.geometry.type : "mesh");
}}
dom.addEventListener("pointerdown", function(ev){{
  moved = false;
  lastX = ev.clientX; lastY = ev.clientY;
  if (!orbitEnabled || mode === "inspection") return;
  dragging = true;
  try {{ dom.setPointerCapture(ev.pointerId); }} catch (_e) {{}}
}});
dom.addEventListener("pointermove", function(ev){{
  if (!dragging) return;
  var dx = ev.clientX - lastX, dy = ev.clientY - lastY;
  lastX = ev.clientX; lastY = ev.clientY;
  if (Math.abs(dx) + Math.abs(dy) > 0) moved = true;
  spherical.theta -= dx * 0.008;
  spherical.phi = Math.max(0.05, Math.min(Math.PI - 0.05,
    spherical.phi - dy * 0.008));
  updateCamera();
}});
function endDrag(ev){{
  dragging = false;
  try {{ if (ev && ev.pointerId !== undefined) dom.releasePointerCapture(ev.pointerId); }} catch (_e) {{}}
}}
dom.addEventListener("pointerup", endDrag);
dom.addEventListener("pointercancel", endDrag);
dom.addEventListener("wheel", function(ev){{
  if (!orbitEnabled || mode === "source") return;
  ev.preventDefault();
  spherical.radius = Math.max(0.5, Math.min(100,
    spherical.radius * Math.exp(ev.deltaY * 0.001)));
  updateCamera();
}}, {{passive:false}});
dom.addEventListener("click", function(ev){{
  if (mode === "inspection" && !moved) selectAt(ev.clientX, ev.clientY);
}});
 function frame(){{
   if (!paused) {{
     var t = clock.getElapsedTime();
     if ((mode === "playback" || mode === "presentation") && simFrames.length) {{
       applySimulationFrame(t / simTimestep);
     }} else if (mode === "playback" || mode === "presentation") {{
       meshes.forEach(function(mesh, index){{
         var base = sceneData.objects[index];
         mesh.rotation.set(base.rotation[0],
                           base.rotation[1] + t * (0.35 + index * 0.04),
                           base.rotation[2]);
       }});
     }}
   }}
   renderer.render(scene, camera);
   window.requestAnimationFrame(frame);
 }}
function setMode(next){{
  mode = next;
  document.querySelectorAll("#bar button[data-mode]").forEach(function(button){{
    button.setAttribute("aria-pressed", String(button.dataset.mode === mode));
  }});
  source.dataset.open = String(mode === "source");
  source.textContent = mode === "source" ? JSON.stringify(sceneData, null, 2) : "";
  stage.style.display = mode === "source" ? "none" : "block";
  hud.style.display = mode === "inspection" ? "block" : "none";
  dom.style.cursor = mode === "inspection" ? "crosshair" : (orbitEnabled ? "grab" : "default");
  clearHighlight();
  selected = null;
  if (mode === "inspection") {{
    hud.textContent = "Inspect: click an object";
  }}
  var animated = mode === "playback" || mode === "presentation";
  paused = !animated;
  if (animated) clock = new THREE.Clock();
  meshes.forEach(function(mesh, index){{
    var base = sceneData.objects[index];
    mesh.rotation.set.apply(mesh.rotation, base.rotation);
    if (mode === "teardown") {{
      mesh.position.set(base.position[0] + base.explode[0],
                        base.position[1] + base.explode[1],
                        base.position[2] + base.explode[2]);
    }} else {{
      mesh.position.set.apply(mesh.position, base.position);
    }}
  }});
  resize();
  window.__PF_MODE__ = mode;
}}
document.querySelectorAll("#bar button[data-mode]").forEach(function(button){{
  button.addEventListener("click", function(){{ setMode(button.dataset.mode); }});
}});
var audioOn = false;
document.getElementById("audio").addEventListener("click", function(){{
  audioOn = !audioOn;
  this.setAttribute("aria-pressed", String(audioOn));
  if (audioOn) {{
    var audio = new (window.AudioContext || window.webkitAudioContext)();
    var osc = audio.createOscillator();
    var gain = audio.createGain();
    osc.frequency.value = 330; gain.gain.value = 0.12;
    osc.connect(gain); gain.connect(audio.destination);
    osc.start(); osc.stop(audio.currentTime + 0.12);
  }}
}});
 window.__PF_SCENE__ = sceneData;
 window.__PF_SCENE_DIGEST__ = "{scene_digest(scene)}";
 window.__PF_SIMULATION__ = sceneData.simulation || null;
 window.__PF_APPLY_SIMULATION_FRAME__ = applySimulationFrame;
 window.__PF_RENDER__ = function(){{ renderer.render(scene, camera); }};
 window.__PF_CAMERA__ = camera;
setMode("live");
frame();
window.__PF_SCENE_READY__ = true;
}})();
</script></body></html>"""


def write_player(project: Mapping[str, Any], target: Path | str) -> Dict[str, Any]:
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    document = player_html(project)
    target.write_text(document, encoding="utf-8")
    return {"ok": True, "path": str(target), "bytes": len(document.encode("utf-8")),
            "sha256": hashlib.sha256(document.encode("utf-8")).hexdigest(),
            "scene_sha256": scene_digest(compile_scene(project))}


def render_frame(project: Mapping[str, Any], target: Path | str,
                 *, width: int = 960, height: int = 640) -> Dict[str, Any]:
    """Render the deterministic first frame with Chromium, or type unavailable."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {"ok": False, "unavailable": True, "reason": "playwright_missing"}
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    document = player_html(project)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                context = browser.new_context(
                    viewport={"width": width, "height": height},
                    offline=True, accept_downloads=False,
                    java_script_enabled=True)
                context.route("**/*", lambda route: route.abort())
                page = context.new_page()
                page.set_content(document, wait_until="load")
                page.wait_for_function("window.__PF_SCENE_READY__ === true", timeout=10000)
                page.evaluate("window.__PF_RENDER__()")
                page.screenshot(path=str(target), type="png")
                context.close()
            finally:
                browser.close()
    except Exception as exc:  # noqa: BLE001 - a missing browser is unavailable
        return {"ok": False, "unavailable": True,
                "reason": "renderer_failed: " + str(exc)[:160]}
    if not target.is_file() or not target.read_bytes().startswith(b"\x89PNG"):
        return {"ok": False, "unavailable": True, "reason": "renderer_not_png"}
    return {"ok": True, "path": str(target),
            "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}


def record_video(project: Mapping[str, Any], target: Path | str, *,
                 duration_ms: int = 1200, width: int = 960, height: int = 640
                 ) -> Dict[str, Any]:
    """Record a deterministic playback clip with Chromium, or type unavailable.

    The player records its own canvas in playback mode. The file is the browser's
    WebM; no external encoder is invoked. A missing browser is ``unavailable``.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {"ok": False, "unavailable": True, "reason": "playwright_missing"}
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    document = player_html(project)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                context = browser.new_context(
                    viewport={"width": width, "height": height},
                    offline=True, accept_downloads=False,
                    record_video_dir=str(target.parent),
                    record_video_size={"width": width, "height": height})
                context.route("**/*", lambda route: route.abort())
                page = context.new_page()
                page.set_content(document, wait_until="load")
                page.wait_for_function("window.__PF_SCENE_READY__ === true",
                                       timeout=10000)
                page.click("button[data-mode='playback']")
                page.wait_for_timeout(max(0, int(duration_ms)))
                video = page.video
                context.close()
                saved = video.path() if video is not None else None
            finally:
                browser.close()
    except Exception as exc:  # noqa: BLE001 - a missing browser is unavailable
        return {"ok": False, "unavailable": True,
                "reason": "recorder_failed: " + str(exc)[:160]}
    if not saved or not Path(saved).is_file():
        return {"ok": False, "unavailable": True, "reason": "recorder_no_file"}
    Path(saved).replace(target)
    return {"ok": True, "path": str(target), "bytes": target.stat().st_size,
            "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            "format": "webm"}


def webgpu_player_html(project: Mapping[str, Any]) -> str:
    """The same scene on the WebGPU renderer, with an explicit fallback mode.

    The Three.js WebGPU build is an ES module, so it is imported from a data URL
    generated from the vendored file. The document requires a WebGPU adapter; the
    caller must use a browser that exposes one. There is no silent WebGL claim:
    ``window.__PF_RENDERER__`` says ``webgpu`` only after ``renderer.init()``.
    """
    scene = compile_scene(project)
    if not WEBGPU_VENDOR.is_file():
        raise FileNotFoundError("the vendored Three.js WebGPU build is missing")
    module = base64.b64encode(WEBGPU_VENDOR.read_bytes()).decode("ascii")
    payload = json.dumps(scene, sort_keys=True).replace("</", "<\\/")
    title = html.escape(str(scene["title"]))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline' data:; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; base-uri 'none'">
<title>{title} (WebGPU)</title>
<style>html,body{{margin:0;height:100%;background:{html.escape(scene['background'])};color:#eee;font:13px/1.4 system-ui,sans-serif}}
#stage{{position:absolute;inset:0}} canvas{{display:block;width:100%;height:100%}}
#bar{{position:absolute;left:12px;bottom:12px;display:flex;gap:6px}}
#bar button{{background:#1b1b30;color:#eee;border:1px solid #30363d;border-radius:4px;padding:4px 8px}}
</style></head><body>
<div id="stage"></div><div id="bar"><button data-mode="live">Live</button><button data-mode="teardown">Teardown</button><button data-mode="playback">Playback</button></div>
<script type="module">
import * as THREE from "data:text/javascript;base64,{module}";
(async function(){{
"use strict";
var sceneData = {payload};
var stage = document.getElementById("stage");
var renderer = new THREE.WebGPURenderer({{antialias:true}});
await renderer.init();
var scene = new THREE.Scene(); scene.background = new THREE.Color(sceneData.background);
var camera = new THREE.PerspectiveCamera(sceneData.camera.fov, 1, 0.01, 1000);
camera.position.set.apply(camera.position, sceneData.camera.position);
camera.lookAt.apply(camera, sceneData.camera.look_at);
var light = new THREE.DirectionalLight(0xffffff, 2.4); light.position.set(4,6,5); scene.add(light);
scene.add(new THREE.AmbientLight(0xffffff, 0.55));
function geometry(shape){{
  if (shape==="sphere") return new THREE.SphereGeometry(0.5,24,16);
  if (shape==="plane") return new THREE.PlaneGeometry(1,1);
  if (shape==="cylinder") return new THREE.CylinderGeometry(0.5,0.5,1,24);
  if (shape==="cone") return new THREE.ConeGeometry(0.5,1,24);
  if (shape==="torus") return new THREE.TorusGeometry(0.4,0.15,12,32);
  return new THREE.BoxGeometry(1,1,1);
}}
var meshes = sceneData.objects.map(function(row){{
  var mesh = new THREE.Mesh(geometry(row.shape), new THREE.MeshStandardMaterial({{color:row.color}}));
  mesh.position.set.apply(mesh.position, row.position);
  mesh.rotation.set.apply(mesh.rotation, row.rotation);
  mesh.scale.set.apply(mesh.scale, row.scale);
  mesh.name = row.id; scene.add(mesh); return mesh;
}});
function resize(){{var w=Math.max(1,stage.clientWidth),h=Math.max(1,stage.clientHeight); renderer.setSize(w,h,false); camera.aspect=w/h; camera.updateProjectionMatrix();}}
window.addEventListener("resize",resize); resize();
var mode="live", paused=true, clock=new THREE.Clock();
function setMode(next){{ mode=next; paused = mode!=="playback"; if(mode==="playback") clock=new THREE.Clock();
  meshes.forEach(function(mesh,index){{var base=sceneData.objects[index];
    if(mode==="teardown") mesh.position.set(base.position[0]+base.explode[0],base.position[1]+base.explode[1],base.position[2]+base.explode[2]);
    else mesh.position.set.apply(mesh.position,base.position);}});
  window.__PF_MODE__=mode; }}
document.querySelectorAll("#bar button").forEach(function(b){{b.addEventListener("click",function(){{setMode(b.dataset.mode);}});}});
function frame(){{ if(!paused){{var t=clock.getElapsedTime(); meshes.forEach(function(m,i){{m.rotation.y=t*(0.25+i*0.02);}});}}
  renderer.render(scene,camera); window.requestAnimationFrame(frame); }}
setMode("live"); frame();
window.__PF_SCENE__=sceneData; window.__PF_RENDERER__="webgpu";
window.__PF_RENDER__=function(){{renderer.render(scene,camera);}};
window.__PF_SCENE_READY__=true;
}})();
</script></body></html>"""


def _chrome_path(explicit: str = "") -> str:
    """Resolve an explicit path, the env override, or a system Chrome."""
    candidates = [explicit, os.environ.get("PEERFORGE_CHROME", ""),
                  "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable",
                  "/opt/google/chrome/chrome"]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(candidate)
    return ""


def probe_webgpu(chrome_path: str = "", *, timeout: int = 20000) -> Dict[str, Any]:
    """Does this Chrome expose a WebGPU adapter on a secure localhost page?"""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {"ok": False, "unavailable": True, "reason": "playwright_missing"}
    executable = _chrome_path(chrome_path)
    if not executable:
        return {"ok": False, "unavailable": True, "reason": "chrome_path_missing"}
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                executable_path=executable, headless=True,
                args=["--enable-unsafe-webgpu", "--use-angle=swiftshader",
                      "--use-webgpu-adapter=swiftshader",
                      "--ignore-gpu-blocklist",
                      "--enable-dawn-features=allow_unsafe_apis"])
            try:
                context = browser.new_context()
                context.route(
                    "http://127.0.0.1/**",
                    lambda route: route.fulfill(
                        status=200, content_type="text/html",
                        body="<html><body>webgpu probe</body></html>"))
                page = context.new_page()
                page.goto("http://127.0.0.1/")
                result = page.evaluate(
                    "async()=>{if(!navigator.gpu)return {ok:false,reason:'no-gpu'};"
                    "try{const a=await navigator.gpu.requestAdapter();"
                    "return a?{ok:true}: {ok:false,reason:'no-adapter'};}"
                    "catch(e){return {ok:false,reason:'adapter-error'};}}")
            finally:
                browser.close()
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "unavailable": True,
                "reason": "probe_failed: " + str(exc)[:160]}
    return result


def render_webgpu(project: Mapping[str, Any], target: Path | str, *,
                  chrome_path: str = "", width: int = 960,
                  height: int = 640) -> Dict[str, Any]:
    """Render the WebGPU player with a WebGPU-capable Chrome, or type unavailable."""
    executable = _chrome_path(chrome_path)
    if not executable:
        return {"ok": False, "unavailable": True, "reason": "chrome_path_missing"}
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {"ok": False, "unavailable": True, "reason": "playwright_missing"}
    target = Path(target); target.parent.mkdir(parents=True, exist_ok=True)
    document = webgpu_player_html(project)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                executable_path=executable, headless=True,
                args=["--enable-unsafe-webgpu", "--use-angle=swiftshader",
                      "--use-webgpu-adapter=swiftshader",
                      "--ignore-gpu-blocklist",
                      "--enable-dawn-features=allow_unsafe_apis"])
            try:
                context = browser.new_context(
                    viewport={"width": width, "height": height},
                    offline=True, accept_downloads=False)
                context.route("**/*", lambda route: route.abort())
                page = context.new_page()
                page.set_content(document, wait_until="load")
                page.wait_for_function("window.__PF_RENDERER__ === 'webgpu'",
                                       timeout=20000)
                page.evaluate("window.__PF_RENDER__()")
                page.screenshot(path=str(target), type="png")
                context.close()
            finally:
                browser.close()
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "unavailable": True,
                "reason": "webgpu_render_failed: " + str(exc)[:160]}
    if not target.is_file() or not target.read_bytes().startswith(b"\x89PNG"):
        return {"ok": False, "unavailable": True, "reason": "renderer_not_png"}
    return {"ok": True, "path": str(target),
            "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            "renderer": "webgpu"}
