#!/usr/bin/env bash
#
# Build wheels from vendored source packages that are not on PyPI (currently
# zilliandomizer, the pure-Python dependency of the Archipelago zillion world).
#
# These wheels are py3-none-any (pure Python, architecture-independent), so they
# install on MiSTer's armhf CPython 3.12 exactly like the compiled wheels. They
# are built with the HOST python3 on any architecture -- no armhf host and no
# Docker are required. setuptools_scm derives the version from the submodule's
# git tag, so the submodule must be initialized.
#
# Source paths: scripts/wheel-vendored.txt (one per line, relative to repo root).
# Output: vendor/wheels-armhf/*.whl (the same dir the compiled-wheel routes use;
# randomizerlauncher.sh installs them via pip --no-index --find-links).
#
# Idempotent: skips a package when its wheel is already present.

set -euo pipefail

RepoRoot="$(cd "$(dirname "$0")/.." && pwd)"
Out="$RepoRoot/vendor/wheels-armhf"
List="$RepoRoot/scripts/wheel-vendored.txt"

PYHOST="$(command -v python3 || command -v python || true)"
if [ -z "$PYHOST" ]; then
    echo "ERROR: no host python3 found." >&2
    exit 1
fi

mkdir -p "$Out"

built=0
skipped=0
missing=0
while IFS= read -r line || [ -n "$line" ]; do
    line="${line%%#*}"
    line="${line// }"
    [ -n "$line" ] || continue
    src="$RepoRoot/$line"
    pkg="${line##*/}"    # package name = last path component (src layout)
    # Skip when a wheel for this package is already present.
    if compgen -G "$Out/${pkg,,}-*.whl" >/dev/null; then
        echo "wheel for $pkg already present in $Out; skipping."
        skipped=$((skipped+1))
        continue
    fi
    # The vendored submodule must be initialized (have a buildable source).
    if [ ! -d "$src" ] || { [ ! -f "$src/setup.py" ] && [ ! -f "$src/pyproject.toml" ]; }; then
        echo "ERROR: vendored source '$line' missing or empty." >&2
        echo "       Initialize it: git submodule update --init $line" >&2
        missing=1
        continue
    fi
    echo "Building wheel for $pkg from $line ..."
    "$PYHOST" -m pip wheel --no-cache-dir --wheel-dir "$Out" "$src"
    built=$((built+1))
done < "$List"

echo "Vendored wheels: built=$built skipped=$skipped"
ls -1 "$Out"

# A missing vendored source means a required wheel cannot be built; fail loudly.
if [ "$missing" -eq 1 ]; then
    exit 1
fi
