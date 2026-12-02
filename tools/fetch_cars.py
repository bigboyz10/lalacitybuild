#!/usr/bin/env python3
"""Restore the real-car model pack (T-019).

    python3 tools/fetch_cars.py                 # release cars-v1, else the cars-pack branch
    python3 tools/fetch_cars.py --list          # what the release carries
    python3 tools/fetch_cars.py --url URL       # any zip with the same layout
    python3 tools/fetch_cars.py --force         # re-download over existing files

Why this exists: assets/lib/cars/cars.json listed 106 models while the folder
held zero .glb, because .gitignore ignores *.glb and the un-ignore rule only
covers assets/lib/*.glb, not the cars/ subfolder. Every clone therefore built
procedural cars while the manifest claimed a photoreal fleet. The binaries are
too big for main's history (106 models), so they ship outside it: as a release
asset when one is attached, and always from the data-only `cars-pack` branch
(raw.githubusercontent.com), which is the fallback when the release has no zip
or the GitHub API is rate-limited. Sandboxes that only let git reach github.com
(raw.githubusercontent.com answers 403) get a third route: a shallow `git clone`
of the same branch, checked against the same sha256. An explicit --url is never
replaced by a fallback. tools/setup_env.sh runs this automatically, and it does
nothing when every model in cars.json is already on disk.

No third-party modules; works on a bare python3 (the git fallback needs `git`).
"""
import argparse, hashlib, json, os, sys, urllib.request, zipfile, io, shutil
import subprocess, tempfile

REPO = "bigboyz10/lalacitybuild"
HERE = os.path.dirname(os.path.abspath(__file__))
DEST = os.path.normpath(os.path.join(HERE, "..", "assets", "lib", "cars"))
KEEP = (".glb", ".json", ".md")
BRANCH_BASE = "https://raw.githubusercontent.com/%s/cars-pack/" % REPO


def _get(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": "lalacitybuild-fetch-cars",
                                               "Accept": "application/octet-stream"})
    return urllib.request.urlopen(req, timeout=timeout).read()


def release(tag):
    url = "https://api.github.com/repos/%s/releases/tags/%s" % (REPO, tag)
    req = urllib.request.Request(url, headers={"User-Agent": "lalacitybuild-fetch-cars",
                                               "Accept": "application/vnd.github+json"})
    return json.load(urllib.request.urlopen(req, timeout=60))


def models_present():
    """True when every model that cars.json lists is already on disk."""
    try:
        manifest = json.load(open(os.path.join(DEST, "cars.json")))
    except (OSError, ValueError):
        return False
    return bool(manifest) and all(os.path.isfile(os.path.join(DEST, n)) for n in manifest)


def from_branch_clone():
    """(zip bytes, expected sha256) from a shallow `git clone` of the cars-pack branch.

    Sandboxes that only let git reach github.com (raw.githubusercontent.com and the
    release CDN answer 403) can still get the pack this way. The clone lives in a
    temp dir that is removed afterwards.
    """
    tmp = tempfile.mkdtemp(prefix="cars-pack-")
    try:
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--single-branch",
                        "--branch", "cars-pack", "https://github.com/%s.git" % REPO, tmp],
                       check=True, timeout=300)
        with open(os.path.join(tmp, "cars_pack.zip"), "rb") as f:
            blob = f.read()
        with open(os.path.join(tmp, "cars_pack.sha256")) as f:
            want = f.read().split()[0].strip()
        return blob, want
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="cars-v1")
    ap.add_argument("--url", default=None)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    if not (a.force or a.url or a.list) and models_present():
        print("[fetch_cars] all models listed in cars.json are already in %s; nothing to do "
              "(--force to download again)." % DEST)
        return 0

    url, sha_url = a.url, None
    if not url:
        assets = {}
        try:
            rel = release(a.tag)
            assets = {x["name"]: x["browser_download_url"] for x in rel.get("assets", [])}
        except Exception as e:
            print("[fetch_cars] release '%s' lookup failed (%s)." % (a.tag, e))
        if a.list:
            for n, u in assets.items():
                print("  %-24s %s" % (n, u))
            print("  %-24s %s" % ("cars_pack.zip (fallback)", BRANCH_BASE + "cars_pack.zip"))
            return 0
        url = assets.get("cars_pack.zip")
        sha_url = assets.get("cars_pack.sha256")
        if not url:
            print("[fetch_cars] using the cars-pack branch instead.")
            url = BRANCH_BASE + "cars_pack.zip"
            sha_url = BRANCH_BASE + "cars_pack.sha256"

    print("[fetch_cars] downloading", url)
    want = None
    try:
        blob = _get(url)
        if sha_url:
            want = _get(sha_url).decode().split()[0].strip()
    except OSError as e:          # URLError / HTTPError / timeout / proxy 403
        if a.url:                 # an explicit --url is never silently replaced
            print("[fetch_cars] download failed: %s" % e)
            return 1
        print("[fetch_cars] download failed (%s); trying a git clone of the cars-pack branch." % e)
        try:
            blob, want = from_branch_clone()
        except Exception as e2:
            print("[fetch_cars] git fallback failed: %s" % e2)
            return 1
    if want:
        got = hashlib.sha256(blob).hexdigest()
        if want != got:
            print("[fetch_cars] SHA256 MISMATCH want %s got %s" % (want, got))
            return 1
        print("[fetch_cars] sha256 ok", got[:16])
    os.makedirs(DEST, exist_ok=True)
    n_new = n_skip = 0
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for info in z.infolist():
            name = os.path.basename(info.filename)
            if info.is_dir() or not name.lower().endswith(KEEP):
                continue
            if ".." in info.filename or info.filename.startswith("/"):
                continue
            out = os.path.join(DEST, name)
            if os.path.exists(out) and not a.force:
                n_skip += 1
                continue
            with z.open(info) as src, open(out, "wb") as dst:
                shutil.copyfileobj(src, dst)
            n_new += 1
    print("[fetch_cars] %d files written, %d already present -> %s" % (n_new, n_skip, DEST))
    glb = [f for f in os.listdir(DEST) if f.endswith(".glb")]
    print("[fetch_cars] %d models available to real_cars.py" % len(glb))
    if not glb:
        print("[fetch_cars] WARNING: still no .glb - LA will use procedural cars")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
