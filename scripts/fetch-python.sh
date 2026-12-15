#!/usr/bin/env bash
#
# Fetch a pinned python-build-standalone aarch64 CPython and extract it into
# vendor/python-aarch64/ so it can be bundled with TapToRandomize.
#
# Archipelago 0.6.x requires Python 3.10+, but stock MiSTer ships Python 3.9.
# We bundle a relocatable aarch64 CPython 3.12 (GLIBC 2.17, well under the
# MiSTer's 2.31) and run Archipelago's Generate.py / Patch.py from source with
# it. The tarball is verified by sha256 and the layout is flattened so the
# interpreter lives at vendor/python-aarch64/bin/python3.12.
#
# Idempotent: skips the download when the interpreter is already present.

set -euo pipefail

PY_VER="3.12.16"
RELEASE_TAG="20261211"
ASSET="cpython-${PY_VER}+${RELEASE_TAG}-aarch64-unknown-linux-gnu-install_only_stripped.tar.gz"
URL="https://github.com/astral-sh/python-build-standalone/releases/download/${RELEASE_TAG}/${ASSET}"
SHA256="f6ef16a71467610f47734e0621aaf4e7d3ea14e8000ca62999e43a02e25065a0"
# MiSTer's glibc is 2.31; the bundled build only needs GLIBC_2.17.
MAX_GLIBC="2.31"

RepoRoot="$(cd "$(dirname "$0")/.." && pwd)"
Dest="$RepoRoot/vendor/python-aarch64"
WorkDir="$(mktemp -d "${TMPDIR:-/tmp}/tapto-py.XXXXXX")"
trap 'rm -rf "$WorkDir"' EXIT

if [ -x "$Dest/bin/python3.12" ]; then
    echo "Bundled Python already present: $Dest/bin/python3.12"
    exit 0
fi

Archive="$WorkDir/$ASSET"
echo "Downloading $URL"
curl -fL --retry 3 -o "$Archive" "$URL"

echo "Verifying sha256…"
Actual="$(sha256sum "$Archive" | awk '{print $1}')"
if [ "$Actual" != "$SHA256" ]; then
    echo "ERROR: sha256 mismatch." >&2
    echo "  got:  $Actual" >&2
    echo "  want: $SHA256" >&2
    exit 1
fi

mkdir -p "$Dest"
# The tarball's top-level directory is "python/"; flatten it so bin/ lib/ land
# directly under vendor/python-aarch64/.
tar -xzf "$Archive" --strip-components=1 -C "$Dest"

if [ ! -x "$Dest/bin/python3.12" ]; then
    echo "ERROR: extraction failed (no bin/python3.12)." >&2
    exit 1
fi

# Best-effort GLIBC sanity check (non-fatal). readelf can read an aarch64 ELF
# on any host; if it is unavailable we simply skip the check.
if command -v readelf >/dev/null 2>&1; then
    MaxGLIBC="$(readelf -V "$Dest/bin/python3.12" 2>/dev/null |
        grep -oE 'GLIBC_[0-9.]+' | sort -V | tail -n1 || true)"
    if [ -n "$MaxGLIBC" ]; then
        Ver="${MaxGLIBC#GLIBC_}"
        # sort -V gives the newer of the two; if that is not our ceiling, Ver
        # exceeds the MiSTer's glibc.
        Newest="$(printf '%s\n' "$Ver" "$MAX_GLIBC" | sort -V | tail -n1)"
        if [ "$Newest" != "$MAX_GLIBC" ]; then
            echo "WARNING: bundled Python needs GLIBC_$Ver (> MiSTer's $MAX_GLIBC)." >&2
        else
            echo "GLIBC requirement $MaxGLIBC <= $MAX_GLIBC (MiSTer-compatible)."
        fi
    fi
fi

echo "Bundled Python installed: $Dest/bin/python3.12 (CPython $PY_VER, aarch64)"
