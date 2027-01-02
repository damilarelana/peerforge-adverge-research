#!/bin/sh
# PeerForge Adverge — native window build check and one-command build (PART 319 §319.7).
#
# The Tauri window needs two system development packages on Linux. This script is
# the only place that knows their names: it checks them, tells you exactly what to
# install, and builds when they are present. It never runs a package manager
# itself — installing system packages is an operator decision, not a side effect
# of a build script.
#
# Exit codes:
#   0  the window crate built
#   2  a required system package is missing (message says which)
#   3  cargo is missing
#   4  the build failed
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
CRATE="$ROOT/native-gui/window"

need_pkg() {
    if ! command -v pkg-config >/dev/null 2>&1; then
        echo "missing: pkg-config" >&2
        return 1
    fi
    if ! pkg-config --exists "$1"; then
        echo "missing: $1" >&2
        return 1
    fi
    return 0
}

missing=""
need_pkg webkit2gtk-4.1 || missing="$missing libwebkit2gtk-4.1-dev"
need_pkg gtk+-3.0 || missing="$missing libgtk-3-dev"

if [ -n "$missing" ]; then
    cat >&2 <<EOF
The native window is source-complete but cannot be compiled on this host.

Missing development packages:$missing

Install them (Debian/Ubuntu):
    sudo apt-get install -y libwebkit2gtk-4.1-dev libgtk-3-dev build-essential

Then:
    sh scripts/native_deps.sh

The parity core does NOT need these packages: it is dependency-free and builds
offline. Without a window toolchain, use the stdlib native shell instead:
    python3 native-gui/native_shell.py --plan      # layout, no display needed
    python3 native-gui/native_shell.py             # window, needs DISPLAY
EOF
    exit 2
fi

if ! command -v cargo >/dev/null 2>&1; then
    echo "missing: cargo (install Rust: https://rustup.rs)" >&2
    exit 3
fi

echo "system packages present; building $CRATE"
if ! (cd "$CRATE" && cargo build --release); then
    echo "build failed" >&2
    exit 4
fi
echo "built: $CRATE/target/release/peerforge-window"
