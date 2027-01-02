#!/usr/bin/env bash
# Real dpkg install + purge in a disposable --root, without root privileges and
# without touching the host. Proves the image-install branch (DPKG_ROOT) creates
# state/secrets below the requested root and skips host users/systemd.
set -euo pipefail

if [ "${PF_IN_USERNS:-0}" != "1" ]; then
    exec unshare -r env PF_IN_USERNS=1 "$0" "$@"
fi

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
if [ -f "$ROOT_DIR/VERSION" ] && [ -d "$ROOT_DIR/design" ]; then
    CHECKOUT="$ROOT_DIR"
else
    CHECKOUT="$(cd "$ROOT_DIR/../.." && pwd)"
fi
DEB="${1:-$(ls "$CHECKOUT"/releases/work/peerforge-adverge_*.deb "$CHECKOUT"/releases/v*/*.deb "$ROOT_DIR"/dist/*.deb 2>/dev/null | sort -V | tail -1 || true)}"
[ -n "$DEB" ] && [ -f "$DEB" ] || { echo "ERROR: no .deb to test" >&2; exit 2; }
NAME=peerforge-adverge
TMP="$(mktemp -d "${TMPDIR:-/tmp}/pf-research-dpkg-root.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/etc" "$TMP/var/lib"
printf 'root:x:0:0:root:/root:/bin/sh\n' > "$TMP/etc/passwd"
printf 'root:x:0:\n' > "$TMP/etc/group"

HOST_SECRETS=/etc/peerforge/secrets.env
if [ -e "$HOST_SECRETS" ]; then BEFORE="$(stat -c '%Y %s %a' "$HOST_SECRETS")"; else BEFORE=absent; fi

DPKG=(dpkg --root="$TMP" --force-depends --force-script-chrootless)

echo "== dpkg -i --root (real install, disposable)"
"${DPKG[@]}" -i "$DEB" >"$TMP/install.log" 2>&1 || {
    echo "INSTALL FAILED"; tail -30 "$TMP/install.log"; exit 1; }

grep -q "Setting up $NAME" "$TMP/install.log" \
    && echo "ok   package configured" || { echo "BAD  not configured"; exit 1; }
for path in "usr/lib/peerforge/BUILD_INFO.json" \
            "usr/lib/peerforge/adverge/config.json" \
            "usr/bin/research" \
            "usr/lib/systemd/system/peerforge-adverge-research.service" \
            "usr/share/applications/peerforge-adverge.desktop" \
            "var/lib/peerforge/config.json" \
            "var/lib/peerforge/autosim/apps"; do
    [ -e "$TMP/$path" ] && echo "ok   /$path" || { echo "MISS /$path"; exit 1; }
done
[ -f "$TMP/etc/peerforge/secrets.env" ] \
    && echo "ok   DPKG_ROOT secrets.env created" || { echo "BAD  missing rooted secrets.env"; exit 1; }
[ "$(stat -c '%a' "$TMP/etc/peerforge/secrets.env")" = "640" ] \
    && echo "ok   rooted secrets.env mode 0640" || { echo "BAD  rooted secrets mode"; exit 1; }
if [ -e "$HOST_SECRETS" ]; then AFTER="$(stat -c '%Y %s %a' "$HOST_SECRETS")"; else AFTER=absent; fi
[ "$BEFORE" = "$AFTER" ] \
    && echo "ok   host secrets untouched" || { echo "BAD  host secrets changed"; exit 1; }

echo "== dpkg --purge --root"
"${DPKG[@]}" --purge "$NAME" >"$TMP/purge.log" 2>&1 || {
    echo "PURGE FAILED"; tail -30 "$TMP/purge.log"; exit 1; }
[ ! -e "$TMP/var/lib/peerforge" ] && echo "ok   /var/lib/peerforge removed on purge" \
    || { echo "BAD  /var/lib/peerforge remains"; exit 1; }
echo "RESULT: PASS"
