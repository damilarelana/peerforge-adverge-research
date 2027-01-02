#!/usr/bin/env python3
"""Build `gui/frontend/index.html` as the five-destination shell.

The fourteen panel sections already in the POC page are preserved byte-for-byte
and moved under the destination that owns them (PART 316 §316.3.2). Nothing is
rewritten, nothing is deleted, and every control in the page gains a `title`
that says what it does and when to use it.

Output contract, checked by `test_shell.py`:

* one `.pf-view` per destination, each carrying `data-destination`
* one hub host and one panel-mount container per destination
* exactly five header destination links
* every `a|button|input|select|textarea` carries `title=`
* every asset the page loads exists on disk

    python3 workspace/part316/build_index.py
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "gui/frontend/index.html"

DESTINATIONS = [
    ("research", "Research", "Start, inspect and steer research runs"),
    ("runs", "Runs", "Live agents, phases, traces and verification"),
    ("library", "Library", "Knowledge, compounding, skills and reports"),
    ("observatory", "Observatory", "Patterns, metrics, integrity and architecture"),
    ("settings", "Settings", "Providers, routing, budgets and appearance"),
]

PANEL_TO_DESTINATION = {
    "observability": "observatory",
    "research": "research",
    "collab": "runs",
    "security-supply-chain": "observatory",
    "distributed": "observatory",
    "dx": "settings",
    "chaos": "observatory",
    "docs": "library",
    "testing": "observatory",
    "deployment": "settings",
    "admission": "runs",
    "scheduled-compaction": "library",
    "integrity": "observatory",
    "architecture": "observatory",
}

# What each panel answers, used as the tooltip on its mount and toggle.
PANEL_HINT = {
    "observability": "Health, throughput and cost for every run. Open when a number looks wrong.",
    "research": "The research loop's phase, queue depth and last verdict.",
    "collab": "Peer sessions and shared branches. Open when another operator is working here.",
    "security-supply-chain": "Dependency and feed risk. Open before shipping generated code.",
    "distributed": "Remote inference workers and their state. Open when a local GPU is short.",
    "dx": "Linters, formatters and editor hooks. Open when generated code will not build.",
    "chaos": "Fault-injection results. Open after an unexplained failure.",
    "docs": "Generated wiki and reports. Open to read what the last run produced.",
    "testing": "Test suites and their last verdicts. Open when verification is red.",
    "deployment": "Packaging and install targets. Open only when you are shipping.",
    "admission": "Which candidates entered the run and why. Open when something was rejected.",
    "scheduled-compaction": "Compaction jobs and their schedule. Open when memory cost climbs.",
    "integrity": "Invariant checks and drift. Open when a result contradicts an earlier one.",
    "architecture": "Module map and dependency direction. Open when planning a change.",
}

SECTION = re.compile(r'(<section id="panel-(?P<id>[a-z0-9-]+)".*?</section>)', re.S)

HEAD = """<!DOCTYPE html>
<!-- /peerforge-adverge-research/gui/frontend/index.html -->
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <!-- Assets resolve from the site root so a deep link (/runs, /observatory)
       loads the same theme and modules as the hub. Without this, any
       destination route renders unstyled and every panel shows at once. -->
  <base href="/">
  <meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'">
  <title>PeerForge Adverge</title>
  <link rel="stylesheet" href="theme.css">
  <link rel="stylesheet" href="density.css">
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <a class="pf-skip" href="#main" title="Skip the navigation and go straight to the active surface">Skip to main content</a>

  <header class="pf-header" aria-label="Destinations and run state">
    <a class="pf-brand" href="/research" title="Research — the destination a new session starts on">PeerForge Adverge</a>
    <nav class="pf-header-nav" aria-label="Primary">
"""

MID = """    </nav>
    <span class="pf-run-indicator" id="pf-run-indicator" aria-live="polite"
          title="Current run state, read from the launcher's own record">idle</span>
    <button type="button" class="pf-command" id="pf-command"
            title="Open the command palette (Ctrl/Cmd+K) to jump to any panel by name">Ctrl K</button>
    <button type="button" class="pf-theme-toggle" id="pf-theme-toggle"
            title="Cycle the theme: dark, light, then follow the operating system">Theme</button>
    <select id="locale-switcher" class="pf-locale" aria-label="Language"
            title="Interface language. Panel content is not translated; only the chrome is.">
      <option value="en">English</option>
      <option value="fr">Français</option>
    </select>
  </header>

  <div class="pf-layout">
    <aside class="pf-rail" aria-label="Panels for the active destination"></aside>

    <main class="pf-main" id="main" tabindex="-1" aria-label="Active surface">
"""

TAIL = """    </main>

    <aside class="pf-inspector" aria-label="Inspector">
      <h2 class="pf-micro">Inspector</h2>
      <p class="pf-row-meta">
        Select a row or a rail link to see what it holds. Actions that need a
        selection live here rather than in a toolbar, so nothing on this page is
        dead until you pick something.
      </p>
    </aside>
  </div>

  <footer class="pf-statusbar" aria-label="Run facts">
    <span id="pf-status-run" title="Run state from the launcher record, not a liveness probe">run: idle</span>
    <span id="pf-status-task" title="Which recorded workspace the surfaces read">workspace: none</span>
    <span id="pf-status-providers" title="Providers with a key present, out of those configured">providers: unknown</span>
    <span id="pf-status-destination" title="The destination you are on; g then r/n/l/o/s switches it">destination: research</span>
  </footer>

  <script src="nav.js"></script>
  <script src="rail-tiers.js"></script>
  <script src="hub.js"></script>
  <script src="shell.js"></script>
  <script src="sources-workspace.js"></script>
  <script src="panels.js"></script>
  <script src="app.js"></script>
  <script src="i18n.js"></script>
  <script src="boot.js"></script>
</body>
</html>
"""

TOGGLE = re.compile(r'<button type="button" data-role="toggle" aria-label="([^"]+)">')


def title_toggles(markup: str, panel_id: str) -> str:
    hint = PANEL_HINT.get(panel_id, "Open this panel.")

    def add(match: re.Match[str]) -> str:
        label = match.group(1)
        return ('<button type="button" data-role="toggle" aria-label="%s" '
                'title="%s — %s">' % (label, label, hint))

    return TOGGLE.sub(add, markup)


def add_mount_attr(markup: str, panel_id: str) -> str:
    """Mark the section as the mount for its panel id.

    `Shell.mountsIn` reads `[data-panel]`; without this attribute the section is
    in the DOM but unreachable from the rail, and the destination renders its
    empty state while fourteen panels sit hidden in the page.
    """
    return markup.replace('<section id="panel-%s"' % panel_id,
                          '<section id="panel-%s" data-panel="%s"' % (panel_id, panel_id),
                          1)


def main() -> int:
    old = PAGE.read_text(encoding="utf-8")
    sections = SECTION.findall(old)
    if len(sections) != 14:
        raise SystemExit("expected 14 panel sections, found %d" % len(sections))
    by_destination: dict[str, list[str]] = {key: [] for key, _, _ in DESTINATIONS}
    for block, panel_id in sections:
        destination = PANEL_TO_DESTINATION[panel_id]
        by_destination[destination].append(add_mount_attr(title_toggles(block, panel_id), panel_id))

    parts = [HEAD]
    for key, label, description in DESTINATIONS:
        parts.append('      <a href="/%s" data-destination="%s" title="%s — %s">%s</a>\n'
                     % (key, key, label, description, label))
    parts.append(MID)

    for key, label, description in DESTINATIONS:
        parts.append('      <section class="pf-view" data-destination="%s" aria-label="%s">\n'
                     % (key, label))
        parts.append('        <div id="pf-hub-%s" class="pf-hub-host"></div>\n' % key)
        if key == "research":
            parts.append('        <div id="pf-sources-host" class="pf-sources-host" '
                         'aria-label="Curated sources workspace"></div>\n')
        parts.append('        <div class="pf-mounts" id="pf-mounts-%s">\n' % key)
        if by_destination[key]:
            for block in by_destination[key]:
                parts.append("          " + block.strip() + "\n")
        parts.append("        </div>\n")
        parts.append("      </section>\n")
    parts.append(TAIL)

    page = "".join(parts)
    # Every remaining control without a title: the locale select and the panel
    # containers' own anchors, if any. Fail loudly rather than ship a mute page.
    missing = [m for m in re.findall(r"<(?:a|button|input|select|textarea)\b[^>]*>", page)
               if "title=" not in m]
    if missing:
        raise SystemExit("controls without title:\n" + "\n".join(missing[:10]))

    PAGE.write_text(page, encoding="utf-8")
    print("wrote %s: %d bytes, %d panel mounts"
          % (PAGE, len(page), len(sections)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
