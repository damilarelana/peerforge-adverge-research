#!/usr/bin/env bash
# PeerForge Adverge Research — install the local Debian package.
#
# Why this script exists
# ----------------------
# `sudo apt install ./some/path/package.deb` works, but apt prints:
#
#   N: Download is performed unsandboxed as root as file '...deb' couldn't be
#   accessed by user '_apt'. - pkgAcquire::Run (13: Permission denied)
#
# when the .deb sits under a directory `_apt` cannot traverse (a home directory
# under /media with a 700 subdirectory is the common case). Apt falls back to
# root and the install succeeds, but the line reads like a failure.
#
# This script copies the package to a world-readable temporary directory first,
# so `_apt` can read it and apt stays sandboxed. It then installs, enables and
# restarts the namespaced service, and prints the health of the unit.
#
# Usage:
#   ./install.sh                    # newest build/peerforge-adverge_*.deb
#   ./install.sh path/to/pkg.deb
#   ./install.sh --no-build         # never build; fail if no .deb exists
#   ./install.sh --no-restart       # install only; leave the service alone
#
# The script may prompt for sudo. It never pipes a network script into a shell,
# and it does not download anything except packages apt already knows about.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICE="peerforge-adverge-research.service"
URL="http://127.0.0.1:8593"

DEB=""
BUILD=1
RESTART=1

while [ "$#" -gt 0 ]; do
    case "$1" in
        --no-build) BUILD=0 ;;
        --no-restart) RESTART=0 ;;
        -h|--help)
            sed -n '2,26p' "$0" | sed 's/^# \{0,1\}//'
            exit 0
            ;;
        --*)
            echo "install.sh: unknown option $1" >&2
            exit 2
            ;;
        *)
            DEB="$1"
            ;;
    esac
    shift
done

find_deb() {
    ls -1t "$ROOT"/build/peerforge-adverge_*.deb \
        "$ROOT"/releases/work/peerforge-adverge_*.deb \
        "$ROOT"/../../releases/work/peerforge-adverge_*.deb 2>/dev/null | head -n 1 || true
}

if [ -z "$DEB" ]; then
    DEB="$(find_deb)"
fi

if [ -z "$DEB" ] || [ ! -f "$DEB" ]; then
    if [ "$BUILD" -ne 1 ]; then
        echo "install.sh: no .deb found under $ROOT and --no-build was given" >&2
        exit 1
    fi
    echo "install.sh: no .deb yet; building one with scripts/build_deb.sh"
    "$ROOT/scripts/build_deb.sh"
    DEB="$(find_deb)"
fi

if [ -z "$DEB" ] || [ ! -f "$DEB" ]; then
    echo "install.sh: build finished but no .deb was produced" >&2
    exit 1
fi

if ! command -v dpkg-deb >/dev/null 2>&1; then
    echo "install.sh: dpkg-deb is required (install the dpkg package)" >&2
    exit 1
fi

echo "install.sh: package $DEB"

# A world-readable copy in a world-traversable directory. This is the actual
# workaround for the `_apt` warning; doing it here means a user never needs to
# understand the message.
TMP="$(mktemp -d /var/tmp/peerforge-install.XXXXXX 2>/dev/null || mktemp -d /tmp/peerforge-install.XXXXXX)"
cleanup() { rm -rf "$TMP"; }
trap cleanup EXIT INT TERM
chmod 0755 "$TMP"
install -m 0644 "$DEB" "$TMP/peerforge-adverge.deb"
chmod 0644 "$TMP/peerforge-adverge.deb"

if [ "$(id -u)" -eq 0 ]; then
    SUDO=()
else
    if ! command -v sudo >/dev/null 2>&1; then
        echo "install.sh: run as root, or install sudo" >&2
        exit 1
    fi
    SUDO=(sudo)
fi

# apt resolves the package's dependencies and understands a local .deb. If apt
# is not present, fall back to dpkg plus a dependency repair.
if command -v apt-get >/dev/null 2>&1; then
    "${SUDO[@]}" apt-get install -y "$TMP/peerforge-adverge.deb"
elif command -v dpkg >/dev/null 2>&1; then
    echo "install.sh: apt-get not found; using dpkg"
    "${SUDO[@]}" dpkg -i "$TMP/peerforge-adverge.deb" || {
        echo "install.sh: dpkg could not satisfy dependencies; install apt-get and run apt-get install -f" >&2
        exit 1
    }
else
    echo "install.sh: neither apt-get nor dpkg is available" >&2
    exit 1
fi

if ! command -v systemctl >/dev/null 2>&1; then
    echo "install.sh: systemd not present; the package is installed, start it with:"
    echo "  peerforge serve --headless"
    exit 0
fi

"${SUDO[@]}" systemctl daemon-reload || true

if [ "$RESTART" -eq 1 ]; then
    # enable --now starts a stopped unit and leaves a running one alone; the
    # explicit restart then guarantees the new binary is the one serving.
    "${SUDO[@]}" systemctl enable --now "$SERVICE" || true
    "${SUDO[@]}" systemctl restart "$SERVICE" || true
fi

echo
echo "install.sh: installed. Service: $SERVICE"
echo "install.sh: console:    $URL"
echo
systemctl --no-pager --full status "$SERVICE" || true

# The old unit is retired (prerm disables it on upgrade). Say what to do if it
# is still present from an interrupted upgrade, without stopping a unit that
# might belong to a different PeerForge-derived engine.
if systemctl list-unit-files peerforge-adverge.service >/dev/null 2>&1; then
    echo
    echo "install.sh: note: an old unit named peerforge-adverge.service still exists."
    echo "install.sh: if it is this package's previous unit, retire it with:"
    echo "  sudo systemctl disable --now peerforge-adverge.service"
fi
