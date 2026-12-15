#!/usr/bin/env python3
"""Generate a MiSTer db.json for a TapToRandomizeDist release.

The MiSTer updater (update_all) consumes a db.json that maps every file and
folder under the dist repo's Scripts/ tree to a tag, an MD5 hash and a size.
This reproduces the schema of the existing TapToRandomizeDist db.json:

    base_files_url : raw URL of the dist commit the hashes were taken from
    db_id          : "TapToRandomize/TapToRandomizeDist"
    db_url         : raw URL of the packaged db.json.zip
    files          : {path: {hash, size, tags}}   - only paths under Scripts/
    folders        : {path: {tags}}
    tag_dictionary : {"essential": 17, "randomizers": 18, "scripts": 16}
    timestamp      : unix epoch

Tag rules (mirroring the upstream database):
  - every file under Scripts/  -> [16] (scripts)
  - folder "Scripts"           -> [16]
  - folders under randomizers/ -> [16, 18] (scripts + randomizers)

Caveat: the upstream bot also stamps a few files with the "essential" tag
(17). That heuristic is not reproducible from the path alone, so this script
does not add it; if specific files must be "essential", extend ESSENTIAL
below. Regenerate against the built release tree before publishing.

Usage:
    python3 make-dbjson.py /path/to/TapToRandomizeDist --out db.json
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time

TAG_SCRIPTS = 16
TAG_RANDOMIZERS = 18
TAG_ESSENTIAL = 17

TAG_DICTIONARY = {
    "essential": TAG_ESSENTIAL,
    "randomizers": TAG_RANDOMIZERS,
    "scripts": TAG_SCRIPTS,
}

DB_ID = "TapToRandomize/TapToRandomizeDist"
DB_URL = "https://raw.githubusercontent.com/" + DB_ID + "/db/db.json.zip"

# Files the upstream database marks "essential" (scripts + essential).
# Extend if your release needs other essential files.
ESSENTIAL = set()


def md5_of(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def folder_tags(rel_path):
    # rel_path is relative to the dist repo root, e.g. "Scripts/randomizers/oot"
    if rel_path == "Scripts/randomizers" or rel_path.startswith("Scripts/randomizers/"):
        return [TAG_SCRIPTS, TAG_RANDOMIZERS]
    return [TAG_SCRIPTS]


def main():
    ap = argparse.ArgumentParser(description="Generate a MiSTer db.json for TapToRandomizeDist.")
    ap.add_argument("dist_dir", help="path to the TapToRandomizeDist repo (contains Scripts/)")
    ap.add_argument("--out", default="db.json", help="output db.json path")
    ap.add_argument("--rev", default="HEAD", help="git rev whose URL becomes base_files_url")
    args = ap.parse_args()

    dist = os.path.abspath(args.dist_dir)
    scripts = os.path.join(dist, "Scripts")
    if not os.path.isdir(scripts):
        sys.exit("error: no Scripts/ directory under %s" % dist)

    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", args.rev], cwd=dist
        ).decode().strip()
    except subprocess.CalledProcessError:
        sys.exit("error: %s is not a git repo or %s is not a valid rev" % (dist, args.rev))

    files = {}
    folders = {}
    for root, dirs, names in os.walk(scripts):
        rel_root = os.path.relpath(root, dist).replace(os.sep, "/")
        folders[rel_root] = {"tags": folder_tags(rel_root)}
        for name in names:
            full = os.path.join(root, name)
            rel = os.path.relpath(full, dist).replace(os.sep, "/")
            tags = [TAG_SCRIPTS]
            if rel in ESSENTIAL:
                tags.append(TAG_ESSENTIAL)
            files[rel] = {"hash": md5_of(full), "size": os.path.getsize(full), "tags": tags}

    db = {
        "base_files_url": "https://raw.githubusercontent.com/%s/%s/" % (DB_ID, commit),
        "db_id": DB_ID,
        "db_url": DB_URL,
        "files": files,
        "folders": folders,
        "tag_dictionary": TAG_DICTIONARY,
        "timestamp": int(time.time()),
    }

    with open(args.out, "w") as f:
        json.dump(db, f)
    print("wrote %s: %d files, %d folders (rev %s)" % (args.out, len(files), len(folders), commit[:12]))


if __name__ == "__main__":
    main()
