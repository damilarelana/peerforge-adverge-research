#!/usr/bin/env python3
"""Console sweep: drive every surface of a running console and report what broke.

This is the device the PART 358 manual QA used, reduced to something anyone can
run. It exists because two of the things that look like failures are not, and
re-reporting them wastes a debugging session every time:

  * a browser records ``net::ERR_ABORTED`` for the ``*/stream`` request of every
    panel whose EventSource was closed by the disposer. That is the disposer
    working: measured, twelve panel selections leave exactly one established
    connection and closing the tab leaves none.
  * a rail link inside a closed ``<details>`` is not clickable. That is the
    declared-surface design: the disclosure opens it, the filter opens it when it
    matches, and the command palette and a ``#panel`` deep link reach it anyway.

Everything else it reports is a real finding.

    python3 scripts/qa/console_sweep.py                       # against :8593
    python3 scripts/qa/console_sweep.py --port 8833
    python3 scripts/qa/console_sweep.py --port 8833 --serve   # start one first
    python3 scripts/qa/console_sweep.py --http-only           # no browser needed

Exit code 0 when every check passes, 1 when anything real failed, 2 when the
console could not be reached at all.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root (markers), or the installed app root as a fallback."""
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]
from typing import Dict, List, Tuple

ROOT = _repo_root(2)
DESTINATIONS = ("research", "runs", "library", "observatory", "settings")


class Report:
    def __init__(self) -> None:
        self.passed: List[str] = []
        self.failed: List[Tuple[str, str]] = []
        self.skipped: List[str] = []

    def ok(self, name: str, detail: str = "") -> None:
        self.passed.append(name if not detail else "%s (%s)" % (name, detail))

    def bad(self, name: str, detail: str = "") -> None:
        self.failed.append((name, detail))

    def skip(self, name: str) -> None:
        self.skipped.append(name)

    def summary(self) -> str:
        return "pass %d · fail %d · skipped %d" % (
            len(self.passed), len(self.failed), len(self.skipped))


def classify_failure(url: str, error: str) -> str:
    """What a failed request means: ``"expected"`` or ``"real"``.

    Kept pure and separate so the classification can be tested without a browser.
    A closed EventSource is reported by Chromium as ``net::ERR_ABORTED`` on the
    stream URL; that is the disposer closing a superseded stream and nothing else
    is allowed to earn the exemption.
    """
    if "/stream" in url and "ERR_ABORTED" in error:
        return "expected"
    return "real"


def get_json(base: str, path: str, timeout: float = 10.0) -> Tuple[int, object]:
    request = urllib.request.Request(base + path, headers={"accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as reply:
            return reply.status, json.loads(reply.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read().decode("utf-8"))
        except ValueError:
            return exc.code, None


# ─────────────────────────────────────────────────────────────── HTTP layer


def sweep_http(base: str, report: Report) -> None:
    status, body = get_json(base, "/api/v3/identity")
    if status != 200 or not isinstance(body, dict):
        report.bad("identity route", "status %s" % status)
    else:
        payload = body.get("payload", body)
        build = payload.get("build") or {}
        report.ok("identity route", "commit %s on :%s" % (build.get("commit"), payload.get("port")))
        if not (Path(build.get("frontend") or "/") / "vitals.js").is_file():
            report.bad("this console serves the current interface",
                       "no vitals.js in %s — an older build" % build.get("frontend"))

    status, body = get_json(base, "/api/v3/vitals")
    if status != 200:
        report.bad("vitals route", "status %s" % status)
    else:
        payload = body.get("payload", body)
        cells = payload.get("destinations") or {}
        missing = [d for d in DESTINATIONS if not cells.get(d)]
        if missing:
            report.bad("vitals covers every destination", str(missing))
        else:
            report.ok("vitals covers every destination", "%d cells for research" % len(cells["research"]))
        if not payload.get("as_of"):
            report.bad("vitals names when it was read", "no as_of")
        else:
            report.ok("vitals names when it was read")
        for dest, rows in cells.items():
            incomplete = [c for c in rows
                          if not c.get("label") or not c.get("text") or not c.get("tone")]
            if incomplete:
                report.bad("vitals cells complete for %s" % dest, str(incomplete[:2]))
            else:
                report.ok("vitals cells complete for %s" % dest)

    status, body = get_json(base, "/api/v3/trace/timeline")
    if status != 200:
        report.bad("trace route", "status %s" % status)
    else:
        payload = body.get("payload", body)
        report.ok("trace route", "state %s" % payload.get("state"))
        if not isinstance(payload.get("skipped"), int):
            report.bad("trace names skipped lines", "skipped is %r" % payload.get("skipped"))
        ladder = payload.get("ladder") or {}
        if ladder and len(ladder.get("rungs") or []) != 5:
            report.bad("evidence ladder has five rungs", str(len(ladder.get("rungs") or [])))
        elif ladder:
            report.ok("evidence ladder has five rungs")

    # A wrong verb is 405 with Allow; an unknown path is a JSON 404.
    request = urllib.request.Request(base + "/api/v3/vitals", data=b"{}", method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=10) as reply:
            report.bad("POST to a read route is refused", "status %s" % reply.status)
    except urllib.error.HTTPError as exc:
        body = json.loads(exc.read() or b"{}")
        if exc.code == 405 and body.get("allow") == ["GET"]:
            report.ok("POST to a read route is refused", "405 allow %s" % body["allow"])
        else:
            report.bad("POST to a read route is refused", "%s %s" % (exc.code, body))
    status, body = get_json(base, "/api/v3/no-such-route")
    if status == 404 and isinstance(body, dict):
        report.ok("unknown API path is a JSON 404")
    else:
        report.bad("unknown API path is a JSON 404", "%s %r" % (status, body))

    # A foreign origin is refused; the console's own origin is not.
    request = urllib.request.Request(base + "/api/v3/vitals",
                                     headers={"Origin": "http://evil.example"})
    try:
        with urllib.request.urlopen(request, timeout=10) as reply:
            report.bad("foreign origin refused on read", "status %s" % reply.status)
    except urllib.error.HTTPError as exc:
        (report.ok if exc.code == 403 else report.bad)(
            "foreign origin refused on read", "status %s" % exc.code)


# ────────────────────────────────────────────────────────────── browser layer


def sweep_browser(base: str, report: Report) -> None:
    try:
        from playwright.sync_api import sync_playwright  # noqa: PLC0415
    except Exception:
        report.skip("browser sweep (playwright is not installed)")
        return

    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page(viewport={"width": 1600, "height": 1000})
        console: List[str] = []
        aborted: List[str] = []
        page.on("console", lambda m: console.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: console.append("pageerror: %s" % e))
        page.on("requestfailed",
                lambda r: aborted.append(r.url) if classify_failure(r.url, str(r.failure)) == "real" else None)

        for destination in DESTINATIONS:
            page.goto("%s/%s" % (base, destination), wait_until="networkidle")
            page.wait_for_timeout(900)
            cells = page.eval_on_selector_all("#pf-vitals .pf-vital", "e => e.length")
            hidden = page.eval_on_selector("#pf-vitals", "e => e.hasAttribute('hidden')")
            if cells and not hidden:
                report.ok("%s: vitals band" % destination, "%d cells" % cells)
            else:
                report.bad("%s: vitals band" % destination, "cells %d hidden %s" % (cells, hidden))

            groups = page.eval_on_selector_all(
                ".pf-inspector h3", "els => els.map(e => (e.children[0] || e).textContent)")
            for needed in ("Status", "Health", "Placement", "Feeds in", "Feeds out"):
                if needed not in groups:
                    report.bad("%s: inspector group %s" % (destination, needed), str(groups))
            report.ok("%s: inspector groups" % destination, "|".join(groups))

            # Open one disclosure, then choose the first surface inside it, the way
            # a reader does. A link inside a closed <details> is not clickable by
            # design, so the sweep does not count that as a failure.
            blocks = page.query_selector_all(".pf-rail details")
            for block in blocks:
                if not block.get_attribute("open"):
                    summary = block.query_selector("summary")
                    if summary:
                        summary.click()
                        page.wait_for_timeout(100)
            links = page.eval_on_selector_all(
                ".pf-rail .pf-rail-link", "els => els.map(e => e.dataset.panel)")
            if links:
                panel = links[-1]
                element = page.query_selector('.pf-rail .pf-rail-link[data-panel="%s"]' % panel)
                if element and element.is_visible():
                    element.click()
                    page.wait_for_timeout(500)
                    shown = page.evaluate("""(panel) => {
                        const node = document.querySelector('[data-panel="' + panel + '"]');
                        const empty = document.querySelector('.pf-empty-state');
                        return Boolean(node && !node.closest('.pf-view[hidden]') && !node.hidden) ||
                               Boolean(empty);
                    }""", panel)
                    (report.ok if shown else report.bad)(
                        "%s/%s: reachable from the rail" % (destination, panel))
                else:
                    report.bad("%s/%s: rail link unreachable" % (destination, panel))

        if console:
            report.bad("console is clean", str(console[:3]))
        else:
            report.ok("console is clean")
        if aborted:
            report.bad("no real request failures", str(aborted[:3]))
        else:
            report.ok("no real request failures", "closed streams are exempt")
        browser.close()


# ───────────────────────────────────────────────────────────────────── main


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8593)
    parser.add_argument("--serve", action="store_true",
                        help="start a console on this port before sweeping it")
    parser.add_argument("--http-only", action="store_true", help="skip the browser layer")
    args = parser.parse_args(argv)
    base = "http://%s:%d" % (args.host, args.port)

    server = None
    if args.serve:
        server = subprocess.Popen(
            [sys.executable, "-c",
             "import sys; sys.path.insert(0, %r); import main; main.serve(port=%d)"
             % (str(ROOT / "development" / "code" / "gui" / "backend"), args.port)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(40):
            time.sleep(0.25)
            try:
                with urllib.request.urlopen(base + "/api/v3/identity", timeout=1):
                    break
            except OSError:
                continue

    report = Report()
    try:
        try:
            status, _ = get_json(base, "/api/v3/identity", timeout=3)
        except OSError as exc:
            print("cannot reach %s: %s" % (base, exc), file=sys.stderr)
            return 2
        sweep_http(base, report)
        if not args.http_only:
            sweep_browser(base, report)
    finally:
        if server is not None:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()

    for name in report.passed:
        print("ok   " + name)
    for name, detail in report.failed:
        print("FAIL " + name + (("  " + detail) if detail else ""))
    for name in report.skipped:
        print("skip " + name)
    print(report.summary())
    return 1 if report.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
