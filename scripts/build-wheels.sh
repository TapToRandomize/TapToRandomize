#!/usr/bin/env bash
#
# Build armhf wheels for the compiled dependencies that have no prebuilt armhf
# wheel on PyPI, using the bundled armhf CPython 3.12. MiSTer then installs them
# from the bundled wheel directory with no on-device compiler.
#
# MUST run on a 32-bit ARM (armhf) build host (the Raspberry Pi that BUILD.md
# requires) -- wheels built here carry the host's platform tag. On a non-arm
# host the script refuses; use scripts/build-wheels-docker.sh to cross-compile
# the same wheels via Docker (linux/arm/v7) instead.
#
# Package list: scripts/wheel-pkgs.txt (shared with the Docker route).
# Output: vendor/wheels-armhf/*.whl (copied into the build by the Makefile and
# consumed by randomizerlauncher.sh via pip --no-index --find-links).
#
# Idempotent: skips when every listed package already has a wheel here.

set -euo pipefail

RepoRoot="$(cd "$(dirname "$0")/.." && pwd)"
PY="$RepoRoot/vendor/python-armhf/bin/python3.12"
Out="$RepoRoot/vendor/wheels-armhf"
List="$RepoRoot/scripts/wheel-pkgs.txt"

# Collect package names (strip comments and whitespace).
Pkgs=()
while IFS= read -r line || [ -n "$line" ]; do
    line="${line%%#*}"
    line="${line// }"
    [ -n "$line" ] && Pkgs+=("$line")
done < "$List"

# Wheels must be armhf; refuse to build on a non-32-bit-ARM host.
ARCH="$(uname -m)"
case "$ARCH" in
    armv7l) ;;
    *)
        echo "ERROR: build-wheels.sh must run on a 32-bit ARM (armv7l/armhf) host; got '$ARCH'." >&2
        echo "       Wheels built here would target '$ARCH', not MiSTer's armhf." >&2
        echo "       No ARM host? Use scripts/build-wheels-docker.sh to cross-compile." >&2
        exit 1
        ;;
esac

# Skip when every listed package already has a wheel in Out.
missing=0
for pkg in "${Pkgs[@]}"; do
    if ! compgen -G "$Out/${pkg,,}-*.whl" >/dev/null; then
        missing=1
    fi
done
if [ "$missing" -eq 0 ]; then
    echo "armhf wheels already present in $Out; skipping build."
    exit 0
fi

# Ensure the bundled armhf CPython is present (fetch it if not).
if [ ! -x "$PY" ]; then
    bash "$RepoRoot/scripts/fetch-python.sh"
fi

# The bundled CPython ships pip; make sure it is usable before wheel-building.
if ! "$PY" -m pip --version >/dev/null 2>&1; then
    "$PY" -m ensurepip >/dev/null 2>&1 || true
fi

mkdir -p "$Out"
echo "Building armhf wheels for: ${Pkgs[*]}"
"$PY" -m pip wheel --wheel-dir "$Out" "${Pkgs[@]}"

echo "Built armhf wheels into $Out:"
ls -1 "$Out"