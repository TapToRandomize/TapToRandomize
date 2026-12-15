#!/usr/bin/env bash
#
# Cross-compile armhf wheels via Docker (linux/arm/v7 under QEMU) so the wheels
# for PyYAML / bsdiff4 / pyevermizer can be produced without an armhf build
# host. The container is Debian Bullseye (glibc 2.31 = MiSTer's glibc) with
# Python 3.12 + gcc, matching the bundled armhf CPython 3.12's ABI.
#
# Requirements: docker, and QEMU binfmt registered for arm. If binfmt is
# missing the script registers it via the multiarch/qemu-user-static image
# (needs a --privileged docker run).
#
# Output: vendor/wheels-armhf/*.whl (the same dir the native route uses; the
# launcher installs them via pip --no-index --find-links).
#
# Idempotent: skips when every listed wheel is already present (FORCE=1 rebuilds).

set -euo pipefail

RepoRoot="$(cd "$(dirname "$0")/.." && pwd)"
Out="$RepoRoot/vendor/wheels-armhf"
List="$RepoRoot/scripts/wheel-pkgs.txt"

command -v docker >/dev/null 2>&1 || { echo "ERROR: docker not found." >&2; exit 1; }

# Collect package names (strip comments and whitespace).
Pkgs=()
while IFS= read -r line || [ -n "$line" ]; do
    line="${line%%#*}"
    line="${line// }"
    [ -n "$line" ] && Pkgs+=("$line")
done < "$List"

# Skip when every listed wheel is already present (unless FORCE=1).
if [ "${FORCE:-0}" != "1" ]; then
    missing=0
    for pkg in "${Pkgs[@]}"; do
        compgen -G "$Out/${pkg,,}-*.whl" >/dev/null || missing=1
    done
    if [ "$missing" -eq 0 ]; then
        echo "armhf wheels already present in $Out; skipping (FORCE=1 to rebuild)."
        exit 0
    fi
fi

# Register QEMU arm binfmt if it is not already registered.
if [ ! -e /proc/sys/fs/binfmt_misc/qemu-arm ]; then
    echo "Registering QEMU arm binfmt handlers..."
    docker run --rm --privileged multiarch/qemu-user-static --reset -p yes >/dev/null 2>&1 || true
fi
if [ ! -e /proc/sys/fs/binfmt_misc/qemu-arm ]; then
    echo "ERROR: arm binfmt not registered. Run:" >&2
    echo "  docker run --rm --privileged multiarch/qemu-user-static --reset -p yes" >&2
    exit 1
fi

mkdir -p "$Out"
# Run as the invoking user (HOME=/tmp) so wheels are not root-owned.
echo "Cross-compiling armhf wheels (${Pkgs[*]}) via linux/arm/v7 ..."
docker run --rm --platform linux/arm/v7 --user "$(id -u):$(id -g)" -e HOME=/tmp \
    -v "$Out:/wheels" \
    python:3.12-bullseye \
    sh -c "pip wheel --no-cache-dir --wheel-dir /wheels ${Pkgs[*]}"

# Verify every wheel carries the armv7l (armhf) platform tag.
bad=0
for w in "$Out"/*.whl; do
    case "$w" in
        *-linux_armv7l.whl) ;;
        *) echo "WARN: unexpected platform tag: $w" >&2; bad=1 ;;
    esac
done
[ "$bad" -eq 0 ] || { echo "ERROR: some wheels are not armv7l." >&2; exit 1; }

echo "Built armhf wheels into $Out:"
ls -1 "$Out"