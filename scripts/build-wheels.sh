#!/usr/bin/env bash
#
# Build armhf wheels for the compiled dependencies that have no prebuilt armhf
# wheel on PyPI, using the bundled armhf CPython 3.12. MiSTer then installs them
# from the bundled wheel directory with no on-device compiler.
#
# MUST run on a 32-bit ARM (armhf) build host (the Raspberry Pi that BUILD.md
# requires) -- wheels built here carry the host's platform tag. On a non-arm host
# the script refuses, because the wheels would be the wrong architecture.
#
# The build host needs a C compiler (it already has one: the native randomizers
# dq3hf/cotm/mbc/randstalker are compiled there), so pip wheel can compile the
# C extensions of PyYAML / bsdiff4 / pyevermizer.
#
# Output: vendor/wheels-armhf/*.whl  (copied into the build by the Makefile and
# consumed by randomizerlauncher.sh via pip --find-links).
#
# Idempotent: pip wheel rebuilds into the wheel dir; safe to re-run.

set -euo pipefail

# Compiled deps that lack a prebuilt armhf wheel and are needed at runtime:
#   PyYAML     - core Archipelago dependency (yaml config)
#   bsdiff4    - core Archipelago dependency (bsdiff patching in Patch.py)
#   pyevermizer- soe (Secret of Evermore) world dependency (worlds/soe pins 0.48.0;
#                we build the latest, which has no extra dependencies)
# Extend this list if another world needs a compiled dep with no armhf wheel.
WHEEL_PKGS=(
    "PyYAML"
    "bsdiff4"
    "pyevermizer"
)

RepoRoot="$(cd "$(dirname "$0")/.." && pwd)"
PY="$RepoRoot/vendor/python-armhf/bin/python3.12"
Out="$RepoRoot/vendor/wheels-armhf"

# Ensure the bundled armhf CPython is present (fetch it if not).
if [ ! -x "$PY" ]; then
    bash "$RepoRoot/scripts/fetch-python.sh"
fi

# Wheels must be armhf; refuse to build on a non-32-bit-ARM host.
ARCH="$(uname -m)"
case "$ARCH" in
    armv7l) ;;
    *)
        echo "ERROR: build-wheels.sh must run on a 32-bit ARM (armv7l/armhf) host; got '$ARCH'." >&2
        echo "       Wheels built here would target '$ARCH', not MiSTer's armhf." >&2
        exit 1
        ;;
esac

# The bundled CPython ships pip; make sure it is usable before wheel-building.
if ! "$PY" -m pip --version >/dev/null 2>&1; then
    "$PY" -m ensurepip >/dev/null 2>&1 || true
fi

mkdir -p "$Out"
echo "Building armhf wheels for: ${WHEEL_PKGS[*]}"
"$PY" -m pip wheel --wheel-dir "$Out" "${WHEEL_PKGS[@]}"

echo "Built armhf wheels into $Out:"
ls -1 "$Out"
