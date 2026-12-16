#!/usr/bin/env python3
"""Extract the emit/discovery catalog from randomizerlaunchersetup.sh.

Parses the bash setup script line-by-line (linearly, preserving output
order) and emits a Go source file (tools/romscan/catalog.go) containing
an ordered op list for both ini files. The Go runtime interprets the ops.

Regenerate when randomizerlaunchersetup.sh changes:

    python3 tools/romscan/gen_catalog.py randomizerlaunchersetup.sh \
        > tools/romscan/catalog.go
"""
import re
import sys

INI = "randomizerlauncher.ini"
YAML = "randomizerlauncheryaml.ini"

RE_ECHO_APPEND = re.compile(r'^echo "(.*)" >> (randomizerlauncher\.ini|randomizerlauncheryaml\.ini)\s*$')
RE_ECHO_TRUNC = re.compile(r'^echo "(.*)" > (randomizerlauncher\.ini|randomizerlauncheryaml\.ini)\s*$')
RE_HASH = re.compile(r'^rom_hash="(.*)"\s*$')
RE_PATTERN = re.compile(r'^rom_filename_pattern="(.*)"\s*$')
RE_BASEPATH = re.compile(r'^rom_base_path="\$(\w+)/\$(\w+)/"\s*$')
RE_BASEPATH_INIT = re.compile(r'^rom_base_path="(?!\$)[^"]*"\s*$')
RE_LOCATE = re.compile(r'^locate_rom(_yaml)?\s*$')
RE_FUNC_DEF = re.compile(r'^locate_rom(_yaml)?\(\)\s*\{$')
RE_FOUND_RESET = re.compile(r'^found_rom_path=""\s*$')
RE_BASEDIR_ASSIGN = re.compile(
    r'^Base(\w+)Dir=\$\(randomizers/mbc list_rom_for (\S+)(.*?)\)\s*$')
RE_BASEDIR_ECHO = re.compile(r'^echo "(Base\w+Dir)=\$Base\w+Dir" >> (randomizerlauncher\.ini)\s*$')
RE_GENESIS_IF = re.compile(r'^if \[ "\$BaseGenesisDir" == "" \]; then\s*$')
RE_RETRY_IF = re.compile(r'^if \[ -z "\$found_rom_path" \]; then\s*$')
RE_FI = re.compile(r'^fi\s*$')
RE_MV = re.compile(r'^mv (\S+) (\S+)\s*$')
RE_CONST_ASSIGN = re.compile(r'^(\w+)=([^$]*)\s*$')
RE_FOUND_ECHO = re.compile(
    r'^echo "(\w+)=\$found_rom_path" >> (randomizerlauncher\.ini|randomizerlauncheryaml\.ini)\s*$')


def transform_of(pipeline_rest: str) -> str:
    if "sub(FS $NF,x)" in pipeline_rest:
        return "game"
    if "{print $(NF-1)}" in pipeline_rest:
        return "dirname"
    raise SystemExit(f"unknown base-dir transform: {pipeline_rest!r}")


def has_tail(pipeline_rest: str) -> bool:
    return "| tail -1" in pipeline_rest


def go_str(s: str) -> str:
    s = s.replace("\\", "\\\\")
    s = s.replace('"', '\\"')
    s = s.replace("\n", "\\n")
    s = s.replace("\t", "\\t")
    return '"' + s + '"'


def op_literal(o: dict) -> str:
    kind = o["kind"]
    if kind == "mv":
        return "{kind: opMV, src: %s, dst: %s}," % (go_str(o["src"]), go_str(o["dst"]))
    if kind == "truncate":
        return "{kind: opTruncate, text: %s}," % go_str(o["text"])
    if kind == "static":
        return "{kind: opStatic, text: %s}," % go_str(o["text"])
    if kind == "basedir":
        return ("{kind: opBasedir, key: %s, systems: []string{%s}, transform: %s, tail: %s, snippet: %s},"
                % (go_str(o["key"]), ", ".join(go_str(s) for s in o["systems"]),
                   go_str(o["transform"]), "true" if o["tail"] else "false",
                   go_str(o["snippet"])))
    if kind == "discover":
        base = "[]string{%s}" % ", ".join(go_str(b) for b in o["base"]) if o["base"] else "nil"
        return ("{kind: opDiscover, key: %s, pattern: %s, hash: %s, fallback: %s, base: %s},"
                % (go_str(o["key"]), go_str(o["pattern"]), go_str(o["hash"]),
                   go_str(o["fallback"]), base))
    raise SystemExit(f"bad op kind {kind!r}")


def main() -> None:
    src = sys.argv[1] if len(sys.argv) > 1 else "randomizerlaunchersetup.sh"
    with open(src, encoding="utf-8") as fh:
        lines = fh.read().split("\n")

    ini_ops = []
    yaml_ops = []
    consts = {}
    basedirs = {}          # key -> {systems, transform, tail, snippet_start}
    emitted_basedir = set()

    pending_hash = ""
    pending_pattern = ""
    pending_base = None
    pending_fallback = ""
    located = False
    in_retry = False

    def resolve(text: str) -> str:
        for k, v in consts.items():
            text = text.replace("$" + k, v)
        return text

    i = 0
    n = len(lines)
    while i < n:
        raw = lines[i]
        line = raw.strip()

        m = RE_FUNC_DEF.match(line)
        if m:
            i += 1
            while i < n and lines[i].strip() != "}":
                i += 1
            i += 1
            continue

        m = RE_MV.match(line)
        if m:
            srcf, dst = m.group(1), m.group(2)
            if srcf == INI:
                ini_ops.append({"kind": "mv", "src": srcf, "dst": dst})
            elif srcf == YAML:
                yaml_ops.append({"kind": "mv", "src": srcf, "dst": dst})
            else:
                raise SystemExit(f"mv with unknown source: {raw!r}")
            i += 1
            continue

        m = RE_ECHO_TRUNC.match(line)
        if m:
            ini_ops.append({"kind": "truncate", "text": m.group(1)})
            i += 1
            continue

        if RE_GENESIS_IF.match(line):
            i += 1  # inner assignments picked up by RE_BASEDIR_ASSIGN
            continue

        if RE_RETRY_IF.match(line):
            in_retry = True  # FFL3-style fallback locate
            i += 1
            continue

        if RE_FI.match(line):
            in_retry = False
            i += 1
            continue

        m = RE_BASEDIR_ASSIGN.match(line)
        if m:
            key = "Base" + m.group(1) + "Dir"
            system = m.group(2)
            rest = m.group(3)
            tr = transform_of(rest)
            tl = has_tail(rest)
            if key in basedirs:
                basedirs[key]["systems"].append(system)  # Genesis fallback chain
            else:
                basedirs[key] = {"systems": [system], "transform": tr, "tail": tl,
                                "snippet_start": i}
            i += 1
            continue

        m = RE_BASEDIR_ECHO.match(line)
        if m:
            key = m.group(1)
            if key not in emitted_basedir:
                if key not in basedirs:
                    raise SystemExit(f"basedir echo without assignment: {raw!r}")
                b = basedirs[key]
                # Verbatim bash lines that compute this var (assignment + any
                # Genesis if-chain), so the Go runtime can shell them out for
                # byte-exact parity.
                snippet = "\n".join(lines[b["snippet_start"]:i])
                ini_ops.append({"kind": "basedir", "key": key,
                                "systems": b["systems"], "transform": b["transform"],
                                "tail": b["tail"], "snippet": snippet})
                emitted_basedir.add(key)
            i += 1
            continue

        m = RE_FOUND_ECHO.match(line)
        if m:
            if not located:
                raise SystemExit(f"found_rom_path echo without locate at line {i+1}")
            if pending_base is None:
                raise SystemExit(f"discover without base path at line {i+1}")
            key, target = m.group(1), m.group(2)
            ops = ini_ops if target == INI else yaml_ops
            ops.append({
                "kind": "discover",
                "key": key,
                "pattern": pending_pattern,
                "hash": pending_hash,
                "fallback": pending_fallback,
                "base": pending_base,
            })
            pending_hash = ""
            pending_pattern = ""
            pending_base = None
            pending_fallback = ""
            located = False
            i += 1
            continue

        m = RE_ECHO_APPEND.match(line)
        if m:
            content, target = m.group(1), m.group(2)
            content = resolve(content)
            if "$" in content:
                raise SystemExit(f"unexpected $ in echo content: {raw!r}")
            ops = ini_ops if target == INI else yaml_ops
            ops.append({"kind": "static", "text": content})
            i += 1
            continue

        m = RE_HASH.match(line)
        if m:
            pending_hash = m.group(1)
            i += 1
            continue

        m = RE_PATTERN.match(line)
        if m:
            if in_retry:
                pending_fallback = m.group(1)
            else:
                pending_pattern = m.group(1)
            i += 1
            continue

        m = RE_BASEPATH.match(line)
        if m:
            pending_base = [m.group(1), m.group(2)]
            i += 1
            continue

        if RE_BASEPATH_INIT.match(line):
            i += 1  # initial rom_base_path="/tmp" (unused)
            continue

        if RE_FOUND_RESET.match(line):
            i += 1
            continue

        m = RE_LOCATE.match(line)
        if m:
            if pending_base is None:
                raise SystemExit(f"locate_rom without base path at line {i+1}")
            located = True
            i += 1
            continue

        m = RE_CONST_ASSIGN.match(line)
        if m and m.group(1) not in ("found_rom_path", "rom_hash",
                                    "rom_filename_pattern", "rom_base_path"):
            consts[m.group(1)] = m.group(2)
            i += 1
            continue

        if not line or line.startswith("#"):
            i += 1  # blank lines and comments (shebang etc.)
            continue

        raise SystemExit(f"UNPARSED line {i+1}: {raw!r}")

    for key in basedirs:
        if key not in emitted_basedir:
            raise SystemExit(f"basedir {key} assigned but never echoed")

    out = []
    out.append("// Code generated by gen_catalog.py -- DO NOT EDIT.")
    out.append("// Regenerate: python3 tools/romscan/gen_catalog.py randomizerlaunchersetup.sh > tools/romscan/catalog.go")
    out.append("")
    out.append("package main")
    out.append("")
    out.append("var catalogIni = []op{")
    for o in ini_ops:
        out.append("  " + op_literal(o))
    out.append("}")
    out.append("")
    out.append("var catalogYaml = []op{")
    for o in yaml_ops:
        out.append("  " + op_literal(o))
    out.append("}")
    print("\n".join(out))

    n_disc_ini = sum(1 for o in ini_ops if o["kind"] == "discover")
    n_disc_yaml = sum(1 for o in yaml_ops if o["kind"] == "discover")
    n_static_ini = sum(1 for o in ini_ops if o["kind"] == "static")
    n_static_yaml = sum(1 for o in yaml_ops if o["kind"] == "static")
    n_basedir = sum(1 for o in ini_ops if o["kind"] == "basedir")
    n_mv_ini = sum(1 for o in ini_ops if o["kind"] == "mv")
    n_trunc = sum(1 for o in ini_ops if o["kind"] == "truncate")
    print(f"ini: {len(ini_ops)} ops (mv={n_mv_ini}, truncate={n_trunc}, basedir={n_basedir}, "
          f"discover={n_disc_ini}, static={n_static_ini})", file=sys.stderr)
    print(f"yaml: {len(yaml_ops)} ops (mv={sum(1 for o in yaml_ops if o['kind']=='mv')}, "
          f"discover={n_disc_yaml}, static={n_static_yaml})", file=sys.stderr)
    print(f"total discover blocks: {n_disc_ini + n_disc_yaml}", file=sys.stderr)


if __name__ == "__main__":
    main()