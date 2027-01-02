# adverge/svg_safety.py
"""SVG sanitization for stored/generated animation source (G10).

SVG is XML, not a harmless image: scripts, event handlers, foreignObject and
external references can execute or phone home. This module removes those while
preserving ordinary shapes, text and SMIL animation elements.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, List

SVG_NS = "http://www.w3.org/2000/svg"
FORBIDDEN_TAGS = {"script", "foreignObject"}
# attributes that can execute or load external content
FORBIDDEN_ATTR_PREFIXES = ("on",)
FORBIDDEN_ATTRS = {"href", "xlink:href", "src", "formaction", "action"}
URL_ATTRS = {"href", "xlink:href", "src", "poster", "style"}


def _tag(node: ET.Element) -> str:
    return str(node.tag).rsplit("}", 1)[-1]


def _bad_url(value: str) -> bool:
    text = str(value or "").strip().lower()
    if text.startswith("javascript:") or text.startswith("vbscript:"):
        return True
    if text.startswith("http://") or text.startswith("https://"):
        return True
    if text.startswith("data:text/html") or text.startswith("data:image/svg"):
        return True
    return False


def sanitize(svg: str) -> Dict[str, Any]:
    """Return {ok, svg, findings}; malformed XML is refused, not repaired blindly."""
    if not str(svg or "").strip():
        return {"ok": False, "svg": "", "findings": ["empty"]}
    try:
        root = ET.fromstring(svg)
    except ET.ParseError:
        return {"ok": False, "svg": "", "findings": ["malformed_xml"]}
    findings: List[str] = []

    def walk(node: ET.Element, parent: ET.Element | None) -> None:
        tag = _tag(node)
        if tag in FORBIDDEN_TAGS:
            findings.append("removed_tag:" + tag)
            if parent is not None:
                parent.remove(node)
            return
        for attr in list(node.attrib):
            local = attr.rsplit("}", 1)[-1]
            value = str(node.attrib.get(attr) or "")
            if local.lower().startswith("on") or local in FORBIDDEN_ATTRS:
                findings.append("removed_attr:" + local)
                del node.attrib[attr]
            elif local in URL_ATTRS and _bad_url(value):
                findings.append("removed_url:" + local)
                del node.attrib[attr]
        for child in list(node):
            walk(child, node)

    walk(root, None)
    # Preserve the SVG default namespace; an ns0: prefix still works but makes
    # saved/opened source ugly and breaks simple string consumers.
    try:
        ET.register_namespace("", SVG_NS)
    except ValueError:
        pass
    out = ET.tostring(root, encoding="unicode")
    return {"ok": True, "svg": out, "findings": findings}


def scan(svg: str) -> Dict[str, Any]:
    result = sanitize(svg)
    return {"ok": bool(result["ok"]), "findings": result.get("findings") or [],
            "clean": bool(result["ok"]) and not result.get("findings")}
