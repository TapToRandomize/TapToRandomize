#!/bin/bash
#
# Build-environment setup for TapToRandomize on a 32-bit ARM (armhf) host.
#
# As of 0.4.0, Python is NOT built here. The build bundles a prebuilt armhf
# CPython 3.12 (fetched + sha256-verified by scripts/fetch-python.sh via
# `make python-bundle`), so the old pyenv / Python-from-source step is gone.
# The only from-source native build that needs extra tooling is randstalker,
# which requires cmake.
#
# Run as: sudo bash ./setup_build_environment.sh
set -euo pipefail

# cmake build deps for randstalker.
echo 'deb-src http://raspbian.raspberrypi.org/raspbian/ bullseye main contrib non-free rpi' | sudo tee -a /etc/apt/sources.list
sudo apt update && sudo apt build-dep cmake -y
sudo apt install -y libssl-dev

# Build cmake from source (randstalker needs a recent cmake).
mkdir -p build-deps-tmp
cd build-deps-tmp
wget https://github.com/Kitware/CMake/releases/download/v3.30.2/cmake-3.30.2.tar.gz
tar -xvzf cmake-3.30.2.tar.gz
cd cmake-3.30.2
./bootstrap --no-debugger && gmake && sudo gmake install
cd ..

# No pyenv / Python install: the bundled armhf CPython 3.12 is fetched by the
# Makefile's python-bundle target instead.
