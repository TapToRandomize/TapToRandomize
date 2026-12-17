# Zip version is derived from the most recent git tag (TapToRandomizevX.Y.Z),
# falling back to "dev" when no tag is reachable.
VERSION := $(shell git describe --tags --abbrev=0 2>/dev/null | sed 's/^TapToRandomizev//')
ifeq ($(VERSION),)
VERSION := dev
endif
# Build host architecture, resolved at Make parse time (shell uname -m).
ARCH := $(shell uname -m)

all: dq3hf cotm-randomizer python-bundle wheels mbc randstalker native-binaries romscan taptorandomize

dq3hf:
	cd vendor/dq3hf && make
cotm-randomizer:
	cd vendor/cotm-randomizer/Program && make
# Fetch the bundled armhf CPython (3.12) used to run Archipelago from source.
# Archipelago 0.6.x needs 3.10+; stock MiSTer only has 3.9.
python-bundle:
	if [ ! -x vendor/python-armhf/bin/python3.12 ]; then bash scripts/fetch-python.sh; fi
# Build armhf wheels: compiled deps that lack a prebuilt armhf wheel (PyYAML,
# bsdiff4, pyevermizer) -- native on an armv7l host, cross-compiled via Docker
# (linux/arm/v7) elsewhere -- plus vendored pure-python wheels (zilliandomizer)
# built with the host python3 on any arch. Skipped when wheels are present.
wheels: python-bundle
	bash scripts/build-vendored-wheels.sh
	if [ "$(ARCH)" = "armv7l" ]; then bash scripts/build-wheels.sh; else bash scripts/build-wheels-docker.sh; fi
# Pre-bake the runtime Python dependency set into the bundled armhf CPython's
# site-packages at build time (scripts/prebake-python-deps.sh), so the MiSTer
# runtime never runs pip: the launcher's venvs pick the deps up via
# --system-site-packages. Needs the bundled interpreter + the armhf wheels;
# host-agnostic (fetches wheels, never runs the armhf binary). Idempotent.
prebake: python-bundle wheels
	bash scripts/prebake-python-deps.sh
randstalker:
	cd vendor/randstalker/ && sh build_unix.sh
# Native armhf randomizer binaries for the bundle (alundra-randomizer plus the
# mkpsxiso/dumpsxiso tools alundra drives): cross-compiled via Docker
# linux/arm/v7 on Debian Bullseye (glibc 2.31 = MiSTer). Built once and copied
# from vendor/*/build/ (randstalker precedent); not tracked in git. Skipped
# when the binaries are already present.
native-binaries:
	if [ ! -f vendor/alundra-randomizer/build/alundra-randomizer ] || [ ! -f vendor/mkpsxiso/build/mkpsxiso ] || [ ! -f vendor/mkpsxiso/build/dumpsxiso ]; then \
		bash scripts/build-armhf-binaries.sh all; \
	fi
# Compiled ROM-discovery/ini builder (Go): fully static armv7 binary
# (GOARCH=arm GOARM=7 CGO_ENABLED=0 — no libc dependency, zero-toolchain
# cross-compile, no Docker). Replaces randomizerlaunchersetup.sh's 51 find
# tree walks with one parallel pass (~9x faster on a cold CIFS ROM set).
# Built once and shipped next to the launcher scripts; the binary is not
# tracked in git (native-binaries precedent). Skipped when already built.
romscan:
	if [ ! -f tools/romscan/romscan-armv7 ]; then \
		command -v go >/dev/null 2>&1 || { echo "ERROR: go toolchain required to build romscan (install Go >= 1.26, or provide tools/romscan/romscan-armv7)" >&2; exit 1; }; \
		cd tools/romscan && GOARCH=arm GOARM=7 CGO_ENABLED=0 go build -o romscan-armv7 . ; \
	fi
mbc:
	cd vendor/mbc && cc -static -o mbc mbc.c
taptorandomize: python-bundle native-binaries romscan prebake
	# Start clean so the target is re-runnable (mv/zip would otherwise
	# nest into a stale build/Scripts or update an old zip).
	rm -rf build/TapToRandomize build/Scripts build/TapToRandomize-$(VERSION).zip
	mkdir -p build/TapToRandomize && cp randomizerlauncher* build/TapToRandomize/
	# Compiled ROM-discovery builder, shipped next to the launcher scripts
	# (randomizerlauncher.sh prefers it over randomizerlaunchersetup.sh).
	cp tools/romscan/romscan-armv7 build/TapToRandomize/romscan
	mkdir -p build/TapToRandomize/randomizers/
	cp -R randomizers/* build/TapToRandomize/randomizers/
	cp -R vendor/dq3hf build/TapToRandomize/randomizers/
	cp -R vendor/cotm-randomizer build/TapToRandomize/randomizers/
	bash scripts/bundle-archipelago.sh vendor/ArchipelagoMiSTer build/TapToRandomize/randomizers/archipelago-0.6.8-MiSTerFPGA
	cp -R vendor/python-armhf build/TapToRandomize/randomizers/python-armhf
	if [ -d vendor/wheels-armhf ]; then cp -R vendor/wheels-armhf build/TapToRandomize/randomizers/wheels-armhf; fi
	cp -R vendor/actraiser-randomizer build/TapToRandomize/randomizers/
	cp -R vendor/ALttPDoorRandomizer build/TapToRandomize/randomizers/
	cp -R vendor/bof3_vast_violence build/TapToRandomize/randomizers/
	cp -R vendor/ffl2mp build/TapToRandomize/randomizers/
	cp -R vendor/fftrctcr build/TapToRandomize/randomizers/
	cp -R vendor/terrorwave build/TapToRandomize/randomizers/
	cp -R vendor/ffl3rando build/TapToRandomize/randomizers/
	cp -R vendor/GS-Randomizer build/TapToRandomize/randomizers/
	cp -R vendor/LADXR build/TapToRandomize/randomizers/
	cp -R vendor/MegamanRandomizer build/TapToRandomize/randomizers/
	cp -R vendor/mg-random build/TapToRandomize/randomizers/
	cp -R vendor/mn64rando build/TapToRandomize/randomizers/
	cp -R vendor/painsong build/TapToRandomize/randomizers/
	cp -R vendor/wb3rando build/TapToRandomize/randomizers/
	cp -R vendor/digimonrando build/TapToRandomize/randomizers/
	cp -R vendor/randstalker/build/ build/TapToRandomize/randomizers/
	mv build/TapToRandomize/randomizers/build build/TapToRandomize/randomizers/randstalker
	cp -R vendor/Sacred-Randomizer build/TapToRandomize/randomizers/
	# Alundra: assemble the runtime layout the binary expects (./tools/ + ./presets/
	# beside it), plus the pure-Python CHD extractor for the PSX chd input.
	mkdir -p build/TapToRandomize/randomizers/alundra/presets build/TapToRandomize/randomizers/alundra/tools
	cp vendor/alundra-randomizer/build/alundra-randomizer build/TapToRandomize/randomizers/alundra/
	cp vendor/mkpsxiso/build/mkpsxiso vendor/mkpsxiso/build/dumpsxiso build/TapToRandomize/randomizers/alundra/tools/
	cp vendor/alundra-randomizer/release_package/presets/default.json build/TapToRandomize/randomizers/alundra/presets/
	cp scripts/chd_extract.py build/TapToRandomize/randomizers/alundra/
	cp -R vendor/shadowrun-randomizer build/TapToRandomize/randomizers/
	cp vendor/mbc/mbc build/TapToRandomize/randomizers/
	# MiSTer-ready tree: dereference symlinks (raw.githubusercontent serves
	# symlink blobs as text) and drop host-generated __pycache__/*.pyc.
	bash scripts/normalize-bundle.sh build/TapToRandomize
	mv build/TapToRandomize build/Scripts
	cd build && zip -r TapToRandomize-$(VERSION).zip Scripts/
clean:
	cd vendor/dq3hf && make clean
	cd vendor/cotm-randomizer/Program && make clean
	rm -f vendor/mbc/mbc
	rm -Rf build

# Run the test suite (architecture-independent checks; see tests/run.sh).
test:
	bash tests/run.sh
