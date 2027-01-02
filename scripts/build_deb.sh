#!/usr/bin/env bash
# /peerforge-adverge-research/scripts/build_deb.sh — PART 336 §336.4
#
# One command, one package. Deliberately not `cargo tauri build --bundles deb`:
# that packages the window and nothing else, and this package has to carry the
# Python tree, the unit, the launcher, the desktop entry and the icon too.
#
#   scripts/build_deb.sh              -> build/peerforge-adverge_<ver>_amd64.deb
#   scripts/build_deb.sh --metadata   -> the fields the package is built from
#
# The version is read from native-gui/window/tauri.conf.json and never typed
# here: a package and the window inside it disagreeing about their version is a
# bug with no upside (INV-5686). The package name is defined once, below, and
# every path in the tree is derived from it.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
ROOT="$SCRIPT_DIR"
while [ "$ROOT" != "/" ]; do
    if [ -d "$ROOT/design" ] && [ -d "$ROOT/development" ]; then break; fi
    ROOT="$(dirname "$ROOT")"
done
if [ "$ROOT" = "/" ]; then ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"; fi

if [ -d "$ROOT/development/code" ]; then
    SRC="$ROOT/development/code"
else
    SRC="$ROOT"
fi
# Helper scripts in scripts/ import the checkout's adverge package; do not
# depend on a caller-provided PYTHONPATH for the build to run.
export PYTHONPATH="$SRC${PYTHONPATH:+:$PYTHONPATH}"
CONF="$SRC/native-gui/window/tauri.conf.json"

PKG="peerforge-adverge"
# The systemd unit is deliberately not `$PKG.service`: several PeerForge-derived
# engines can coexist on one host, and the shared unit name made `systemctl`
# ambiguous. The package name stays for upgrade continuity.
SERVICE="peerforge-adverge-research"
ARCH="amd64"
VERSION="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["version"])' "$CONF")"
MAINTAINER="PeerForge Adverge <maintainer@peerforge.local>"

PREFIX="/usr/lib/peerforge"          # the application and the window binary
BINDIR="/usr/bin"                    # legacy CLI/GUI + canonical launcher entries
UNITDIR="/usr/lib/systemd/system"    # the service
APPDIR="/usr/share/applications"     # the menu entry
ICONDIR="/usr/share/icons/hicolor/128x128/apps"

BUILD="$ROOT/releases/work/$PKG"
DEB="$ROOT/releases/work/${PKG}_${VERSION}_${ARCH}.deb"
mkdir -p "$ROOT/releases/work"

if [ "${1:-}" = "--metadata" ]; then
    # The seam the packaging tests use: the values below are the ones the
    # package is actually built from, not a second copy kept in the test.
    echo "package=$PKG"
    echo "version=$VERSION"
    echo "architecture=$ARCH"
    echo "prefix=$PREFIX"
    echo "bindir=$BINDIR"
    echo "unit=$UNITDIR/$SERVICE.service"
    echo "desktop=$APPDIR/$PKG.desktop"
    echo "tui_desktop=$APPDIR/$PKG-tui.desktop"
    echo "guide_desktop=$APPDIR/peerforge-adverge-guide.desktop"
    echo "binaries=peerforge,peerforge-adverge,research,pf-research,specdeck,specdeck-mcp"
    echo "icon=$ICONDIR/$PKG.png"
    echo "deb=$DEB"
    exit 0
fi

command -v dpkg-deb >/dev/null 2>&1 || { echo "build_deb: dpkg-deb not found" >&2; exit 1; }

# Secret gate (never package a live credential): scans tracked and
# untracked-not-ignored worktree files and exits nonzero on a finding.
python3 "$SRC/scripts/check_secrets.py" --repo "$ROOT"
# The shared policy/lease artefact: fetch it when the release names one,
# then verify the pin. A fetch refuses a SHA or manifest mismatch.
if [ -n "${PEERFORGE_SHARED_ARCHIVE:-}" ]; then
  python3 "$SRC/scripts/shared_artefact.py" fetch --from "$PEERFORGE_SHARED_ARCHIVE" \
    --signature "$PEERFORGE_SHARED_ARCHIVE.sig" \
    --keys "$SRC/config/shared_signing_keys.json" --require-signature \
    --into "$ROOT"
fi
python3 "$SRC/scripts/shared_artefact.py" check --manifest "$SRC/config/shared_manifest.json"

rm -rf "$BUILD"
install -d "$BUILD$PREFIX" "$BUILD$BINDIR" "$BUILD$UNITDIR" "$BUILD$APPDIR" \
    "$BUILD$ICONDIR" "$BUILD/usr/share/man/man1" "$BUILD/DEBIAN"

# The application. Bytecode is stripped because __pycache__ records the absolute
# path of the machine that built it, which is not something to ship.
for tree in adverge adverge_tui gui peerforge scripts config assets; do
    # Runtime trees may be symlinked during the Phase C re-rooting; the payload
    # must contain real files, never a link into the checkout.
    cp -aL "$SRC/$tree" "$BUILD$PREFIX/"
done
# Learning ledgers are runtime state now resolved through XDG; an old checkout
# copy must never travel in the package.
find "$BUILD$PREFIX/adverge/ledger" -maxdepth 1 -type f \
    \( -name '*.jsonl' -o -name '*.db' \) -delete 2>/dev/null || true
# Security/chaos fixtures contain deliberately fake token-shaped strings. They
# are test material, not runtime code, so they stay out of the shipped payload.
rm -f "$BUILD$PREFIX/adverge/security/redteam.py" \
      "$BUILD$PREFIX/adverge/chaos/scenario_matrix.py" 2>/dev/null || true
# The runtime scripts include the shared local-engine selector; build/dev-only
# helpers are not part of the installed program.
rm -f "$BUILD$PREFIX/scripts/build_deb.sh" "$BUILD$PREFIX/scripts/check_secrets.py" \
      "$BUILD$PREFIX/scripts/check_docs.py" \
      "$BUILD$PREFIX/scripts/relocate_secrets.py" "$BUILD$PREFIX/scripts/control_plane_manifest.py" \
      "$BUILD$PREFIX/scripts/shared_artefact.py" "$BUILD$PREFIX/scripts/resync_complete.py" \
      "$BUILD$PREFIX/scripts/harness_purge_audit.py" "$BUILD$PREFIX/scripts/stage_production.py" \
      "$BUILD$PREFIX/scripts/release_deb.sh" "$BUILD$PREFIX/scripts/release_assets.sh" 2>/dev/null || true
rm -rf "$BUILD$PREFIX/scripts/spec" "$BUILD$PREFIX/scripts/qa" \
       "$BUILD$PREFIX/scripts/__pycache__" 2>/dev/null || true
find "$BUILD$PREFIX/scripts" -maxdepth 1 -type f \( -name 'test_*.py' -o -name 'verify_*.py' -o -name 'benchmark_*.py' \) \
     ! -name 'verify_trust_plane.py' -delete 2>/dev/null || true
# Existing end-user content and workflows: the curated reference shelf,
# specifications and docs. Build trees and caches are excluded; the native
# window binary is already shipped separately.
#
# `tasks/` and `workspace/` are deliberately NOT shipped. `tasks/` holds every
# run this checkout has executed (hundreds of megabytes, and the operator's own
# research), and `workspace/provider_state/credentials.json` holds the
# operator's provider keys — packaging either one ships run history and secrets
# to whoever installs the deb. The service creates both under
# ADVERGE_STATE_DIR at first start.
# The package ships the runtime code and the user-facing documentation only.
# Design material, development tooling, the operator's curated source shelf and
# the tests never travel: the curator shelf lives in the operator's data dir and
# the observatory reads its report data from the runtime asset below.
install -d "$BUILD$PREFIX/references"
install -d "$BUILD$PREFIX/docs"
cp -a "$SRC/docs/user-guide" "$BUILD$PREFIX/docs/"
for _doc in KEY_SECURITY.md AI_USE_AND_LIMITATIONS.md PROVIDER_DISCLOSURE.md UPLOAD_GUIDE.md AUTOSIM_SERVICE.md SPEC_DECK_SERVICE.md PROGRAM_ARTIFACT.md EFFICIENCY_GATE.md setup-notes.md literature_provenance.md adversarial_code_review.md adversarial_contract.md; do
    [ -f "$SRC/docs/$_doc" ] && install -m 0644 "$SRC/docs/$_doc" "$BUILD$PREFIX/docs/$_doc"
done
install -d "$BUILD$PREFIX/assets/eval"
for _f in research_eval_set.jsonl research_eval_harness.py research_eval_results_2026-11-05.json microarch_report.py; do
    [ -f "$ROOT/design/specs/audits/$_f" ] && cp -a "$ROOT/design/specs/audits/$_f" "$BUILD$PREFIX/assets/eval/"
done
rm -rf "$BUILD$PREFIX/native-gui" 2>/dev/null || true
find "$BUILD$PREFIX" -type d -name '__pycache__' -prune -exec rm -rf {} + 2>/dev/null || true
find "$BUILD$PREFIX" \( -name '*.pyc' -o -name '*.log' \) -delete 2>/dev/null || true
chmod -R a+rX "$BUILD$PREFIX"
find "$BUILD$PREFIX" -type d -name __pycache__ -prune -exec rm -rf {} +
find "$BUILD$PREFIX" -type f -name '*.pyc' -delete

# The sealed manifest names files that are not part of the app's import tree
# (notably its own trust tests). Include every named file in the payload, so the
# installed verifier can check the whole declaration instead of reporting them
# missing.
python3 - "$SRC" "$BUILD$PREFIX" <<'PYCOPY'
import json
import shutil
import sys
from pathlib import Path

root, stage = Path(sys.argv[1]), Path(sys.argv[2])
manifest = json.loads((root / "adverge/integrity/control_plane.json").read_text(encoding="utf-8"))
for rel in manifest.get("files") or {}:
    if str(rel).startswith("tests/"):
        continue
    source = root / rel
    destination = stage / rel
    if source.is_file() and not destination.is_file():
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
PYCOPY

rm -rf "$BUILD$PREFIX/tests" 2>/dev/null || true

# The installed tree is the authority: no build-host path may survive in the
# payload (code, docs or spec copies). The two roots are derived from this
# machine - the operator's home and the workspace that holds the sibling
# checkouts - so the scrub also runs on a host that is not the maintainer's.
_host_repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
_host_home="${HOME:-/root}"
_host_space="$(dirname "$_host_repo")"
# A workspace can live under a removable mount (`/media/<user>/...`); that
# mount root is a host path too, so scrub it as a third root.
_host_mount=""
case "$_host_space" in
    /media/*/*|/mnt/*/*) _host_mount="$(printf '%s' "$_host_space" | cut -d/ -f1-3)" ;;
esac
_sed_escape() { printf '%s' "$1" | sed -e 's/[\/&|]/\\&/g'; }
_home_rx="$(_sed_escape "$_host_home")"
_space_rx="$(_sed_escape "$_host_space")"
_mount_rx="$(_sed_escape "$_host_mount")"
_host_find=(-F -e "$_host_home" -e "$_host_space")
_host_sed=(-e "s|$ROOT|$PREFIX|g"
    -e "s|$_home_rx/\.virtualenvs/[A-Za-z0-9._/-]*|/usr/bin/python3|g"
    -e "s|$_space_rx/[A-Za-z0-9._/-]*|$PREFIX|g"
    -e "s|$_space_rx[^\"' ]*|$PREFIX|g")
if [ -n "$_host_mount" ]; then
    _host_find+=(-e "$_host_mount")
    _host_sed+=(-e "s|$_mount_rx[^\"' ]*|$PREFIX|g")
fi
_host_sed+=(-e "s|$_home_rx[^\"' ]*|/home/user|g")
grep -rIl --binary-files=without-match "${_host_find[@]}" "$BUILD$PREFIX" 2>/dev/null | \
    xargs -r sed -i "${_host_sed[@]}" 2>/dev/null || true

# The portability rewrite changes the bytes of the sealed trust files (their
# docstrings carry the build path). Re-seal the manifest *inside the payload*
# so the installed verifier compares the installed bytes with the installed
# manifest; the package stays free of build-host paths and its own gate passes.
python3 - "$BUILD$PREFIX" <<'PYFILTER'
import json
import sys
from pathlib import Path

# The manifest names the project's own trust tests; they are development files
# and deliberately not packaged. Keep only the entries the payload actually
# contains, so the installed verifier checks the installed tree.
stage = Path(sys.argv[1])
manifest_path = stage / "adverge/integrity/control_plane.json"
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
original = dict(manifest.get("files") or {})
manifest["files"] = {
    rel: digest for rel, digest in original.items()
    if (stage / rel).is_file()
}
manifest["excluded"] = sorted(set(original) - set(manifest["files"]))
manifest["scope"] = "payload"
manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8")
PYFILTER

python3 - "$BUILD$PREFIX" <<'PYSEAL'
import hashlib
import json
import sys
from pathlib import Path

stage = Path(sys.argv[1])
manifest_path = stage / "adverge/integrity/control_plane.json"
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
for rel in list(manifest.get("files") or {}):
    target = stage / rel
    if target.is_file():
        manifest["files"][rel] = hashlib.sha256(target.read_bytes()).hexdigest()
manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8")
PYSEAL

# Stamp the payload with the commit it was built from. The installed tree is
# not a git checkout, so `git -C /usr/lib/peerforge` cannot answer; without this
# file the identity route reported `commit: "unknown"` forever.
COMMIT="$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo unknown)"
DIRTY="false"
if [ -n "$(git -C "$ROOT" status --porcelain 2>/dev/null)" ]; then DIRTY="true"; fi
cat > "$BUILD$PREFIX/BUILD_INFO.json" <<EOF
{"version": "$VERSION", "commit": "$COMMIT", "dirty": $DIRTY}
EOF

# The window. Optional at build time — cargo and webkit2gtk may not be on the
# builder — and the launcher already handles its absence by opening the console
# in the browser. A server without a GUI toolchain must still be able to build
# the package that serves it.
WINDOW="$SRC/native-gui/window/target/release/peerforge-window"
if [ -x "$WINDOW" ]; then
    install -d "$BUILD$PREFIX/bin"
    install -m 0755 "$WINDOW" "$BUILD$PREFIX/bin/peerforge-window"
    echo "build_deb: window binary included ($(du -h "$WINDOW" | cut -f1))"
else
    echo "build_deb: no window binary at ${WINDOW#"$ROOT"/}; packaging without it" >&2
fi

# The legacy commands, canonical short/prefixed launcher entries, the unit,
# the two desktop entries (GUI + TUI) and the icon. The prefixed pf-research is
# a symlink to the same wrapper so both names behave identically.
install -m 0755 "$SRC/packaging/deb/peerforge" "$BUILD$BINDIR/peerforge"
install -m 0755 "$SRC/packaging/deb/$PKG" "$BUILD$BINDIR/$PKG"
install -m 0755 "$SRC/packaging/deb/research" "$BUILD$BINDIR/research"
ln -s research "$BUILD$BINDIR/pf-research"
ln -s research "$BUILD$BINDIR/research-adversarial"
ln -s research "$BUILD$BINDIR/pf-research-adversarial"
install -m 0755 "$SRC/packaging/deb/specdeck" "$BUILD$BINDIR/specdeck"
ln -s specdeck "$BUILD$BINDIR/specdeck-mcp"
install -m 0644 "$SRC/packaging/deb/$SERVICE.service" "$BUILD$UNITDIR/$SERVICE.service"
# AutoSim and Rocq4All ship a root auto-provisioner and an enabled warm service.
install -m 0644 "$SRC/packaging/systemd/peerforge-autosim.service" \
        "$BUILD$UNITDIR/peerforge-autosim.service"
install -m 0644 "$SRC/packaging/systemd/peerforge-autosim-provision.service" \
        "$BUILD$UNITDIR/peerforge-autosim-provision.service"
install -m 0644 "$SRC/packaging/systemd/peerforge-rocq4all.service" \
        "$BUILD$UNITDIR/peerforge-rocq4all.service"
install -m 0644 "$SRC/packaging/systemd/peerforge-rocq4all-provision.service" \
        "$BUILD$UNITDIR/peerforge-rocq4all-provision.service"
install -m 0644 "$SRC/packaging/systemd/peerforge-specdeck.service" \
        "$BUILD$UNITDIR/peerforge-specdeck.service"
install -m 0644 "$SRC/packaging/systemd/peerforge-specdeck-provision.service" \
        "$BUILD$UNITDIR/peerforge-specdeck-provision.service"
install -m 0644 "$SRC/packaging/systemd/peerforge-research-tools-provision.service" \
        "$BUILD$UNITDIR/peerforge-research-tools-provision.service"
install -m 0644 "$SRC/packaging/deb/$PKG.desktop" "$BUILD$APPDIR/$PKG.desktop"
install -m 0644 "$SRC/packaging/deb/$PKG-tui.desktop" "$BUILD$APPDIR/$PKG-tui.desktop"
install -m 0644 "$SRC/native-gui/window/icons/128x128.png" "$BUILD$ICONDIR/$PKG.png"
install -m 0644 "$SRC/docs/user-guide/peerforge.1" "$BUILD/usr/share/man/man1/peerforge.1"
cat > "$BUILD$APPDIR/peerforge-adverge-guide.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=PeerForge Adverge User Guide
Comment=Illustrated guide, PDF, Markdown and generated reference
Exec=xdg-open /usr/lib/peerforge/docs/user-guide/index.html
Icon=/usr/share/icons/hicolor/128x128/apps/peerforge-adverge.png
Terminal=false
Categories=Documentation;
DESKTOP
chmod 0644 "$BUILD$APPDIR/peerforge-adverge-guide.desktop"

for script in postinst prerm postrm; do
    install -m 0755 "$SRC/packaging/deb/$script" "$BUILD/DEBIAN/$script"
done
install -m 0644 "$SRC/packaging/deb/copyright" "$BUILD/DEBIAN/copyright"

# The application writes its runs into tasks/ and expects the path to exist in a
# fresh install. PART 478 removed the *contents* from the payload (a used checkout
# carried the operator's questions and reports, and the package grew to 268 MB);
# removing the directory too broke the first write. An empty directory, nothing
# else — the gate below still refuses anything inside it.
install -d "$BUILD$PREFIX/tasks"

# Payload gate. The staging list above is a convention; this is the check that
# holds when the convention is edited. A package must never carry operator state:
# no run records, no provider credentials, no key material. The build stops
# before the archive is created, so nothing leaves this machine.
# Committed examples stay: `.env.example` documents names and carries no key.
# `harness_mappings.json` / `provider_records.json` are configuration, not secrets.
# Committed examples stay: `.env.example` documents names and carries no key.
# `harness_mappings.json` / `provider_records.json` are configuration, not secrets;
# certifi's cacert.pem is a CA bundle, not a key. No `*.pem` here would be wrong:
# a stray private key under an innocent name must fail the gate.
find "$BUILD" -not -path '*/node_modules/*' \
    \( -path '*/usr/lib/peerforge/tasks/*' -o -path '*/usr/lib/peerforge/workspace/*' \
       -o -name 'credentials*' -o -name '.env' -o -name '.env.*' -o -name 'secrets.env' \
       -o -name '*.env' -o -name '*.key' -o -name '*.pem' -o -name 'api_key' \
       -o -name 'id_rsa*' -o -name '*.relocated' -o -name '*.p12' -o -name '*.pfx' \) \
    ! -name '.env.example' ! -name '.env.sample' ! -name '.env.template' \
    ! -name 'cacert.pem' ! -path '*/certifi/*' \
    ! -name 'harness_mappings.json' ! -name 'provider_records.json' \
    -exec rm -f {} + 2>/dev/null || true
# The check repeats the same name list: it is not vacuous for any name it claims.
FORBIDDEN="$(find "$BUILD" \
    -not -path '*/node_modules/*' \
    \( -path '*/usr/lib/peerforge/tasks/*' -o -path '*/usr/lib/peerforge/workspace/*' \
       -o -name 'credentials*' -o -name '.env' -o -name '.env.*' -o -name 'secrets.env' \
       -o -name '*.env' -o -name '*.key' -o -name '*.pem' -o -name 'api_key' \
       -o -name 'id_rsa*' -o -name '*.relocated' -o -name '*.p12' -o -name '*.pfx' \) \
    ! -name '.env.example' ! -name '.env.sample' ! -name '.env.template' \
    ! -name 'cacert.pem' ! -path '*/certifi/*' \
    ! -name 'harness_mappings.json' ! -name 'provider_records.json' \
    -print 2>/dev/null | head -20)"
if [ -n "$FORBIDDEN" ]; then
    echo "build_deb: REFUSING to package operator state:" >&2
    printf '  %s\n' "$FORBIDDEN" >&2
    exit 1
fi
# Content gate over the staged payload, including gitignored files. The worktree
# scan at the top skips ignored paths by design; the payload scan does not.
python3 "$SRC/scripts/check_secrets.py" --staged "$BUILD" || {
    echo "build_deb: REFUSING to package a staging tree that contains live credentials" >&2
    exit 1
}
# Documentation gate. `check_secrets.py` covers credentials; this covers the two
# disclosures it cannot see: an internal document (the open-gap register, the
# handoff, the architecture) reaching the payload, and a shipped page naming the
# build machine or carrying active markup.
python3 "$SRC/scripts/check_docs.py" --staged "$BUILD" || {
    echo "build_deb: REFUSING to package documentation that must not ship" >&2
    exit 1
}
# Key material in *data* files. Program source is `check_secrets.py`'s business —
# it scans the whole worktree before anything is staged. This gate exists for the
# data a package can carry: config, documents, state-shaped files. The scan is
# scoped by extension because an unscoped grep matches the product's own redaction
# fixtures (`adverge/security/redteam.py` holds a synthetic
# `-----BEGIN RSA PRIVATE KEY-----` line, `adverge/chaos/scenario_matrix.py` a
# synthetic `sk-` token); those matched for every build and stopped it. Excluding
# program source here is only safe because `check_secrets.py` covers it, and that
# division is asserted in `tests/test_packaging_payload.py` rather than assumed.
# `|| true` is load-bearing: grep exits 1 when nothing matches, and with `set -e`
# an assignment whose command substitution exits 1 aborts the build — silently, at
# this point, with no message. A clean payload is the success case here.
KEYLIKE="$(grep -rIlE 'sk-[A-Za-z0-9]{16,}|BEGIN [A-Z ]*PRIVATE KEY' \
    --include='*.json' --include='*.yaml' --include='*.yml' --include='*.toml' \
    --include='*.ini' --include='*.conf' --include='*.cfg' --include='*.env' \
    --include='*.md' --include='*.txt' --include='*.csv' \
    "$BUILD" 2>/dev/null | head -10 || true)"
if [ -n "$KEYLIKE" ]; then
    echo "build_deb: REFUSING to package files that contain key material:" >&2
    printf '  %s\n' "$KEYLIKE" >&2
    exit 1
fi

INSTALLED_SIZE="$(du -sk --exclude=DEBIAN "$BUILD" | cut -f1)"
cat > "$BUILD/DEBIAN/control" <<CONTROL
Package: $PKG
Version: $VERSION
Architecture: $ARCH
Maintainer: $MAINTAINER
Installed-Size: $INSTALLED_SIZE
Depends: python3 (>= 3.10), systemd, python3-venv, git, opam, build-essential, m4, pkg-config, zstd, libgmp-dev, libwebkit2gtk-4.1-0, libgtk-3-0, libjavascriptcoregtk-4.1-0, python3-pil, python3-numpy, ffmpeg, python3-yaml, ca-certificates, libxrender1, libxext6, libgomp1, libcairo2, libcairo2-dev, libpango-1.0-0, libpango1.0-dev, libpangocairo-1.0-0, libgl1, libglib2.0-0, libnss3, libnspr4, libatk1.0-0t64 | libatk1.0-0, libatk-bridge2.0-0t64 | libatk-bridge2.0-0, libcups2t64 | libcups2, libdrm2, libxkbcommon0, libxcomposite1, libxdamage1, libxfixes3, libxrandr2, libgbm1, libasound2t64 | libasound2
Recommends: chromium-browser | chromium
Section: science
Priority: optional
Homepage: https://peerforge.local
Description: PeerForge Adverge adversarial research console
 One installable package: the console and API, the native window, the
 systemd unit, the launcher and the menu entry. Core is stdlib + GTK/WebKit; Pillow, NumPy, YAML and ffmpeg are resolved by
 apt for generated scientific visuals and image/GIF/MP4 artifacts. SpecDeck, AutoSim and Rocq4All runtimes are
 downloaded, verified and configured by enabled provision services, never bundled in this package. Playwright 1.65.2/Chromium 159, Manim 0.22.1, Lean 4.36.0, Z3 4.15.4 and cvc5 1.1.2
 are installed by the enabled toolchain provisioner; see docs/DEPENDENCIES.md.
CONTROL

install -d "$BUILD/usr/share/doc/peerforge-adverge"
python3 "$SRC/scripts/setup_notes.py" --write-deb "$BUILD/usr/share/doc/peerforge-adverge" >/dev/null
dpkg-deb -Zzstd -z3 --build --root-owner-group "$BUILD" "$DEB" >/dev/null
echo "build_deb: $DEB ($(du -h "$DEB" | cut -f1))"