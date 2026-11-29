#!/usr/bin/env python3
"""Build the car pack release asset (T-019).

    python3 tools/pack_cars.py                  # -> dist/cars_pack.zip + .sha256
    python3 tools/pack_cars.py --src DIR --out FILE

Run this on the machine that actually has the .glb files (they are gitignored).
Publish both files on a release tagged cars-v1; tools/fetch_cars.py then restores
the whole fleet on any clone, with no Sketchfab login:

    gh release create cars-v1 dist/cars_pack.zip dist/cars_pack.sha256 \
        --title "Real car pack v1" --notes "CC BY 4.0, see CREDITS.md inside"

CREDITS.md travels inside the zip on purpose: CC BY requires the attribution to
ship with the redistributed models, not just to live in the source repo.
"""
import argparse, hashlib, os, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=os.path.join(ROOT, "assets", "lib", "cars"))
    ap.add_argument("--out", default=os.path.join(ROOT, "dist", "cars_pack.zip"))
    a = ap.parse_args()
    names = sorted(f for f in os.listdir(a.src)
                   if f.lower().endswith((".glb", ".json", ".md")))
    glb = [f for f in names if f.endswith(".glb")]
    if not glb:
        print("[pack_cars] no .glb in %s - nothing to pack" % a.src)
        return 1
    if "CREDITS.md" not in names:
        print("[pack_cars] WARNING: CREDITS.md missing - CC BY attribution must ship")
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with zipfile.ZipFile(a.out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in names:
            z.write(os.path.join(a.src, f), arcname=f)
    digest = hashlib.sha256(open(a.out, "rb").read()).hexdigest()
    with open(a.out.replace(".zip", ".sha256"), "w") as fh:
        fh.write("%s  %s\n" % (digest, os.path.basename(a.out)))
    print("[pack_cars] %d models + manifest + credits -> %s (%.1f MB)"
          % (len(glb), a.out, os.path.getsize(a.out) / 1e6))
    print("[pack_cars] sha256", digest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
