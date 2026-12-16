#!/usr/bin/env bash
#
# Cross-compile the native armhf randomizer binaries bundled for MiSTer via
# Docker linux/arm/v7 (QEMU) on Debian Bullseye (glibc 2.31 = MiSTer's glibc):
#
#   alundra-randomizer          vendor/alundra-randomizer   (C++20, self-contained)
#   mkpsxiso, dumpsxiso         vendor/mkpsxiso             (C++, wraps tinyxml2/flac/ghc)
#
# The vendors are pristine upstream repos, so two workarounds are applied to
# their working trees (idempotently) before building. The resulting armhf
# binaries are NOT tracked in git (randstalker precedent: the bundle copies
# them from vendor/*/build/).
#
#   1. mkpsxiso CMakeLists.txt: link ${CMAKE_DL_LIBS} so the dlopen-based FLAC
#      backend resolves on the armhf toolchain.
#   2. alundra-randomizer src/randomizer_options.cpp apply_json(): `continue`
#      after the "seed" key. Upstream v1.2.0 falls through to the "Unknown key"
#      throw, so a seed baked into a preset JSON is rejected; the launcher bakes
#      the seed into a preset copy to get reproducible runs.
#
# The build container is python:3.12-bullseye (Debian Bullseye, glibc 2.31 =
# MiSTer), which already ships g++ 10 / make. cmake is pip-installed (Bullseye's
# apt cmake 3.18 is below mkpsxiso's 3.25 / alundra's 3.21 requirement). No apt
# is used, so the archived bullseye-security repo (404s) is irrelevant.
#
# Usage:
#   bash scripts/build-armhf-binaries.sh                 # build all three
#   TARGETS=alundra bash scripts/build-armhf-binaries.sh # build a subset
#
# Output: vendor/alundra-randomizer/build/, vendor/mkpsxiso/build/.

set -euo pipefail

RepoRoot="$(cd "$(dirname "$0")/.." && pwd)"
cd "$RepoRoot"

command -v docker >/dev/null 2>&1 || { echo "ERROR: docker not found." >&2; exit 1; }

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

# --- idempotent upstream workarounds (applied host-side with python3) ---
python3 - <<'PY'
import pathlib

# mkpsxiso: ensure ${CMAKE_DL_LIBS} is linked into mkpsxiso.
mk = pathlib.Path("vendor/mkpsxiso/CMakeLists.txt")
s = mk.read_text()
if "Threads::Threads)" in s and "${CMAKE_DL_LIBS}" not in s:
    mk.write_text(s.replace("Threads::Threads)", "Threads::Threads ${CMAKE_DL_LIBS})"))
    print("mkpsxiso: added ${CMAKE_DL_LIBS} to mkpsxiso link libraries")

# alundra: ensure apply_json honours the preset "seed" key.
al = pathlib.Path("vendor/alundra-randomizer/src/randomizer_options.cpp")
s = al.read_text()
old = '        if(key == "seed")\n            _seed = value;\n'
new = '        if(key == "seed") {\n            _seed = value;\n            continue;\n        }\n'
if old in s:
    al.write_text(s.replace(old, new))
    print("alundra: apply_json now honours the preset seed key")
PY

# --- build targets ---
want_alundra=0
want_mkpsxiso=0
case "${TARGETS:-all}" in
    alundra)    want_alundra=1 ;;
    mkpsxiso)   want_mkpsxiso=1 ;;
    all)        want_alundra=1; want_mkpsxiso=1 ;;
    *)          echo "ERROR: TARGETS must be alundra|mkpsxiso|all." >&2; exit 1 ;;
esac

# Build script run inside the armv7 container. cmake is located via the pip
# package; g++/make are preinstalled in python:3.12-bullseye.
build_cmd='
set -e
pip3 install --no-cache-dir cmake
CMAKE=$(python3 -c "import cmake, os; print(os.path.join(os.path.dirname(cmake.__file__), \"data\", \"bin\", \"cmake\"))")
JOBS=$(nproc)
'
if [ "$want_alundra" -eq 1 ]; then
    build_cmd+='
echo "== building alundra-randomizer (armhf) =="
"$CMAKE" -S vendor/alundra-randomizer -B vendor/alundra-randomizer/build -DCMAKE_BUILD_TYPE=Release
"$CMAKE" --build vendor/alundra-randomizer/build -j"$JOBS"
'
fi
if [ "$want_mkpsxiso" -eq 1 ]; then
    build_cmd+='
echo "== building mkpsxiso + dumpsxiso (armhf) =="
"$CMAKE" -S vendor/mkpsxiso -B vendor/mkpsxiso/build -DCMAKE_BUILD_TYPE=Release
"$CMAKE" --build vendor/mkpsxiso/build -j"$JOBS"
'
fi

docker run --rm --platform linux/arm/v7 \
    -v "$RepoRoot:/src" -w /src \
    python:3.12-bullseye \
    sh -c "$build_cmd"

# Verify the produced binaries are armhf (ARM EABI5, armhf interpreter).
check=0
for bin in \
    vendor/alundra-randomizer/build/alundra-randomizer \
    vendor/mkpsxiso/build/mkpsxiso \
    vendor/mkpsxiso/build/dumpsxiso; do
    [ -f "$bin" ] || continue
    if file "$bin" | grep -q "ARM, EABI5"; then
        echo "OK  armhf: $bin"
    else
        echo "ERROR: $bin is not armhf:" >&2; file "$bin" >&2; check=1
    fi
done
[ "$check" -eq 0 ] || exit 1

echo "armhf binaries built:"
ls -l vendor/alundra-randomizer/build/alundra-randomizer \
      vendor/mkpsxiso/build/mkpsxiso \
      vendor/mkpsxiso/build/dumpsxiso 2>/dev/null
