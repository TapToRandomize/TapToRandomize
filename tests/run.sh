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
    REPO_PY=(scripts/make-dbjson.py randomizers/yamlupdater.py)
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
        if [ -n "$PYHOST" ]; then
            if "$PYHOST" -c "import sys; sys.path.insert(0, '$TMP/ap'); import ModuleUpdate; sys.exit(0 if ModuleUpdate.update_ran else 1)" 2>/dev/null; then
                pass "patched ModuleUpdate.update_ran is True"
            else
                fail "patched ModuleUpdate.update_ran is True"
            fi
        fi
    else
        fail "bundle-archipelago.sh ran"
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
if command -v make >/dev/null 2>&1; then
    TAGVER="$(make -n taptorandomize 2>/dev/null | grep -oE 'TapToRandomize-[0-9][0-9.]*\.zip' | head -1)"
    if [ -n "$TAGVER" ]; then
        pass "Makefile VERSION resolves ($TAGVER)"
    else
        fail "Makefile VERSION resolves"
    fi
    if make -n taptorandomize 2>/dev/null | grep -q "python-armhf"; then
        pass "Makefile references python-armhf bundle"
    else
        fail "Makefile references python-armhf bundle"
    fi
else
    skip "Makefile checks" "make not installed"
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
if [ -f scripts/build-wheels.sh ]; then
    # On a non-32-bit-ARM host the script must refuse (wheels would be wrong arch).
    if [ "$(uname -m)" != "armv7l" ]; then
        if bash scripts/build-wheels.sh >/dev/null 2>&1; then
            fail "build-wheels.sh refuses on non-arm host"
        else
            pass "build-wheels.sh refuses on non-arm host"
        fi
    else
        skip "build-wheels.sh arch guard" "on armv7l (would actually build wheels)"
    fi
    if command -v make >/dev/null 2>&1 && make -n taptorandomize 2>/dev/null | grep -q "wheels-armhf"; then
        pass "Makefile copies wheels-armhf into build"
    else
        fail "Makefile copies wheels-armhf into build"
    fi
else
    skip "wheel bundling" "scripts/build-wheels.sh missing"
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
