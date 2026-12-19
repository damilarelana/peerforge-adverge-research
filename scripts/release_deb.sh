#!/usr/bin/env bash
# Publish a built research .deb into releases/v<version>/ with its checksum.
#
#   scripts/release_deb.sh                 # build, then publish the built deb
#   scripts/release_deb.sh --no-build      # publish the newest build/*.deb
#   scripts/release_deb.sh --from PATH     # publish a specific deb
#   scripts/release_deb.sh --releases-dir DIR
#
# The package itself is the only artifact; releases/ is not a build cache.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
ROOT="$SCRIPT_DIR"
while [ "$ROOT" != "/" ]; do
    if [ -d "$ROOT/design" ] && [ -d "$ROOT/development" ]; then break; fi
    ROOT="$(dirname "$ROOT")"
done
if [ "$ROOT" = "/" ]; then ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"; fi

RELEASES="$ROOT/releases"
FROM=""
BUILD=1
while [ $# -gt 0 ]; do
    case "$1" in
        --no-build) BUILD=0 ;;
        --from) FROM="${2:?--from needs a path}"; shift ;;
        --releases-dir) RELEASES="${2:?--releases-dir needs a path}"; shift ;;
        -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
        *) echo "release_deb: unknown argument: $1" >&2; exit 2 ;;
    esac
    shift
done
if [ -z "$FROM" ]; then
    if [ "$BUILD" = "1" ]; then
        bash "$SCRIPT_DIR/build_deb.sh"
    fi
    FROM="$(ls -t "$ROOT"/releases/work/peerforge-adverge_*_amd64.deb 2>/dev/null | head -1 || true)"
fi
[ -n "$FROM" ] && [ -f "$FROM" ] || { echo "release_deb: no .deb to publish" >&2; exit 1; }
BASE="$(basename "$FROM")"
VERSION="$(printf '%s' "$BASE" | sed -n 's/^peerforge-adverge_\(.*\)_amd64\.deb$/\1/p')"
[ -n "$VERSION" ] || { echo "release_deb: cannot parse version from $BASE" >&2; exit 1; }
DEST="$RELEASES/v$VERSION"
mkdir -p "$DEST"
install -m 0644 "$FROM" "$DEST/$BASE"
( cd "$DEST" && sha256sum "$BASE" > "$BASE.sha256" )
COMMIT="$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo unknown)"
python3 - "$DEST" "$BASE" "$VERSION" "$COMMIT" <<'PY'
import json, sys, time
from pathlib import Path
dest, base, version, commit = sys.argv[1:]
payload = {
    "product": "peerforge-adverge-research",
    "version": version,
    "artifact": base,
    "commit": commit,
    "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
}
(dest := Path(dest) / "RELEASE.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
PY
echo "$DEST/$BASE"
