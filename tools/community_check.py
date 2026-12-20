#!/usr/bin/env python3
"""community_check.py FOLDER [--add FILE.xdjshare [--pick]]

Checks a designs folder (the public gallery repository, or
studio/assets/community): index.json lists every share once, every file
matches its SHA-256, every share passes the app's own safety rules
(studio/community.py), names are unique, nothing else is in shares/.
--add puts a checked share file into the folder and the index (maintainer
step after reviewing a submission). Exit 0 = PASS."""
import json
import os
import shutil
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
from studio import community as C       # noqa: E402


def check(folder):
    bad = []
    idx_p = os.path.join(folder, "index.json")
    idx = json.load(open(idx_p))
    if idx.get("format") != C.INDEX_FORMAT:
        return ["index.json is not a share catalogue"]
    seen, files = set(), set()
    for e in idx.get("items", []):
        rel = e.get("file", "")
        try:
            p = C._join(idx_p, rel)
            raw = open(p, "rb").read()
            if C.hashlib.sha256(raw).hexdigest() != e.get("sha256"):
                raise C.ShareError("checksum does not match the file")
            s = C.parse(raw)
            if (s["kind"], s["name"]) != (e.get("kind"), e.get("name")):
                raise C.ShareError("kind/name in the index differ from the file")
            if s["kind"] + ":" + s["name"] in seen:
                raise C.ShareError("the same name is listed twice")
            seen.add(s["kind"] + ":" + s["name"])
            files.add(os.path.normpath(p))
        except (C.ShareError, OSError, ValueError) as ex:
            bad.append(f"{rel}: {ex}")
    sd = os.path.join(folder, "shares")
    for f in sorted(os.listdir(sd)) if os.path.isdir(sd) else []:
        if os.path.normpath(os.path.join(sd, f)) not in files:
            bad.append(f"shares/{f}: not listed in index.json (or not a share)")
    return bad


def add(folder, src, pick=False):
    raw = open(src, "rb").read()
    try:
        s = C.parse(raw)                               # refuses anything unsafe
    except C.ShareError as e:
        sys.exit(f"REFUSED: {e}")
    rel = f"shares/{s['name']}.xdjshare"
    os.makedirs(os.path.join(folder, "shares"), exist_ok=True)
    dst = os.path.join(folder, rel)
    if os.path.exists(dst):
        sys.exit(f"REFUSED: {rel} exists already (pick another name)")
    with open(dst, "wb") as f:
        f.write(C.dumps(s))                            # stored in its cleaned form
    idx_p = os.path.join(folder, "index.json")
    idx = json.load(open(idx_p))
    idx["items"].append(C.index_entry(open(dst, "rb").read(), rel, pick=pick))
    with open(idx_p, "w") as f:
        json.dump(idx, f, indent=1)
    print("added", rel)


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if "--add" in a:
        add(a[0], a[a.index("--add") + 1], "--pick" in a)
    bad = check(a[0])
    for b in bad:
        print("FAIL ", b)
    print("RESULT:", "PASS" if not bad else "FAIL")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
