#!/usr/bin/env python3
"""Headless CLI driver for the Wonder Boy in Monster World randomizer.

dethwing's randomizer is built on Mode8fx's "Simple Randomizer Maker" (SRM),
whose patching engine (srm.py) is normally driven by a tkinter GUI. MiSTer has
no GUI, so this script stubs tkinter out, feeds the engine stand-in widgets, and
runs the randomize/generateRom/generateTextLog pipeline from the command line.

Usage:
    headless.py ROM.md [--seed SEED] [options...] [--no-log] [--outdir DIR]

Options pick one ruleset from each of the five binary pairs. Leaving a pair at
"random" (the default) leaves both rulesets unselected so SRM applies its
attribute-level defaults (e.g. a 50% chance for the Entrance Randomizer).

Seed handling:
  * A 7-character base-36 string is treated as a native SRM seed (its leading
    characters encode the ruleset choices, so --* flags are ignored).
  * Any other --seed text is hashed deterministically into the random part of
    the seed, so the same text always yields the same game.
  * With no --seed a random seed is generated.
"""

import argparse
import hashlib
import os
import random
import sys
import types

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)


# ---------------------------------------------------------------------------
# tkinter stub: srm.py imports tkinter at module load; MiSTer has no display.
# ---------------------------------------------------------------------------
class StringVar:
    """Minimal stand-in for tkinter.StringVar (only get/set are used)."""

    def __init__(self, value=""):
        self._value = str(value)

    def get(self):
        return self._value

    def set(self, value):
        self._value = str(value)


class _Tk:
    def withdraw(self):
        pass


def _stub_module(name, **attrs):
    mod = types.ModuleType(name)
    for key, val in attrs.items():
        setattr(mod, key, val)
    sys.modules[name] = mod
    return mod


_tkinter = _stub_module("tkinter", StringVar=StringVar, Tk=_Tk)
# Widget base classes referenced when the glade-generated GUI classes are defined
# at import time. They are never instantiated in headless mode; they just need
# to exist so the class statements don't raise.
for _widget in ("Button", "Checkbutton", "Combobox", "Entry", "Frame",
                "Label", "Menu", "Message", "Radiobutton", "Style", "Toplevel"):
    setattr(_tkinter, _widget, type(_widget, (), {}))
_tkinter.call = lambda *a, **k: None
_tkinter.ttk = _stub_module("tkinter.ttk")
_tkinter.filedialog = _stub_module(
    "tkinter.filedialog", askopenfilename=lambda **kw: ""
)
_tkinter.font = _stub_module("tkinter.font", Font=object)
_tkinter.messagebox = _stub_module(
    "tkinter.messagebox",
    showinfo=lambda *a, **k: None,
    showerror=lambda *a, **k: None,
)

# Importing srm pulls in classes.py and randomizer.py (Attributes/Rules/Rulesets).
import srm  # noqa: E402  (must follow the tkinter stub)


# The five option pairs, in SRM's Optional_Rulesets order, mapped to the index
# of the ruleset that enables each choice. Names are validated at runtime so a
# change in SRM's ruleset layout fails loudly instead of silently mis-selecting.
RULESET_CHOICES = {
    "entrance": {"on": (1, "Entrance Randomizer On"),
                 "off": (0, "Entrance Randomizer Off")},
    "initequip": {"on": (3, "Initial Equipment Randomizer On"),
                  "off": (2, "Initial Equipment Randomizer Off")},
    "inithearts": {"on": (5, "Initial Hearts Randomizer On"),
                   "off": (4, "Initial Hearts Randomizer Off")},
    "minheart": {"require": (6, "Require a minimum of 1 starting Heart"),
                 "none": (7, "No minimum starting Heart")},
    "biomeka": {"standard": (8, "Standard Biomeka Fight"),
                "easy": (9, "Easy Biomeka Fight")},
}


def build_ruleset_flags(args):
    names = [rs.name for rs in srm.Optional_Rulesets]
    n = len(names)
    # SRM's ruleset names carry embedded newlines from source formatting, so
    # compare with all whitespace stripped.
    norm = ["".join(nm.split()) for nm in names]
    # Sanity-check that the expected ruleset still sits at each mapped index.
    for choices in RULESET_CHOICES.values():
        for idx, name in choices.values():
            if idx >= n or norm[idx] != "".join(name.split()):
                raise SystemExit(
                    "SRM ruleset layout changed: expected %r at index %d." % (name, idx)
                )
    flags = [0] * n
    for group, choices in RULESET_CHOICES.items():
        sel = getattr(args, group)
        if sel != "random":
            flags[choices[sel][0]] = 1
    return flags, n


def build_seed_string(args, flags, n):
    string_len = srm.stringLen
    max_part = int("ZZZZZ", 36)  # 36^5 - 1, the random suffix's range
    settings_seed = srm.encodeSeed(flags, [1] * n, 36)[0]

    seed = (args.seed or "").strip()
    if seed and len(seed) == string_len and seed.isalnum():
        # Native SRM seed: validate the ruleset prefix decodes in range.
        prefix = seed[:-5]
        try:
            prefix_val = int(prefix, 36) if prefix else 0
        except ValueError:
            raise SystemExit("Seed prefix is not valid base-36.")
        if prefix_val > (2 ** n - 1):
            raise SystemExit("Seed prefix exceeds the ruleset range.")
        return seed.upper()

    if seed:
        # Arbitrary text: hash it deterministically into the random suffix.
        digest = int(hashlib.sha256(seed.encode("utf-8")).hexdigest(), 16)
        gen = digest % (max_part + 1)
    else:
        gen = random.randint(0, max_part)

    curr = settings_seed * (max_part + 1) + gen
    return str(srm.dec_to_base(curr, 36)).upper().zfill(string_len)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Headless Wonder Boy in Monster World randomizer (SRM driver)."
    )
    parser.add_argument("rom", help="Path to the Wonder Boy in Monster World ROM (.md).")
    parser.add_argument("--seed", help="Seed text, or a native 7-char SRM seed.")
    parser.add_argument("--entrance", choices=["on", "off", "random"], default="random",
                        help="Entrance Randomizer.")
    parser.add_argument("--initequip", choices=["on", "off", "random"], default="random",
                        help="Initial Equipment Randomizer.")
    parser.add_argument("--inithearts", choices=["on", "off", "random"], default="random",
                        help="Initial Hearts Randomizer.")
    parser.add_argument("--minheart", choices=["require", "none", "random"], default="random",
                        help="Require a minimum of 1 starting Heart.")
    parser.add_argument("--biomeka", choices=["standard", "easy", "random"], default="random",
                        help="Biomeka fight difficulty.")
    parser.add_argument("--no-log", action="store_true", help="Skip the spoiler log.")
    parser.add_argument("--outdir", help="Directory for outputs (default: ROM's directory).")
    args = parser.parse_args(argv)

    if not os.path.isfile(args.rom):
        print("Invalid ROM input: %s" % args.rom, file=sys.stderr)
        return 1

    # Normalize Rom_Name etc. into lists so generateTextLog names the spoiler
    # after the ROM instead of falling back to the generic "Log" prefix.
    srm.initRomInfoVars()

    flags, n = build_ruleset_flags(args)
    seed_string = build_seed_string(args, flags, n)

    # Feed the engine its stand-in widgets and output location.
    outdir = args.outdir or os.path.dirname(os.path.abspath(args.rom))
    if not os.path.isdir(outdir):
        os.makedirs(outdir)
    srm.outputFolder = outdir
    srm.optionalRulesetsList = [
        (rs.name, flags[i]) for i, rs in enumerate(srm.Optional_Rulesets)
    ]
    srm.sourceRoms = [StringVar(args.rom)]
    srm.numSeeds = StringVar("1")
    srm.useSeed = StringVar("1")
    srm.seedInput = StringVar(seed_string)
    srm.generateLog = StringVar("0" if args.no_log else "1")

    ok, msg = srm.randomize()
    if not ok:
        print(msg, file=sys.stderr)
        return 1

    rom_base, rom_ext = os.path.splitext(os.path.basename(args.rom))
    out_rom = os.path.join(outdir, rom_base + "-" + seed_string + rom_ext)
    out_log = os.path.join(outdir, rom_base + "-" + seed_string + ".txt")
    print("Seed: %s" % seed_string)
    print("ROM: %s" % out_rom)
    print("Log: %s" % (out_log if not args.no_log else "(disabled)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
