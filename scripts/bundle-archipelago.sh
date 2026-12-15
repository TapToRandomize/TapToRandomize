#!/usr/bin/env bash
#
# Copy the lean Archipelago source tree into the build, replacing the old
# cx_Freeze frozen binaries, and patch ModuleUpdate so it never auto-installs
# dependencies.
#
# Why source execution: a bundled CPython only matters when we run Generate.py /
# Patch.py from source (a cx_Freeze binary bundles its own interpreter). We ship
# the source plus the bundled aarch64 Python and invoke the entry points with it.
#
# Why patch ModuleUpdate: with source execution, ModuleUpdate.update() runs and,
# for any unsatisfied requirement, calls input() -- which hangs automated runs.
# It also chases GUI/build-only deps (kivy, cymem, cython) that have no aarch64
# wheels on stock MiSTer. The launcher pre-installs the headless dependency set
# into a venv, so we force ModuleUpdate to skip and rely on that pre-install.

set -euo pipefail

Src="${1:?usage: bundle-archipelago.sh <src-dir> <dst-dir>}"
Dst="${2:?usage: bundle-archipelago.sh <src-dir> <dst-dir>}"

if [ ! -f "$Src/Generate.py" ] || [ ! -f "$Src/Patch.py" ]; then
    echo "ERROR: $Src does not look like an Archipelago source tree." >&2
    exit 1
fi

mkdir -p "$Dst"
rsync -a \
    --exclude='.git' --exclude='.github' --exclude='.venv' --exclude='build' \
    --exclude='docs' --exclude='test' --exclude='typings' \
    --exclude='worlds_disabled' \
    --exclude='__pycache__' --exclude='*.pyc' \
    "$Src/" "$Dst/"

MU="$Dst/ModuleUpdate.py"
sed -i 's/^update_ran = _skip_update$/update_ran = True  # TapToRandomize: deps pre-installed by launcher; skip auto-install/' "$MU"
if ! grep -q 'TapToRandomize: deps pre-installed by launcher' "$MU"; then
    echo "ERROR: ModuleUpdate skip patch did not apply (upstream layout changed?)." >&2
    exit 1
fi

echo "Archipelago source bundled into $Dst"
