#!/usr/bin/env bash
#
# Pre-bake the runtime Python dependency set into the bundled armhf CPython's
# site-packages at BUILD time, so the MiSTer runtime never runs pip.
#
# Why: every randomizer function used to pip-install its deps into a per-run
# venv at runtime (~2 s per call even when already satisfied, plus resolve /
# unpack / SD-card writes on every invocation). Pre-baking places the full
# wheel closure into vendor/python-armhf/lib/python3.12/site-packages once at
# build time; the launcher's venvs then pick the deps up via
# --system-site-packages, so no runtime pip is needed and first runs work
# fully offline on the MiSTer.
#
# Inputs:
#   vendor/python-armhf/          bundled armhf CPython 3.12 (make python-bundle)
#   vendor/wheels-armhf/*.whl     prebuilt armhf wheels (make wheels): PyYAML,
#                                 bsdiff4, pyevermizer, zilliandomizer, zstandard
#   PyPI (network at build time)  the remaining deps, fetched as armhf-compatible
#                                 wheels. pip download is given armv7l platform
#                                 tags (manylinux2014 == manylinux_2_17, matching
#                                 MiSTer's glibc 2.31) and resolves transitive
#                                 deps (markupsafe, charset_normalizer, idna,
#                                 urllib3) automatically.
#
# Host-agnostic: runs on any host with python3 + pip (x86 or armv7l). It never
# runs the armhf interpreter -- it only fetches wheels and unpacks them, so no
# QEMU/Docker is needed (unlike the native wheel-build route, which must run on
# an armv7l host).
#
# python-bps-continued is PyPI sdist-only (pure python, no wheel), so it is
# built into a wheel with `pip wheel --no-deps` before unpacking.
#
# Idempotent: skips when the marker exists and no wheels-armhf wheel is newer
# than it. Remove vendor/python-armhf/.prebake-ok to force a re-bake.

set -euo pipefail

RepoRoot="$(cd "$(dirname "$0")/.." && pwd)"
PyDir="$RepoRoot/vendor/python-armhf"
SitePackages="$PyDir/lib/python3.12/site-packages"
WheelsDir="$RepoRoot/vendor/wheels-armhf"
Marker="$PyDir/.prebake-ok"

PYHOST="$(command -v python3 || command -v python || true)"

# --- dependency sets (source of truth: the randomizer functions in
# randomizerlauncher.sh that previously pip-installed these at runtime) ---
#   ap      (Archipelago headless): colorama websockets jellyfish jinja2 schema
#           platformdirs certifi orjson typing_extensions pathspec requests
#           "setuptools<81" (+ transitive markupsafe / charset_normalizer / idna /
#           urllib3, resolved by pip)
#   alttpd  (ALttP door rando): aenum fast-enum aioconsole websockets colorama
#           (+ python-bps-continued, sdist-only; its pyyaml comes from the local
#           wheels)
#   gs      (GS-Randomizer): hjson
#   sj      (Solar Jetman): sj-rando
#   sacred: PyYAML ; alundra: zstandard (both ship as local armhf wheels)
PypiPkgs=(
    colorama websockets jellyfish jinja2 schema platformdirs certifi orjson
    typing_extensions pathspec requests "setuptools<81"
    aenum fast-enum aioconsole hjson sj-rando
)
SdistPkgs=(python-bps-continued)

# armv7l platform tags for MiSTer (glibc 2.31). manylinux2014 == manylinux_2_17.
PlatformArgs=(
    --platform manylinux2014_armv7l
    --platform manylinux_2_17_armv7l
    --platform linux_armv7l
)

# --- guards ---
if [ -z "$PYHOST" ]; then
    echo "ERROR: no host python3 found (needed to fetch/unpack wheels)." >&2
    exit 1
fi
if [ ! -d "$SitePackages" ]; then
    echo "ERROR: $SitePackages missing -- run 'make python-bundle' first." >&2
    exit 1
fi
if [ ! -d "$WheelsDir" ] || ! compgen -G "$WheelsDir/*.whl" >/dev/null; then
    echo "ERROR: vendor/wheels-armhf has no wheels -- run 'make wheels' first." >&2
    exit 1
fi

# --- idempotent skip ---
if [ -f "$Marker" ] && [ -z "$(find "$WheelsDir" -name '*.whl' -newer "$Marker" 2>/dev/null)" ]; then
    echo "prebake: site-packages already baked ($Marker); skipping."
    exit 0
fi

Tmp="$(mktemp -d "${TMPDIR:-/tmp}/tapto-prebake.XXXXXX")"
trap 'rm -rf "$Tmp"' EXIT

echo "prebake: fetching PyPI wheels (armv7l/cp312) for: ${PypiPkgs[*]}"
"$PYHOST" -m pip download \
    --only-binary=:all: \
    --dest "$Tmp/pypi" \
    --implementation cp --python-version 312 --abi cp312 \
    "${PlatformArgs[@]}" \
    "${PypiPkgs[@]}"

echo "prebake: building sdist-only packages into wheels: ${SdistPkgs[*]}"
"$PYHOST" -m pip wheel --no-deps --wheel-dir "$Tmp/sdist" "${SdistPkgs[@]}"

# --- unpack every wheel into the bundled site-packages (wheel == zip; unpacking
# places the package dirs and .dist-info exactly where pip would have) ---
count=0
for w in "$WheelsDir"/*.whl "$Tmp"/pypi/*.whl "$Tmp"/sdist/*.whl; do
    [ -e "$w" ] || continue
    "$PYHOST" - "$w" "$SitePackages" <<'PY'
import sys, zipfile
zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])
PY
    count=$((count + 1))
done

touch "$Marker"
echo "prebake: unpacked $count wheel(s) into $SitePackages"