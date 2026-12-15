#!/usr/bin/env bash
#
# Fetch a pinned python-build-standalone armhf CPython and extract it into
# vendor/python-armhf/ so it can be bundled with TapToRandomize.
#
# Archipelago 0.6.x requires Python 3.10+, but stock MiSTer ships Python 3.9.
# MiSTer's DE10-nano CPU is a 32-bit ARM Cortex-A9 running the armhf ABI
# (ARMv7-A, hard-float EABI; uname -m -> armv7l, dpkg arch -> armhf). We bundle
# the armv7-unknown-linux-gnueabihf build, which is exactly that ABI (its loader
# is /lib/ld-linux-armhf.so.3), and run Archipelago's Generate.py / Patch.py
# from source with it. The tarball is verified by sha256 and the layout is
# flattened so the interpreter lives at vendor/python-armhf/bin/python3.12.
#
# Idempotent: skips the download when the interpreter is already present.

set -euo pipefail

PY_VER="3.12.16"
RELEASE_TAG="20261211"
ASSET="cpython-${PY_VER}+${RELEASE_TAG}-armv7-unknown-linux-gnueabihf-install_only_stripped.tar.gz"
URL="https://github.com/astral-sh/python-build-standalone/releases/download/${RELEASE_TAG}/${ASSET}"
SHA256="d3d26c3689c47ee467ca8f7eb2c77db5f2ac9728f9685705f0a8c40d1dc488d4"
# MiSTer's glibc is 2.31; the bundled build only needs GLIBC_2.17.
MAX_GLIBC="2.31"

RepoRoot="$(cd "$(dirname "$0")/.." && pwd)"
Dest="$RepoRoot/vendor/python-armhf"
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
# directly under vendor/python-armhf/.
tar -xzf "$Archive" --strip-components=1 -C "$Dest"

if [ ! -x "$Dest/bin/python3.12" ]; then
    echo "ERROR: extraction failed (no bin/python3.12)." >&2
    exit 1
fi

# Best-effort GLIBC sanity check (non-fatal). readelf can read an ARM ELF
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

echo "Bundled Python installed: $Dest/bin/python3.12 (CPython $PY_VER, armhf/armv7l)"
