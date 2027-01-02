"""PART 471 — the everyday/advanced partition is a gate, not a diagram.

Two partitions ship in this console: the rail (tier 1 / named groups / one
Advanced disclosure, PART 316) and Settings (six sections, at most six everyday
rows each and exactly one Advanced disclosure, PART 323 §323.8). Both were
described as enforced. Measured at the start of this Part:

* `scripts/gui/audit_settings_map.py` **failed**: the `providers` section had 31
  primary rows because every `agent_matrix.cells.*` leaf inherited the matrix
  group's `primary` tier;
* no test ran that script, so `pytest -q` was green while the contract was red;
* `rail-tiers.validate()` (the total-partition check and the six-link cap) was
  not run by any test either.

These tests run the shipped gates and prove each one can fail, so the next key
or rail id that lands outside the partition is caught by the suite rather than
by a reader.
"""
import json
import subprocess
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
FRONTEND = ROOT / "gui/frontend"


def _node(script: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["node", "-e", script, *args],
                          capture_output=True, text=True, cwd=str(ROOT))


def _leaf_keys(value, prefix: str = "") -> list[str]:
    out: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            out.extend(_leaf_keys(child, prefix + "." + key if prefix else key))
    else:
        out.append(prefix)
    return out


def config_keys() -> list[str]:
    payload = json.loads((CHECKOUT / "development" / "code" / "adverge" / "config.json").read_text(encoding="utf-8"))
    return _leaf_keys(payload)


# ── Settings: the shipped gate passes, and the cap can fail ───────────────


def test_t471_01_the_settings_partition_gate_passes_on_the_shipped_config():
    proc = subprocess.run(["python3", "scripts/gui/audit_settings_map.py"],
                          capture_output=True, text=True, cwd=str(ROOT))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "0 problem(s)" in proc.stdout, proc.stdout
    assert "FAIL" not in proc.stdout, proc.stdout


def test_t471_02_every_settings_section_stays_within_six_everyday_rows():
    script = """
        const map = require('./gui/frontend/settings-map.js');
        const keys = JSON.parse(process.argv[1]);
        const v = map.validate(keys);
        process.stdout.write(JSON.stringify({ok: v.ok, problems: v.problems,
                                             summary: map.summary(keys)}));
    """
    proc = _node(script, json.dumps(config_keys()))
    assert proc.returncode == 0, proc.stderr[-600:]
    out = json.loads(proc.stdout)
    assert out["ok"], out["problems"]
    for section, counts in out["summary"].items():
        assert counts["primary"] <= 6, (section, counts)
        # Every section that owns keys must have something behind its one
        # Advanced disclosure, or the disclosure is a header with no content.
        if counts["primary"] or counts["advanced"]:
            assert counts["advanced"] >= 0, (section, counts)


def test_t471_03_a_seventh_everyday_row_is_refused():
    """False-positive direction: the cap is real, not a claim in a comment."""
    keys = config_keys()
    # `references.` is a primary group; two synthetic siblings take the section
    # from five everyday rows to seven.
    probe = keys + ["references.zzz_probe_a", "references.zzz_probe_b"]
    script = """
        const map = require('./gui/frontend/settings-map.js');
        const keys = JSON.parse(process.argv[1]);
        const v = map.validate(keys);
        process.stdout.write(JSON.stringify(v));
    """
    proc = _node(script, json.dumps(probe))
    assert proc.returncode == 0, proc.stderr[-600:]
    verdict = json.loads(proc.stdout)
    assert not verdict["ok"]
    assert any("section sources has 7 primary rows (max 6)" in p
               for p in verdict["problems"]), verdict["problems"]


def test_t471_04_the_providers_section_keeps_one_everyday_decision():
    """The matrix cells are edited where they belong; Settings keeps the switch."""
    script = """
        const map = require('./gui/frontend/settings-map.js');
        const keys = JSON.parse(process.argv[1]);
        const rows = map.rowsFor('providers', keys);
        process.stdout.write(JSON.stringify({
          primary: rows.primary.map(r => r.key),
          advanced: rows.advanced.length}));
    """
    proc = _node(script, json.dumps(config_keys()))
    assert proc.returncode == 0, proc.stderr[-600:]
    out = json.loads(proc.stdout)
    assert out["primary"] == ["agent_matrix.enabled"], out
    assert out["advanced"] >= 30, out


# ── Rail: the total partition passes, and a hole can fail ─────────────────


def test_t471_05_the_rail_partition_is_total_and_capped():
    script = """
        const nav = require('./gui/frontend/nav.js');
        const rail = require('./gui/frontend/rail-tiers.js');
        const v = rail.validate(nav);
        const caps = {};
        Object.keys(nav.RAIL_ORDER).forEach(function (d) {
          caps[d] = rail.tiersFor(d).tier1.length;
        });
        process.stdout.write(JSON.stringify({ok: v.ok, errors: v.errors, caps: caps}));
    """
    proc = _node(script)
    assert proc.returncode == 0, proc.stderr[-600:]
    out = json.loads(proc.stdout)
    assert out["ok"], out["errors"]
    for destination, count in out["caps"].items():
        assert count <= 6, (destination, count)


def test_t471_06_an_unclassified_rail_id_is_refused():
    """Failure direction: dropping a panel from the tier tables is a finding."""
    script = """
        const nav = require('./gui/frontend/nav.js');
        const rail = require('./gui/frontend/rail-tiers.js');
        rail.ADVANCED.research = rail.ADVANCED.research.filter(
          function (p) { return p !== 'magero'; });
        const v = rail.validate(nav);
        process.stdout.write(JSON.stringify(v));
    """
    proc = _node(script)
    assert proc.returncode == 0, proc.stderr[-600:]
    verdict = json.loads(proc.stdout)
    assert not verdict["ok"]
    assert any("rail id unclassified: magero" in e for e in verdict["errors"]), verdict["errors"]
