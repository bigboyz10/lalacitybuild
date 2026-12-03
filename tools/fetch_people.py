#!/usr/bin/env python3
"""Download the realistic pedestrian models used by people.py.

    python3 tools/fetch_people.py            # fetch anything missing
    python3 tools/fetch_people.py --force    # re-download everything

Two clothed, textured human figures (male02 = man in a pinstripe suit, female02 =
woman in a dress, ~5-6k triangles each) from the three.js examples folder:
https://github.com/mrdoob/three.js/tree/dev/examples/models/obj

They are fetched straight from the upstream repository and written to
assets/lib/people/ (gitignored). They are deliberately NOT committed or repacked:
this repo does not own them, so each checkout downloads its own copy. people.py
falls back to the procedural figures when the folder is empty.

No third-party modules; works on a bare python3.
"""
import argparse, os, sys, urllib.request

BASE = "https://raw.githubusercontent.com/mrdoob/three.js/dev/examples/models/obj/"
FILES = {
    "male02": ["male02.obj", "male02.mtl", "01_-_Default1noCulling.JPG",
               "male-02-1noCulling.JPG", "orig_02_-_Defaul1noCulling.JPG"],
    "female02": ["female02.obj", "female02.mtl", "01_-_Default1noCulling.JPG",
                 "02_-_Default1noCulling.JPG", "03_-_Default1noCulling.JPG"],
}
DEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "lib", "people")


def have_all():
    return all(os.path.getsize(os.path.join(DEST, d, f)) > 0 if os.path.exists(os.path.join(DEST, d, f)) else False
               for d, fs in FILES.items() for f in fs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if have_all() and not a.force:
        print("[fetch_people] all models already present in", os.path.normpath(DEST))
        return 0
    got = 0
    for d, fs in FILES.items():
        os.makedirs(os.path.join(DEST, d), exist_ok=True)
        for f in fs:
            out = os.path.join(DEST, d, f)
            if os.path.exists(out) and os.path.getsize(out) > 0 and not a.force:
                continue
            url = BASE + d + "/" + f
            try:
                with urllib.request.urlopen(url, timeout=60) as r:
                    data = r.read()
            except Exception as e:
                print("[fetch_people] FAILED %s (%s)" % (url, e))
                return 1
            with open(out, "wb") as fh:
                fh.write(data)
            got += 1
            print("[fetch_people] %-9s %-32s %7d bytes" % (d, f, len(data)))
    with open(os.path.join(DEST, "CREDITS.md"), "w") as fh:
        fh.write("# people models\n\nmale02 / female02: mrdoob/three.js examples/models/obj "
                 "(https://github.com/mrdoob/three.js). Fetched from upstream by "
                 "tools/fetch_people.py, not redistributed by this repo. Check the "
                 "upstream repository for the terms that apply before shipping a product.\n")
    print("[fetch_people] %d files written -> %s" % (got, os.path.normpath(DEST)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
