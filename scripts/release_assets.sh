#!/usr/bin/env bash
# Publish this version's artifacts as GitHub Release assets.
#
# Maintainer-only tool: it runs from the source checkout and is excluded from
# every .deb payload. It is the only script here that calls `gh`.
#
# The `.deb` never enters git: `releases/v*/` is ignored and the guard refuses a
# tracked package. A Release asset is the distribution channel, so the latest
# version stays downloadable while history stays one commit.
#
#   ./scripts/release_assets.sh 1.5.93                 # the .deb + its checksum
#   ./scripts/release_assets.sh 1.5.93 --repo o/r      # explicit slug
#   ./scripts/release_assets.sh 1.5.93 --dry-run       # print, change nothing
#   ./scripts/release_assets.sh 1.5.93 --extra releases/work/study-prep-data-1.5.93.tar.gz
#
# `--extra` attaches a file that is not a package - the data pack, for a product
# whose corpus cannot live in git. It is repeatable, and it is checked for
# existence and for a matching `.sha256` beside it when one exists. None of these
# files may be tracked; the guard decides that, not this script.
#
# Requires `gh` authenticated (`gh auth status`) and a configured git remote
# unless --repo is given. Re-running for the same version uploads with
# --clobber, so a rebuilt artifact replaces the old one.
set -euo pipefail

version="${1:-}"
shift || true
[ -n "$version" ] || { echo "usage: release_assets.sh <version> [--repo owner/name] [--dry-run] [--extra FILE]..." >&2; exit 2; }

repo=""
dry=0
extras=()
while [ $# -gt 0 ]; do
  case "$1" in
    --repo) repo="${2:?--repo needs owner/name}"; shift 2 ;;
    --dry-run) dry=1; shift ;;
    --extra) extras+=("${2:?--extra needs a file}"); shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

# The release directory sits at the repository root; the script lives in
# development/code/scripts. Ask git rather than counting `..`.
root="$(git -C "$(dirname "$0")" rev-parse --show-toplevel 2>/dev/null || true)"
[ -n "$root" ] || root="$(cd "$(dirname "$0")/../../.." && pwd)"
dir="$root/releases/v$version"
[ -d "$dir" ] || { echo "no such release directory: $dir" >&2; exit 1; }

shopt -s nullglob
files=("$dir"/*.deb "$dir"/*.sha256)
[ ${#files[@]} -gt 0 ] || { echo "no artifacts under $dir" >&2; exit 1; }

# The checksum must match before anything is published.
( cd "$dir" && sha256sum -c ./*.deb.sha256 >/dev/null ) || {
  echo "checksum mismatch under $dir; refusing to publish" >&2; exit 1; }

# Extras are absolute-checked and verified the same way, and never come from
# git: a tracked extra is the guard's refusal, not a publishing decision.
for extra in ${extras[@]+"${extras[@]}"}; do
  [ -f "$extra" ] || { echo "extra file not found: $extra" >&2; exit 1; }
  if [ -f "$extra.sha256" ]; then
    ( cd "$(dirname "$extra")" && sha256sum -c "$(basename "$extra").sha256" >/dev/null ) || {
      echo "checksum mismatch for extra: $extra" >&2; exit 1; }
  fi
  if git -C "$root" ls-files --error-unmatch "$extra" >/dev/null 2>&1; then
    echo "refusing to publish a tracked file as an extra: $extra" >&2; exit 1
  fi
  files+=("$extra")
done

tag="v$version"
if [ "$dry" = "1" ]; then
  echo "would create release $tag${repo:+ in $repo} and upload:"
  printf '  %s\n' "${files[@]##*/}"
  exit 0
fi

command -v gh >/dev/null 2>&1 || { echo "gh is not installed" >&2; exit 1; }
gh auth status >/dev/null 2>&1 || { echo "gh is not authenticated" >&2; exit 1; }

args=()
[ -n "$repo" ] && args+=(--repo "$repo")

if gh release view "$tag" "${args[@]}" >/dev/null 2>&1; then
  gh release upload "$tag" "${files[@]}" "${args[@]}" --clobber
else
  gh release create "$tag" "${files[@]}" "${args[@]}" \
    --title "v$version" --generate-notes
fi
echo "published $tag (${#files[@]} assets)"
