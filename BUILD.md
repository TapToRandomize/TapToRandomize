# Building TapToRandomize

TapToRandomize ships to **MiSTer**, whose DE10-nano is a 32-bit ARM Cortex-A9 running the
**armhf** ABI (hard-float EABI; `uname -m` is `armv7l`, `dpkg --print-architecture` is `armhf`).
The native randomizers (dq3hf, cotm-randomizer, mbc, randstalker) are compiled for the build
host, so **you must build on a 32-bit ARM (armhf) machine** to produce correct binaries.
A Raspberry Pi running 32-bit Raspbian (Debian Bullseye) is the easiest choice; any armhf
Linux works too.

> **0.4.0 change:** Python is no longer compiled from source. The build bundles a prebuilt
> **armhf CPython 3.12** (`scripts/fetch-python.sh`, sha256-verified) used to run Archipelago
> from stock-MiSTer's Python 3.9 being too old (Archipelago 0.6.x needs 3.10+). The old
> "hours compiling Python with pyenv" step is gone. The only remaining from-source native
> build that needs extra tooling is **randstalker**, which requires **cmake**.

## Quick way

Log into your armhf build machine, pick a directory, and run:

```
git clone https://github.com/TapToRandomize/TapToRandomize.git
cd TapToRandomize
sudo bash ./setup_build_environment.sh      # cmake build deps (for randstalker)
git submodule update --init --recursive     # fetch all the randomizer submodules
make                                        # builds + zips into build/
```

`make` runs `python-bundle` first, which fetches the bundled armhf CPython 3.12 (idempotent;
skips if already present), then copies every randomizer and stamps
`build/TapToRandomize-<version>.zip` from the most recent git tag.

## What the build does

- **python-bundle** — fetches `cpython-3.12.16 armv7-unknown-linux-gnueabihf` (python-build-standalone),
  verifies its sha256, and flattens it into `vendor/python-armhf/`. No compilation.
- **dq3hf / cotm-randomizer / mbc / randstalker** — compiled natively for the host (armhf).
  randstalker needs cmake (built by `setup_build_environment.sh`).
- **bundle-archipelago.sh** — copies the Archipelago source tree into the build and patches
  `ModuleUpdate.py` so it never auto-installs dependencies (the launcher preinstalls them).
- **taptorandomize** — assembles `build/Scripts/` and zips it as `TapToRandomize-<version>.zip`.

## Testing

Run the test suite (architecture-independent checks; skips what needs a missing input):

```
make test          # or: bash tests/run.sh
```

To also verify the bundled CPython's sha256 pin against a fresh download:

```
TAPTO_VERIFY_SHA=1 bash tests/run.sh
```

The suite lints every shell script (shellcheck, error severity), syntax-checks them (`bash -n`),
compiles the repo Python and the Archipelago entry points, confirms the ModuleUpdate
neutralisation patch applies and leaves `update_ran` True, checks the bundled interpreter is a
32-bit ARM/armhf ELF, validates the Makefile version + bundle references, and checks the
db.json generator's schema. CI (`.github/workflows/tests.yml`) runs the same suite.

## Hard / original way (to learn the toolchain)

If you want to understand the cmake step rather than let the script do it: randstalker needs a
recent cmake. Add a deb-src tree, pull cmake's build deps, and build cmake from source:

```
echo 'deb-src http://raspbian.raspberrypi.org/raspbian/ bullseye main contrib non-free rpi' | sudo tee -a /etc/apt/sources.list
sudo apt update && sudo apt build-dep cmake -y
sudo apt install -y libssl-dev

mkdir ~/build && cd ~/build
wget https://github.com/Kitware/CMake/releases/download/v3.30.2/cmake-3.30.2.tar.gz
tar -xvzf cmake-3.30.2.tar.gz
cd cmake-3.30.2
./bootstrap --no-debugger && gmake && sudo gmake install
```

This is the slow part on a Pi 2 (hours); on a Pi 4 it's roughly 90 minutes. Python does **not**
need to be built any more — the bundled armhf CPython 3.12 covers it.

After the toolchain is ready, clone the repo, `git submodule update --init --recursive`, and
`make`. You'll end up with a built `Scripts/` tree and a zip under `build/`. Enjoy!
