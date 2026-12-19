# PART 316 runbook — verify in two minutes

Run everything from the repository root.

## 1. The two specification gates

```bash
python3 design/spec/audits/conformance_v99.py design/spec/adverge_research_creation_plan_v9.9-spec.md
python3 design/spec/audits/spec_lint_v992.py    design/spec/adverge_research_creation_plan_v9.9-spec.md
```

Expected: `{'PASS': 32, 'FAIL': 0, 'WARN': 1, ...}` and `{'PASS': 11, 'FAIL': 0, ...}`.

The single WARN is pre-existing (`prose.version_labels`, 1,312 historical provenance
lines). It is not caused by PART 316 and is not suppressed.

## 2. The Part's own suites — 53 checks

```bash
node design/spec/audits/part316_refimpl/test_rail_tiers.js     # 8
node design/spec/audits/part316_refimpl/test_hub.js            # 8
node design/spec/audits/part316_refimpl/test_render_titles.js  # 3
python3 design/spec/audits/part316_refimpl/test_shelf.py       # 15
python3 design/spec/audits/part316_refimpl/test_api.py         # 10
python3 design/spec/audits/part316_refimpl/test_shell.py       # 9
```

Each prints `"failed": 0` and exits 0. `test_render_titles.js` prints its PASS
lines before the JSON summary, so parse the last object, not the first byte.

## 3. The artifact check (spec bytes == executed bytes)

```bash
python3 workspace/part316/verify_artifact.py
```

Expected: `{"blocks": 28, "matched": 18, "problems": []}`. It extracts all
eighteen modules and tests from the written specification, compares each with the
file on disk, and re-runs the JS suites from the extracted copies.

## 4. The tooltip gate — green

```bash
python3 scripts/gui/audit_tooltips.py gui/frontend
```

Expected: `1 page(s), 21 module(s), 22 control(s), 0 untitled`, exit 0.

History that matters: the same command on the fourteen-panel proof of concept
reported `14 control(s), 15 untitled`. The gate was added red and is now green;
both numbers are recorded in §316.5.2.

## 5. The backend, without a server

```bash
python3 - <<'PY'
import sys, tempfile
sys.path.insert(0, ".")
import adverge.config.loader as loader
loader.load_global_config = lambda *a, **k: {"references": {"dir": tempfile.mkdtemp()}}
from gui.backend import main as backend
print(len([r for r in backend.registered() if "references" in r["path"]]), "reference routes")
print(backend.dispatch("GET", "/api/v3/references/list"))
PY
```

Expected: `8 reference routes` and a 200 with `{"items": [], "stats": ...}`.

## 6. Render it

```bash
cd gui/frontend && python3 -m http.server 8899 --bind 127.0.0.1
# in another shell:
CH=$(ls ~/.cache/ms-playwright/chromium-*/chrome-linux64/chrome | head -1)
"$CH" --headless=new --no-sandbox --disable-gpu --disable-dev-shm-usage \
      --user-data-dir=/tmp/chr-1 --window-size=1440,900 \
      --virtual-time-budget=5000 --screenshot=/tmp/shell.png \
      http://127.0.0.1:8899/index.html
```

Expected: five header links, a rail of two or three links plus counted groups, a
hub whose first line names the next action, one mounted panel per destination, an
inspector, and a status strip. The panels show `error: stream interrupted`
against a bare file server — they subscribe to `/api/v3/*`, which a static server
does not serve. That message is the panels working, not a defect.

Deep links need a root that answers `/observatory/`. Mirror the directory:

```bash
python3 - <<'PY'
import shutil; from pathlib import Path
src = Path("gui/frontend").resolve(); root = Path("/tmp/pfvisual")
(root / "observatory").mkdir(parents=True, exist_ok=True)
for f in src.iterdir():
    if f.suffix in {".js", ".css"} or f.name == "index.html":
        (root / f.name).unlink(missing_ok=True)
        (root / f.name).symlink_to(f)
shutil.copy(src / "index.html", root / "observatory" / "index.html")
PY
cd /tmp/pfvisual && python3 -m http.server 8902 --bind 127.0.0.1
```

`<base href="/">` in the page is what makes this work: without it a deep link
loads no theme and no modules, and every panel renders at once.

## 7. Rebuild the Part after editing anything it embeds

```bash
python3 workspace/part316/build_index.py            # only if index.html changed
python3 workspace/part316/assemble.py --write
cp workspace/part316/spec.pre315.md design/spec/adverge_research_creation_plan_v9.9-spec.md
python3 workspace/part316/splice.py --apply
python3 workspace/part316/verify_artifact.py
```

`assemble.py` reads every embedded file from its real location
(`gui/frontend/…`, `gui/backend/…`, `adverge/…`, `scripts/gui/…`,
`design/spec/audits/part316_refimpl/…`), never from a work copy — a stale copy is
how the spec once embedded a FastAPI router this tree never had.

## 8. End-to-end shelf smoke test (real URLs, no fixtures)

```bash
python3 - <<'PY'
from adverge.references.curated import CuratedStore, render_context_block
s = CuratedStore("/tmp/shelf-demo")
r = s.add_link("https://www.cis.upenn.edu/~cis6280/#resources", tags=["course"])
print(r.id, r.status, r.verdict, r.title)
text, ids = render_context_block(s.context_for(max_chars=4000))
print(ids, len(text))
PY
```

Observed on 2026-10-31:

| URL | verdict | chars |
|---|---|---|
| `https://ml-visualized.com/` | `ok` | 6,264 |
| `https://www.cis.upenn.edu/~cis6280/#resources` | `ok` | 11,670 |
| `https://interlatent.com/blog/interlatent-robotics-hardware-guide` | `empty` | 11 |
| `https://scalingintelligence.stanford.edu/` | `ok` | 3,474 |

The `interlatent` row is the point of the verdict table: HTTP 200, eleven
characters, a JavaScript shell. Without the `empty` verdict that page would have
been stored as a "ready" source and handed to the generator as eleven characters
of navigation text.

## 9. What is NOT done

- The **native shell is configured, not built**: `tauri.conf.json` now declares
  one window and no per-panel URLs, but `native-gui/src-tauri` contains no Rust
  source and no `nav.rs`. The parity contract (§316.7.5) is stated; the build step
  is not written.
- Panels beyond the fourteen that already had modules are rail entries with no
  mount. Selecting one shows the shared empty state. That is deliberate — §316.3.2
  lists all 60; this tree has 14 modules plus `sources`.
- `adverge/pipeline/entry.py` does not exist here, so `references_context()` is
  defined and tested in `adverge/orchestrator.py` but is not yet called from a
  pipeline entry. The call site is stated in §316.8.
- Nothing is committed. The working tree carries the changes listed by
  `git status`, plus `workspace/part316/`.
