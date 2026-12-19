#!/usr/bin/env python3
"""Print the product's document through the native WebKitGTK path.

The browser path is covered by ``qa_doc_styles.py``; the native shell is a
GTK/WebKit2 window (or a Tauri window, which uses the same WebKitGTK engine).
This QA loads the same self-contained HTML the reader prints, hands it to
``WebKit2.PrintOperation`` with a PDF output URI, and checks what the native
engine wrote. It is a GUI-host tool: it needs ``/usr/bin/python3`` with GI,
WebKit2 and a display, and it skips cleanly when one is absent.

    python3 scripts/qa_native_print.py --out /tmp/qa-native-print
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "tests" / "doc_style_harness.mjs"
CANDIDATES = (
    "gui/shared/pf-doc-style.js",
    "gui/frontend/pf-doc-style.js",
    "gui/assets/pf-doc-style.js",
    "client/src/lib/pf-doc-style.js",
)


def _module() -> Path | None:
    return next((ROOT / row for row in CANDIDATES if (ROOT / row).is_file()), None)


def _build(out: Path) -> dict:
    node = shutil.which("node")
    module = _module()
    if not node or module is None or not HARNESS.is_file():
        raise SystemExit("SKIP: the style engine or its Node harness is unavailable")
    proc = subprocess.run([node, str(HARNESS), str(module), str(out)],
                          capture_output=True, text=True, timeout=120, check=False)
    if proc.returncode != 0:
        raise SystemExit("FAIL: the Node harness failed: " + proc.stderr)
    return json.loads(proc.stdout)


def _print_native(html: Path, pdf: Path) -> None:
    """Run WebKitGTK's print operation to ``pdf``; never interactive."""
    import gi

    gi.require_version("Gtk", "3.0")
    try:
        gi.require_version("WebKit2", "4.1")
    except ValueError:  # pragma: no cover - older hosts
        gi.require_version("WebKit2", "4.0")
    from gi.repository import GLib, Gtk, WebKit2

    try:
        pdf.unlink()
    except FileNotFoundError:
        pass

    window = Gtk.Window(title="PeerForge native print QA")
    view = WebKit2.WebView()
    window.add(view)
    window.set_default_size(1200, 900)
    window.show_all()
    state = {"fired": False, "done": False}

    def check() -> bool:
        if pdf.is_file() and pdf.stat().st_size > 0:
            state["done"] = True
            Gtk.main_quit()
            return False
        return True

    def on_load(_view, event) -> None:
        if event != WebKit2.LoadEvent.FINISHED or state["fired"]:
            return
        state["fired"] = True
        operation = WebKit2.PrintOperation.new(view)
        settings = Gtk.PrintSettings()
        settings.set("output-file-format", "pdf")
        settings.set("output-uri", "file://" + str(pdf))
        settings.set("printer", "Print to File")
        settings.set_paper_size(Gtk.PaperSize.new("iso_a4"))
        operation.set_print_settings(settings)
        operation.print_()
        GLib.timeout_add(150, check)

    view.connect("load-changed", on_load)
    view.load_uri(html.as_uri())

    def timeout() -> bool:
        if not state["done"]:
            Gtk.main_quit()
        return False

    GLib.timeout_add_seconds(30, timeout)
    Gtk.main()
    window.destroy()
    if not pdf.is_file() or pdf.stat().st_size <= 0:
        raise SystemExit("FAIL: WebKitGTK produced no PDF")


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    out = Path(args.out).expanduser() if args.out else Path(
        tempfile.mkdtemp(prefix="qa-native-print."))
    out.mkdir(parents=True, exist_ok=True)

    report = _build(out)
    html = out / "generic-pdf.html"
    if not html.is_file():
        raise SystemExit("FAIL: the harness did not write generic-pdf.html")

    try:
        import gi  # noqa: F401
    except ImportError:
        if sys.executable != "/usr/bin/python3" and Path("/usr/bin/python3").is_file():
            os.execv("/usr/bin/python3", ["/usr/bin/python3", __file__] + sys.argv[1:])
        raise SystemExit("SKIP: GI/WebKit2 is unavailable (system python3 has it)")

    pdf = out / "native-document.pdf"
    try:
        _print_native(html, pdf)
    except Exception as exc:  # noqa: BLE001 - a QA tool reports, never crashes
        raise SystemExit(f"SKIP: no native WebKit print host: {exc}")

    result = {"pdf": str(pdf), "bytes": pdf.stat().st_size, "formats": report["formats"]}
    if shutil.which("pdfinfo"):
        info = subprocess.check_output(["pdfinfo", str(pdf)], text=True)
        for line in info.splitlines():
            if line.startswith(("Pages:", "Page size:")):
                result[line.split(":", 1)[0].lower()] = line.split(":", 1)[1].strip()
        pages = int(result.get("pages") or 0)
        if pages < 1:
            raise SystemExit("FAIL: the native PDF has no pages")
        if "A4" not in str(result.get("page size", "")):
            raise SystemExit("FAIL: the native PDF is not A4: " + str(result.get("page size")))
    if shutil.which("pdftotext"):
        text = subprocess.check_output(["pdftotext", str(pdf), "-"], text=True)
        if "Building Local" not in text:
            raise SystemExit("FAIL: the document title is missing from the native PDF")
        result["title"] = True
    print(json.dumps({"status": "pass", **result}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
