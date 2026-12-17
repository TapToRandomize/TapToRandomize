#!/usr/bin/env bash
#
# TapToRandomize test suite.
#
# Runs on any host (this repo is built for MiSTer's armhf target, but most of
# the logic here is architecture-independent and can be validated on x86).
# Checks that need aarch64/armhf execution or a network download are skipped
# unless their inputs are present, so the suite is safe to run in CI on a bare
# runner and locally on a build machine.
#
# Usage:
#   bash tests/run.sh                 # run everything whose inputs exist
#   TAPTO_VERIFY_SHA=1 bash tests/run.sh   # additionally re-download the
#                                          # bundled CPython and verify its
#                                          # sha256 pin against fetch-python.sh
#
# Exit status: 0 if every non-skipped check passed, 1 otherwise.

set -uo pipefail

RepoRoot="$(cd "$(dirname "$0")/.." && pwd)"
cd "$RepoRoot"

PASS=0
FAIL=0
SKIP=0
FAILED_NAMES=()

pass() { PASS=$((PASS+1)); printf '  \033[32mPASS\033[0m  %s\n' "$1"; }
fail() { FAIL=$((FAIL+1)); FAILED_NAMES+=("$1"); printf '  \033[31mFAIL\033[0m  %s\n' "$1"; }
skip() { SKIP=$((SKIP+1)); printf '  \033[33mSKIP\033[0m  %s (%s)\n' "$1" "$2"; }

section() { printf '\n== %s ==\n' "$1"; }

# ---------------------------------------------------------------------------
# 1. Shell lint: shellcheck at error severity (structural bugs only).
# ---------------------------------------------------------------------------
section "Shell lint (shellcheck -S error)"
SHELL_FILES=(randomizerlauncher.sh randomizerlaunchersetup.sh setup_build_environment.sh scripts/*.sh)
if command -v shellcheck >/dev/null 2>&1; then
    SC=shellcheck
elif [ -x /tmp/opencode/shellcheck-v0.10.0/shellcheck ]; then
    SC=/tmp/opencode/shellcheck-v0.10.0/shellcheck
else
    SC=""
fi
if [ -n "$SC" ]; then
    for f in "${SHELL_FILES[@]}"; do
        [ -f "$f" ] || { skip "shellcheck $f" "missing"; continue; }
        if "$SC" -S error "$f" >/dev/null 2>&1; then
            pass "shellcheck $f"
        else
            fail "shellcheck $f"
            "$SC" -S error "$f" 2>&1 | head -20
        fi
    done
else
    skip "shellcheck (all)" "shellcheck not installed"
fi

# ---------------------------------------------------------------------------
# 2. Shell syntax: bash -n on every shell script.
# ---------------------------------------------------------------------------
section "Shell syntax (bash -n)"
for f in "${SHELL_FILES[@]}"; do
    [ -f "$f" ] || { skip "bash -n $f" "missing"; continue; }
    if bash -n "$f" 2>/dev/null; then
        pass "bash -n $f"
    else
        fail "bash -n $f"
        bash -n "$f" 2>&1 | head -10
    fi
done

# ---------------------------------------------------------------------------
# 3. Python compile: repo-owned Python + bundled Archipelago entry points.
# ---------------------------------------------------------------------------
section "Python compile (py_compile)"
PYHOST="$(command -v python3 || command -v python || true)"
if [ -z "$PYHOST" ]; then
    skip "py_compile (all)" "no host python3"
else
    REPO_PY=(scripts/make-dbjson.py scripts/chd_extract.py randomizers/yamlupdater.py)
    for f in "${REPO_PY[@]}"; do
        [ -f "$f" ] || { skip "py_compile $f" "missing"; continue; }
        if "$PYHOST" -m py_compile "$f" 2>/dev/null; then
            pass "py_compile $f"
        else
            fail "py_compile $f"
        fi
    done
    # Archipelago source entry points (only if the submodule is present).
    if [ -d vendor/ArchipelagoMiSTer ]; then
        for f in vendor/ArchipelagoMiSTer/Generate.py vendor/ArchipelagoMiSTer/Patch.py; do
            [ -f "$f" ] || { skip "py_compile $f" "missing"; continue; }
            if "$PYHOST" -m py_compile "$f" 2>/dev/null; then
                pass "py_compile $f"
            else
                fail "py_compile $f"
            fi
        done
    else
        skip "py_compile Archipelago entry points" "vendor/ArchipelagoMiSTer not present"
    fi
    # Sacred standalone CLI entry points (only if the submodule is present).
    if [ -d vendor/Sacred-Randomizer ]; then
        for f in vendor/Sacred-Randomizer/fe8_randomizer.py vendor/Sacred-Randomizer/fe8/cli.py vendor/Sacred-Randomizer/fe8/randomizer.py; do
            [ -f "$f" ] || { skip "py_compile $f" "missing"; continue; }
            if "$PYHOST" -m py_compile "$f" 2>/dev/null; then
                pass "py_compile $f"
            else
                fail "py_compile $f"
            fi
        done
    else
        skip "py_compile Sacred entry points" "vendor/Sacred-Randomizer not present"
    fi
fi

# ---------------------------------------------------------------------------
# 4. Archipelago bundling: ModuleUpdate neutralisation patch actually applies.
#    Structural (marker present) + behavioural (update_ran stays True).
# ---------------------------------------------------------------------------
section "Archipelago bundle (ModuleUpdate patch)"
if [ ! -d vendor/ArchipelagoMiSTer ] || ! command -v rsync >/dev/null 2>&1; then
    skip "bundle-archipelago ModuleUpdate patch" "vendor/ArchipelagoMiSTer or rsync missing"
else
    TMP="$(mktemp -d "${TMPDIR:-/tmp}/tapto-bundle.XXXXXX")"
    if bash scripts/bundle-archipelago.sh vendor/ArchipelagoMiSTer "$TMP/ap" >/dev/null 2>&1; then
        MU="$TMP/ap/ModuleUpdate.py"
        if grep -q 'TapToRandomize: deps pre-installed by launcher' "$MU" 2>/dev/null; then
            pass "ModuleUpdate sed marker applied"
        else
            fail "ModuleUpdate sed marker applied"
        fi
        # Behavioural: importing the patched module must leave update_ran True
        # (so the worlds-requirements scan and update() are no-ops).
        # ModuleUpdate hard-gates the interpreter at import time (it supports
        # 3.11 through 3.13 and raises otherwise), so use a Python inside that
        # window; skip when the host has none (e.g. python3 is 3.14+).
        MU_PY="$PYHOST"
        if [ -n "$MU_PY" ] && ! "$MU_PY" -c 'import sys; sys.exit(0 if (3, 11, 0) <= sys.version_info < (3, 14, 0) else 1)' 2>/dev/null; then
            for cand in python3.13 python3.12 python3.11; do
                if command -v "$cand" >/dev/null 2>&1; then
                    MU_PY="$(command -v "$cand")"
                    break
                fi
            done
        fi
        if [ -z "$MU_PY" ] || ! "$MU_PY" -c 'import sys; sys.exit(0 if (3, 11, 0) <= sys.version_info < (3, 14, 0) else 1)' 2>/dev/null; then
            skip "patched ModuleUpdate.update_ran is True" "no Python 3.11-3.13 on this host (ModuleUpdate import gate)"
        elif "$MU_PY" -c "import sys; sys.path.insert(0, '$TMP/ap'); import ModuleUpdate; sys.exit(0 if ModuleUpdate.update_ran else 1)" 2>/dev/null; then
            pass "patched ModuleUpdate.update_ran is True"
        else
            fail "patched ModuleUpdate.update_ran is True"
        fi
    else
        fail "bundle-archipelago.sh ran"
    fi
    rm -rf "$TMP"
fi

# ---------------------------------------------------------------------------
# 4b. Bundle normalization: symlinks dereferenced, host bytecode dropped.
#    MiSTer fetches dist files via raw.githubusercontent, which serves symlink
#    blobs as plain text -- the tree must be self-contained.
# ---------------------------------------------------------------------------
section "Bundle normalization (symlinks + bytecode)"
if [ ! -f scripts/normalize-bundle.sh ]; then
    skip "normalize-bundle.sh checks" "script missing"
else
    TMP="$(mktemp -d "${TMPDIR:-/tmp}/tapto-normalize.XXXXXX")"
    mkdir -p "$TMP/tree/__pycache__" "$TMP/tree/dirtarget"
    echo "payload" > "$TMP/tree/target.txt"
    ln -s target.txt "$TMP/tree/link.txt"
    echo "inner" > "$TMP/tree/dirtarget/inner.txt"
    ln -s dirtarget "$TMP/tree/dirlink"
    echo "bytecode" > "$TMP/tree/mod.pyc"
    echo "cached" > "$TMP/tree/__pycache__/mod.cpython-312.pyc"
    if bash scripts/normalize-bundle.sh "$TMP/tree" >/dev/null 2>&1 \
        && [ ! -L "$TMP/tree/link.txt" ] && [ ! -L "$TMP/tree/dirlink" ] \
        && [ "$(cat "$TMP/tree/link.txt" 2>/dev/null)" = "payload" ] \
        && [ -f "$TMP/tree/dirlink/inner.txt" ] \
        && [ ! -d "$TMP/tree/__pycache__" ] && [ ! -f "$TMP/tree/mod.pyc" ]; then
        pass "normalize-bundle dereferences symlinks and drops bytecode"
    else
        fail "normalize-bundle dereferences symlinks and drops bytecode"
    fi
    rm -rf "$TMP"
fi

# ---------------------------------------------------------------------------
# 5. Bundled Python: present + correct ELF arch (armhf / 32-bit ARM).
# ---------------------------------------------------------------------------
section "Bundled Python (armhf ELF)"
BUNDLE_PY="vendor/python-armhf/bin/python3.12"
if [ ! -f "$BUNDLE_PY" ]; then
    skip "bundled python arch" "vendor/python-armhf not fetched (run: make python-bundle)"
elif command -v file >/dev/null 2>&1; then
    if file "$BUNDLE_PY" 2>/dev/null | grep -q "ELF 32-bit.*ARM"; then
        pass "bundled python is 32-bit ARM ELF"
    else
        fail "bundled python is 32-bit ARM ELF"
        file "$BUNDLE_PY" 2>/dev/null
    fi
    if command -v readelf >/dev/null 2>&1 && \
       readelf -l "$BUNDLE_PY" 2>/dev/null | grep -q "ld-linux-armhf.so.3"; then
        pass "bundled python uses armhf loader"
    else
        fail "bundled python uses armhf loader"
    fi
else
    skip "bundled python arch" "file/readelf unavailable"
fi

# ---------------------------------------------------------------------------
# 6. Bundled Python sha256 pin (opt-in: re-downloads the tarball).
# ---------------------------------------------------------------------------
section "Bundled Python sha256 pin"
if [ "${TAPTO_VERIFY_SHA:-0}" != "1" ]; then
    skip "sha256 pin verification" "set TAPTO_VERIFY_SHA=1 to enable"
else
    PIN="$(sed -n 's/^SHA256="\([0-9a-f]*\)".*/\1/p' scripts/fetch-python.sh)"
    ASSET="$(sed -n 's/^ASSET="\([^"]*\)"/\1/p' scripts/fetch-python.sh | sed "s/\${PY_VER}/3.12.16/; s/\${RELEASE_TAG}/20261211/")"
    URL="https://github.com/astral-sh/python-build-standalone/releases/download/20261211/$ASSET"
    TMP="$(mktemp -d "${TMPDIR:-/tmp}/tapto-sha.XXXXXX")"
    if curl -fL --retry 2 -o "$TMP/a.tar.gz" "$URL" 2>/dev/null; then
        GOT="$(sha256sum "$TMP/a.tar.gz" | awk '{print $1}')"
        if [ "$GOT" = "$PIN" ]; then
            pass "sha256 pin matches downloaded tarball"
        else
            fail "sha256 pin matches downloaded tarball (got $GOT, want $PIN)"
        fi
    else
        fail "sha256 pin: download failed"
    fi
    rm -rf "$TMP"
fi

# ---------------------------------------------------------------------------
# 7. Makefile: VERSION resolves from a git tag; build dry-run is coherent.
# ---------------------------------------------------------------------------
section "Makefile (VERSION + dry-run)"
if ! command -v make >/dev/null 2>&1; then
    skip "Makefile checks" "make not installed"
else
    # Capture the dry-run once; grepping a live pipe races with the suite's
    # pipefail (grep -q exits on first match, make then dies on SIGPIPE).
    MAKE_DRYRUN="$(make -n taptorandomize 2>/dev/null || true)"
    # VERSION derives from the nearest reachable git tag. A tagless checkout
    # (some CI configs) has no tag; that is the documented "dev" fallback, so
    # skip rather than fail. When a tag IS reachable the version must be numeric.
    DESCRIBE="$(git describe --tags --abbrev=0 2>/dev/null || true)"
    if [ -z "$DESCRIBE" ]; then
        skip "Makefile VERSION resolves" "no git tag reachable (dev fallback)"
    else
        TAGVER="$(grep -oE 'TapToRandomize-[0-9][0-9.]*\.zip' <<< "$MAKE_DRYRUN" | head -1)"
        if [ -n "$TAGVER" ]; then
            pass "Makefile VERSION resolves ($TAGVER)"
        else
            fail "Makefile VERSION resolves (tag $DESCRIBE reachable but VERSION not numeric)"
        fi
    fi
    if grep -q "python-armhf" <<< "$MAKE_DRYRUN"; then
        pass "Makefile references python-armhf bundle"
    else
        fail "Makefile references python-armhf bundle"
    fi
    if grep -q "Sacred-Randomizer" <<< "$MAKE_DRYRUN"; then
        pass "Makefile copies Sacred-Randomizer into build"
    else
        fail "Makefile copies Sacred-Randomizer into build"
    fi
    if grep -q "randomizers/alundra" <<< "$MAKE_DRYRUN"; then
        pass "Makefile assembles alundra bundle layout"
    else
        fail "Makefile assembles alundra bundle layout"
    fi
    if grep -q "romscan-armv7" <<< "$MAKE_DRYRUN"; then
        pass "Makefile builds+bundles romscan armv7 binary"
    else
        fail "Makefile builds+bundles romscan armv7 binary"
    fi
fi

# ---------------------------------------------------------------------------
# 8. db.json generator: produces a valid schema against the dist repo.
# ---------------------------------------------------------------------------
section "db.json generator (make-dbjson.py)"
DIST="${TAPTO_DIST:-/home/akerasi/workspace/TapToRandomizeDist}"
if [ -z "$PYHOST" ] || [ ! -d "$DIST/Scripts" ]; then
    skip "make-dbjson.py schema" "dist repo or host python missing"
else
    TMP="$(mktemp -d "${TMPDIR:-/tmp}/tapto-db.XXXXXX")"
    if "$PYHOST" scripts/make-dbjson.py "$DIST" --out "$TMP/db.json" >/dev/null 2>&1; then
        if "$PYHOST" - "$TMP/db.json" <<'PY' 2>/dev/null
import json, sys
d = json.load(open(sys.argv[1]))
need = {"base_files_url","db_id","db_url","files","folders","tag_dictionary","timestamp"}
missing = need - set(d)
assert not missing, f"missing keys: {missing}"
assert d["tag_dictionary"] == {"essential":17,"randomizers":18,"scripts":16}
assert len(d["files"]) > 0 and len(d["folders"]) > 0
PY
        then
            pass "make-dbjson.py produced valid schema"
        else
            fail "make-dbjson.py produced valid schema"
        fi
    else
        fail "make-dbjson.py ran"
    fi
    rm -rf "$TMP"
fi

# ---------------------------------------------------------------------------
# 9. Wheel bundling: build-wheels.sh arch guard + Makefile wiring.
# ---------------------------------------------------------------------------
section "Wheel bundling"
if [ -f scripts/build-wheels.sh ] && [ -f scripts/wheel-pkgs.txt ]; then
    # The package list must be fully parsed (guards the read loop dropping a
    # final line when the file has no trailing newline).
    npkgs=0
    while IFS= read -r line || [ -n "$line" ]; do
        line="${line%%#*}"; line="${line// }"
        [ -n "$line" ] && npkgs=$((npkgs+1))
    done < scripts/wheel-pkgs.txt
    if [ "$npkgs" -ge 4 ] && grep -q '^pyevermizer$' scripts/wheel-pkgs.txt && grep -q '^zstandard$' scripts/wheel-pkgs.txt; then
        pass "wheel-pkgs.txt lists 4 packages (incl. pyevermizer, zstandard)"
    else
        fail "wheel-pkgs.txt lists 4 packages (incl. pyevermizer, zstandard)"
    fi
    # On a non-32-bit-ARM host the native script must refuse (wrong arch).
    if [ "$(uname -m)" != "armv7l" ]; then
        if bash scripts/build-wheels.sh >/dev/null 2>&1; then
            fail "build-wheels.sh refuses on non-arm host"
        else
            pass "build-wheels.sh refuses on non-arm host"
        fi
    else
        skip "build-wheels.sh arch guard" "on armv7l (would build natively)"
    fi
    if command -v make >/dev/null 2>&1 && grep -q "wheels-armhf" <<< "$(make -n taptorandomize 2>/dev/null || true)"; then
        pass "Makefile copies wheels-armhf into build"
    else
        fail "Makefile copies wheels-armhf into build"
    fi
else
    skip "wheel bundling" "build-wheels.sh or wheel-pkgs.txt missing"
fi

# ---------------------------------------------------------------------------
# 9b. Vendored wheels (zilliandomizer): structural check + opt-in build.
# ---------------------------------------------------------------------------
section "Vendored wheels (zilliandomizer)"
if [ ! -f scripts/wheel-vendored.txt ]; then
    skip "vendored wheels" "wheel-vendored.txt missing"
elif ! grep -q 'zilliandomizer' scripts/wheel-vendored.txt; then
    fail "wheel-vendored.txt lists zilliandomizer"
elif [ ! -f vendor/zilliandomizer/src/zilliandomizer/__init__.py ]; then
    skip "zilliandomizer submodule source" "vendor/zilliandomizer not initialized (git submodule update --init vendor/zilliandomizer)"
else
    pass "zilliandomizer submodule source present"
    if [ "${TAPTO_VENDORED_WHEELS:-0}" = "1" ]; then
        if bash scripts/build-vendored-wheels.sh >/dev/null 2>&1 && compgen -G "vendor/wheels-armhf/zilliandomizer-*.whl" >/dev/null; then
            pass "build-vendored-wheels.sh produced zilliandomizer wheel"
        else
            fail "build-vendored-wheels.sh produced zilliandomizer wheel"
        fi
    else
        skip "vendored wheel build" "set TAPTO_VENDORED_WHEELS=1 to enable"
    fi
fi

# ---------------------------------------------------------------------------
# 9b2. Abyssonym-family vendor sources: terrorwave + ffl3rando present, and
#    their pinned randomtools expose the custom_difficulty kwarg their
#    randomizer.py calls (an older pin would crash at runtime).
# ---------------------------------------------------------------------------
section "Abyssonym vendor sources (terrorwave, ffl3rando)"
if [ ! -f vendor/terrorwave/randomizer.py ]; then
    skip "terrorwave submodule source" "vendor/terrorwave not initialized (git submodule update --init --recursive vendor/terrorwave)"
elif [ ! -f vendor/ffl3rando/randomizer.py ]; then
    skip "ffl3rando submodule source" "vendor/ffl3rando not initialized (git submodule update --init --recursive vendor/ffl3rando)"
elif ! grep -q 'custom_difficulty' vendor/terrorwave/randomtools/interface.py; then
    fail "terrorwave randomtools pin supports custom_difficulty"
elif ! grep -q 'custom_difficulty' vendor/ffl3rando/randomtools/interface.py; then
    fail "ffl3rando randomtools pin supports custom_difficulty"
else
    pass "terrorwave submodule source present"
    pass "ffl3rando submodule source present"
    pass "terrorwave randomtools custom_difficulty supported"
    pass "ffl3rando randomtools custom_difficulty supported"
fi

# ---------------------------------------------------------------------------
# 9d. Standalone native randomizers (Sacred, alundra): vendored sources plus
#     the prebuilt armhf binaries the bundle copies (opt-in: the ELF checks
#     skip until scripts/build-armhf-binaries.sh has produced them).
# ---------------------------------------------------------------------------
section "Standalone native randomizers (Sacred, alundra)"
# Sacred: pure-Python CLI wrapper + the bundled config defaults.
if [ -f vendor/Sacred-Randomizer/fe8_randomizer.py ] && [ -f vendor/Sacred-Randomizer/config.yaml ]; then
    pass "Sacred-Randomizer vendored (CLI wrapper + config.yaml)"
else
    skip "Sacred-Randomizer vendored" "vendor/Sacred-Randomizer not present"
fi
# Alundra: vendored source + the default preset the launcher seed-bakes.
if [ -f vendor/alundra-randomizer/src/main.cpp ] && [ -f vendor/alundra-randomizer/release_package/presets/default.json ]; then
    pass "alundra-randomizer vendored (source + default preset)"
else
    skip "alundra-randomizer vendored" "vendor/alundra-randomizer not present"
fi
# armhf ELF checks on the prebuilt binaries, only when they exist.
if [ -f vendor/alundra-randomizer/build/alundra-randomizer ] && command -v file >/dev/null 2>&1; then
    if file vendor/alundra-randomizer/build/alundra-randomizer 2>/dev/null | grep -q "ARM, EABI5"; then
        pass "alundra-randomizer binary is armhf ELF"
    else
        fail "alundra-randomizer binary is armhf ELF"
        file vendor/alundra-randomizer/build/alundra-randomizer 2>/dev/null
    fi
else
    skip "alundra-randomizer armhf ELF" "binary not built (run: make native-binaries)"
fi
if [ -f vendor/mkpsxiso/build/mkpsxiso ] && [ -f vendor/mkpsxiso/build/dumpsxiso ] && command -v file >/dev/null 2>&1; then
    natarm=1
    for b in vendor/mkpsxiso/build/mkpsxiso vendor/mkpsxiso/build/dumpsxiso; do
        file "$b" 2>/dev/null | grep -q "ARM, EABI5" || natarm=0
    done
    if [ "$natarm" -eq 1 ]; then
        pass "mkpsxiso/dumpsxiso binaries are armhf ELF"
    else
        fail "mkpsxiso/dumpsxiso binaries are armhf ELF"
    fi
else
    skip "mkpsxiso/dumpsxiso armhf ELF" "binaries not built (run: make native-binaries)"
fi

# ---------------------------------------------------------------------------
# 9c. Launcher wiring consistency: every menu entry must be dispatchable.
#    Guards against half-wired worlds -- a function present but missing a
#    menu or CLI dispatch case (the class of bug that briefly left Pokemon
#    Emerald unselectable, and left mlss host-configured but unwired).
# ---------------------------------------------------------------------------
section "Launcher wiring consistency"
if [ ! -f randomizerlauncher.sh ]; then
    skip "launcher wiring consistency" "randomizerlauncher.sh missing"
else
    # Menu entries live in the items=( ... ) array: one "key \"desc\"" per
    # line, closing on the last entry line (which ends with ")"). Parse with
    # awk -- a sed range mis-terminates on the closing paren.
    mapfile -t MENU_KEYS < <(awk '
        /items=\(/ { inmenu=1 }
        inmenu {
            line=$0
            sub(/^ *items=\(/, "", line)
            split(line, a, " ")
            if (a[1] ~ /^[A-Za-z0-9_-]+$/) print a[1]
            if ($0 ~ /"\)[ \t]*$/) inmenu=0
        }' randomizerlauncher.sh)
    bad=()
    for key in "${MENU_KEYS[@]}"; do
        funcs=$(grep -cE "^${key}\(\)\{" randomizerlauncher.sh)
        dispatches=$(grep -cE "^\s*${key}\) ${key} ;;" randomizerlauncher.sh)
        if [ "$funcs" -lt 1 ] || [ "$dispatches" -lt 2 ]; then
            bad+=("$key functions=$funcs dispatches=$dispatches")
        fi
    done
    if [ ${#bad[@]} -eq 0 ] && [ "${#MENU_KEYS[@]}" -ge 20 ]; then
        pass "all ${#MENU_KEYS[@]} menu entries have function + both dispatches"
    elif [ ${#bad[@]} -gt 0 ]; then
        fail "launcher wiring consistency"
        printf '    %s\n' "${bad[@]}"
    else
        skip "launcher wiring consistency" "menu parse produced no keys"
    fi
fi

# ---------------------------------------------------------------------------
# 9e. romscan builder (Go): unit tests on any host + armv7 static-ELF check
#     when the binary is built. The builder replaces randomizerlaunchersetup.sh
#     for ROM discovery / ini emission; parity against the bash setup is
#     verified on a real MiSTer (opt-in, see docs/1.0-speed-plan.md).
# ---------------------------------------------------------------------------
section "romscan builder (Go)"
if command -v go >/dev/null 2>&1 && [ -d tools/romscan ]; then
    if (cd tools/romscan && go test ./... >/dev/null 2>&1); then
        pass "romscan go test ./..."
    else
        fail "romscan go test ./..."
        (cd tools/romscan && go test ./... 2>&1 | head -20)
    fi
    if (cd tools/romscan && go vet ./... >/dev/null 2>&1); then
        pass "romscan go vet"
    else
        fail "romscan go vet"
        (cd tools/romscan && go vet ./... 2>&1 | head -10)
    fi
else
    skip "romscan go tests" "go toolchain or tools/romscan missing"
fi
if [ -f tools/romscan/romscan-armv7 ] && command -v file >/dev/null 2>&1; then
    if file tools/romscan/romscan-armv7 2>/dev/null | grep -q "ARM, EABI5" &&
       file tools/romscan/romscan-armv7 2>/dev/null | grep -q "statically linked"; then
        pass "romscan-armv7 is a static armhf ELF"
    else
        fail "romscan-armv7 is a static armhf ELF"
    fi
else
    skip "romscan-armv7 static ELF" "binary not built (run: make romscan)"
fi

# ---------------------------------------------------------------------------
# 9f. Pre-baked runtime deps (Phase B): the launcher must never run pip at
#     runtime; every dependency ships unpacked in the bundled interpreter's
#     site-packages (scripts/prebake-python-deps.sh), picked up by the venvs
#     via --system-site-packages. Structural checks always; the re-bake is
#     opt-in (network) via TAPTO_PREBAKE=1.
# ---------------------------------------------------------------------------
section "Pre-baked runtime deps (no runtime pip)"
if [ ! -f scripts/prebake-python-deps.sh ]; then
    skip "pre-bake script" "scripts/prebake-python-deps.sh missing"
else
    pass "pre-bake script present"
    if command -v make >/dev/null 2>&1 && grep -q "prebake-python-deps.sh" <<< "$(make -n taptorandomize 2>/dev/null || true)"; then
        pass "Makefile runs prebake before bundling"
    else
        fail "Makefile runs prebake before bundling"
    fi
fi
if [ -f randomizerlauncher.sh ]; then
    if grep -qE "pip install" randomizerlauncher.sh; then
        fail "launcher has no runtime pip install"
    else
        pass "launcher has no runtime pip install"
    fi
    if grep -q -- "-m venv --system-site-packages" randomizerlauncher.sh; then
        pass "launcher venvs use --system-site-packages"
    else
        fail "launcher venvs use --system-site-packages"
    fi
fi
# The baked site-packages: every dep the launcher previously pip-installed must
# be present as an unpacked wheel (dir or module file), plus the local
# armhf-wheel deps (PyYAML, bsdiff4, pyevermizer, zilliandomizer, zstandard).
if [ -f vendor/python-armhf/.prebake-ok ]; then
    SP="vendor/python-armhf/lib/python3.12/site-packages"
    missing=0
    for p in yaml zstandard bsdiff4 pyevermizer zilliandomizer websockets jinja2 \
             hjson sj_rando bps aioconsole requests setuptools colorama orjson \
             jellyfish schema platformdirs certifi typing_extensions pathspec \
             aenum fast_enum markupsafe idna urllib3 charset_normalizer; do
        # Pure-python wheels may install a single module file (typing_extensions.py).
        [ -e "$SP/$p" ] || [ -e "$SP/$p.py" ] || { missing=1; echo "    missing: $p" >&2; }
    done
    if [ "$missing" -eq 0 ]; then
        pass "site-packages bake covers all runtime deps"
    else
        fail "site-packages bake covers all runtime deps"
    fi
    if [ "${TAPTO_PREBAKE:-0}" = "1" ]; then
        rm -f vendor/python-armhf/.prebake-ok
        if bash scripts/prebake-python-deps.sh >/dev/null 2>&1 && [ -f vendor/python-armhf/.prebake-ok ]; then
            pass "prebake re-bake (opt-in) restores marker"
        else
            fail "prebake re-bake (opt-in) restores marker"
        fi
    else
        skip "prebake re-bake" "set TAPTO_PREBAKE=1 to enable (network)"
    fi
else
    skip "site-packages bake" "not baked (run: make prebake)"
fi

# ---------------------------------------------------------------------------
# 10. Docker cross-compile route (opt-in: TAPTO_DOCKER_WHEELS=1). Builds the
# armhf wheels under linux/arm/v7 QEMU and checks their platform tag.
# ---------------------------------------------------------------------------
section "Docker cross-compile wheels (opt-in)"
if [ "${TAPTO_DOCKER_WHEELS:-0}" = "1" ]; then
    if ! command -v docker >/dev/null 2>&1; then
        fail "docker not found (TAPTO_DOCKER_WHEELS=1)"
    elif [ ! -e /proc/sys/fs/binfmt_misc/qemu-arm ]; then
        fail "arm binfmt not registered (docker run --rm --privileged multiarch/qemu-user-static --reset -p yes)"
    elif bash scripts/build-wheels-docker.sh >/dev/null 2>&1; then
        missing=0
        while IFS= read -r line || [ -n "$line" ]; do
            line="${line%%#*}"; line="${line// }"
            [ -n "$line" ] || continue
            compgen -G "vendor/wheels-armhf/${line,,}-*.whl" >/dev/null || missing=1
        done < scripts/wheel-pkgs.txt
        if [ "$missing" -eq 0 ]; then
            pass "Docker cross-compiled armhf wheels for all listed packages"
        else
            fail "Docker build missing a wheel for some listed package"
        fi
    else
        fail "build-wheels-docker.sh failed"
    fi
else
    skip "Docker cross-compile wheels" "set TAPTO_DOCKER_WHEELS=1 to enable"
fi

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
printf '\n== summary ==\n'
printf '  passed: %d   failed: %d   skipped: %d\n' "$PASS" "$FAIL" "$SKIP"
if [ "$FAIL" -gt 0 ]; then
    printf '  failed checks:\n'
    for n in "${FAILED_NAMES[@]}"; do printf '    - %s\n' "$n"; done
    exit 1
fi
printf '  all non-skipped checks passed.\n'
exit 0
