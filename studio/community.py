"""community.py -- share themes and home-screen layouts with other users.

NOT RELEASED: the Community tab only shows when Settings has
"community": true or the app runs with XDJ_COMMUNITY=1.

What a share is (".xdjshare", plain JSON, a few hundred bytes):

    {"format": "xdj-share", "version": 1, "kind": "theme" | "view" | "screen",
     "name": "deep-ocean", "title": "Deep Ocean", "author": "dj sam",
     "description": "...",
     "theme": {"hue": 205, "sat": 1.3, "val": 1.0, "spread": 0.45,
               "vivid": 0.5, "lift": 0.1, "lit": "#f0a020",
               "wave": "3band"},
     "view":  {"base": "3000", "waveform": "left", "theme": {...} | null},
     "screen": {...a screen spec, tools/screen_spec.py: blocks, font id,
                colours -- a screen someone designed themselves}}

Safety rules (why it looks like this):
  * numbers and a few fixed words only -- no code, no file paths, no
    pictures. Unknown keys or values out of range = the whole share is
    refused. Pictures are never shared: every preview is drawn here, by our
    own renderer, from the numbers (shared pictures would need moderation,
    and a preview of the deck screen would contain firmware artwork).
  * nothing personal leaves the computer: an export holds only what the
    user typed (name, title, optional author name, description) and the
    colour numbers. Previews use a made-up demo track, never the user's
    library, titles or cover art.
  * the catalogue is a plain index file (HTTPS or a local folder) listing
    shares with their SHA-256; a share whose bytes do not match is refused.
    Publishing = the maintainer adds it to the index (review step), the app
    only prepares the file and, if asked, opens the submission page.
"""
import hashlib
import io
import json
import os
import re
import time
import urllib.parse
import urllib.request

import numpy as np

FORMAT, VERSION = "xdj-share", 1
INDEX_FORMAT = "xdj-share-index"
MAX_SHARE = 16 * 1024            # bytes; a real share is ~400
MAX_INDEX = 1024 * 1024
TIMEOUT = 8.0
# where shares are listed; not live yet (the repository does not exist)
DEFAULT_INDEX = "https://raw.githubusercontent.com/xdj-mods/community/main/index.json"
SUBMIT_PAGE = "https://github.com/xdj-mods/community/issues/new?template=share.yml"

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
THEME_RANGES = {"hue": (0.0, 360.0), "sat": (0.0, 2.5), "val": (0.5, 1.5),
                "spread": (0.0, 1.0), "vivid": (0.0, 1.0), "lift": (0.0, 1.0)}
WAVES = ("blue", "rgb", "3band")
BASES = ("classic", "3000", "1500x")
WPOS = ("left", "center")


class ShareError(ValueError):
    pass


def _text(v, field, n, required=False):
    if v is None or v == "":
        if required:
            raise ShareError(f"{field} is missing")
        return ""
    if not isinstance(v, str):
        raise ShareError(f"{field} must be text")
    v = " ".join(v.split())                       # no newlines / control chars
    if any(ord(c) < 32 or 0x202A <= ord(c) <= 0x202E for c in v):
        raise ShareError(f"{field} has hidden characters")
    if len(v) > n:
        raise ShareError(f"{field} is longer than {n} characters")
    return v


def _keys(d, allowed, field):
    if not isinstance(d, dict):
        raise ShareError(f"{field} must be an object")
    extra = set(d) - set(allowed)
    if extra:
        raise ShareError(f"{field} has unknown parts: {', '.join(sorted(extra))}")


def clean_theme(t, field="theme"):
    _keys(t, list(THEME_RANGES) + ["lit", "wave"], field)
    out = {}
    for k, (lo, hi) in THEME_RANGES.items():
        if k not in t:
            if k in ("hue", "sat", "val", "spread"):
                raise ShareError(f"{field}.{k} is missing")
            continue
        v = t[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
            raise ShareError(f"{field}.{k} must be a number from {lo} to {hi}")
        out[k] = round(float(v), 3)
    if t.get("lit") not in (None, ""):
        if not isinstance(t["lit"], str) or not HEX_RE.match(t["lit"]):
            raise ShareError(f"{field}.lit must be a colour like #f0a020")
        out["lit"] = t["lit"].lower()
    if t.get("wave") not in (None, ""):
        if t["wave"] not in WAVES:
            raise ShareError(f"{field}.wave must be one of {', '.join(WAVES)}")
        out["wave"] = t["wave"]
    return out


def clean(share):
    """a share dict -> its cleaned copy, or ShareError (nothing half-accepted)"""
    _keys(share, ("format", "version", "kind", "name", "title", "author",
                  "description", "theme", "view", "screen"), "share")
    if share.get("format") != FORMAT:
        raise ShareError("not an XDJ Mod Studio share")
    if share.get("version") != VERSION:
        raise ShareError("made by a newer app version -- update the app")
    kind = share.get("kind")
    if kind not in ("theme", "view", "screen"):
        raise ShareError("kind must be theme, view or screen")
    name = share.get("name")
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise ShareError("name must be lowercase letters, numbers and dashes")
    out = {"format": FORMAT, "version": VERSION, "kind": kind, "name": name,
           "title": _text(share.get("title"), "title", 48, required=True),
           "author": _text(share.get("author"), "author", 32),
           "description": _text(share.get("description"), "description", 300)}
    if kind != "screen" and "screen" in share:
        raise ShareError("only a screen share has a screen part")
    if kind == "screen":
        if "theme" in share or "view" in share:
            raise ShareError("a screen share has only a screen part")
        out["screen"] = clean_screen(share.get("screen"), share=True)
    elif kind == "theme":
        if "view" in share:
            raise ShareError("a theme share has no view part")
        out["theme"] = clean_theme(share.get("theme"))
    else:
        v = share.get("view")
        _keys(v, ("base", "waveform", "theme"), "view")
        if v.get("base") not in BASES:
            raise ShareError(f"view.base must be one of {', '.join(BASES)}")
        wp = v.get("waveform", "left")
        if wp not in WPOS:
            raise ShareError("view.waveform must be left or center")
        out["view"] = {"base": v["base"], "waveform": wp,
                       "theme": clean_theme(v["theme"], "view.theme")
                       if v.get("theme") else None}
        if "theme" in share:
            raise ShareError("a view share keeps its theme inside view")
    return out


def _spec_mod():
    import sys
    tools = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import screen_spec
    return screen_spec


def clean_screen(spec, share=False):
    S = _spec_mod()
    if share and isinstance(spec, dict) and str(spec.get("font", "")).startswith("user-"):
        raise ShareError("this screen uses a font you added -- pick one of the built-in fonts to share it")
    try:
        return S.clean(spec)
    except S.SpecError as e:
        raise ShareError(f"screen: {e}")


def parse(raw):
    if len(raw) > MAX_SHARE:
        raise ShareError("file too big to be a share")
    try:
        d = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise ShareError("not a share file (not readable JSON)")
    return clean(d)


def dumps(share):
    return (json.dumps(clean(share), indent=1, ensure_ascii=False) + "\n").encode("utf-8")


# ---------------------------------------------------------------- catalogue --
def _fetch(url, limit):
    """HTTPS URL or a local path / file:// URL -> bytes (size-capped)"""
    u = urllib.parse.urlparse(url)
    if u.scheme in ("", "file"):
        p = os.path.expanduser(urllib.parse.unquote(u.path) if u.scheme else url)
        with open(p, "rb") as f:
            b = f.read(limit + 1)
    elif u.scheme == "https":
        req = urllib.request.Request(url, headers={"User-Agent": "XDJ-Mod-Studio"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            b = r.read(limit + 1)
    else:
        raise ShareError("the catalogue must be an https:// address or a folder")
    if len(b) > limit:
        raise ShareError("download too big")
    return b


def _join(index_url, rel):
    if not isinstance(rel, str) or rel.startswith(("/", "\\")) or ".." in rel.split("/") \
            or "://" in rel or not rel.endswith(".xdjshare"):
        raise ShareError(f"bad file entry in the catalogue: {rel!r}")
    u = urllib.parse.urlparse(index_url)
    if u.scheme in ("", "file"):
        base = os.path.dirname(os.path.expanduser(urllib.parse.unquote(u.path) if u.scheme
                                                  else index_url))
        return os.path.join(base, *rel.split("/"))
    return urllib.parse.urljoin(index_url, rel)


_CACHE = {}


def catalogue(index_url, force=False):
    """[{id, kind, title, author, description, share}] -- every listed share
    downloaded, hash-checked and validated; broken entries are skipped and
    reported in 'skipped'"""
    hit = _CACHE.get(index_url)
    if hit and not force and time.time() - hit[0] < 600:
        return hit[1]
    try:
        idx = json.loads(_fetch(index_url, MAX_INDEX).decode("utf-8"))
    except ShareError:
        raise
    except (OSError, ValueError) as e:
        raise ShareError(f"catalogue not reachable: {e}")
    if not isinstance(idx, dict) or idx.get("format") != INDEX_FORMAT:
        raise ShareError("that address is not a share catalogue")
    items, skipped = [], []
    for e in idx.get("items", [])[:500]:
        try:
            if not isinstance(e, dict):
                raise ShareError("bad entry")
            raw = _fetch(_join(index_url, e.get("file")), MAX_SHARE)
            if hashlib.sha256(raw).hexdigest() != str(e.get("sha256", "")).lower():
                raise ShareError("file does not match its checksum")
            s = parse(raw)
            items.append({"id": s["kind"] + ":" + s["name"], "share": s})
        except (ShareError, OSError) as ex:
            skipped.append({"file": str(e.get("file") if isinstance(e, dict) else e)[:80],
                            "why": str(ex)[:120]})
    out = {"items": items, "skipped": skipped, "url": index_url}
    _CACHE[index_url] = (time.time(), out)
    return out


def index_entry(raw, rel):
    """what a maintainer adds to index.json for a new share file"""
    s = parse(raw)
    return {"file": rel, "kind": s["kind"], "name": s["name"],
            "sha256": hashlib.sha256(raw).hexdigest()}


# ------------------------------------------------------------------ preview --
_DEMO = []


def _demo_track():
    """a made-up track (no user library): 3-band data with kicks + a break"""
    if _DEMO:
        return _DEMO[0]
    rng = np.random.default_rng(7)
    n = 150 * 240
    t = np.arange(n)
    beat = (t % 70) < 9
    env = np.where((t // 150 >= 96) & (t // 150 < 128), 0.35, 1.0)
    low = (40 + 170 * beat) * env + rng.normal(0, 8, n)
    mid = (60 + 60 * np.sin(t / 900.0) ** 2) * env + rng.normal(0, 10, n)
    high = (30 + 50 * ((t % 35) < 4)) * env + rng.normal(0, 8, n)
    w7 = np.clip(np.stack([mid, high, low], 1), 0, 255)
    i6 = np.linspace(0, n - 1, 1200).astype(int)
    w6 = w7[i6]
    beats = [(1 + k % 4, 12800, int(k * 468.75)) for k in range(int(240 / 0.46875))]
    _DEMO.append((w7, w6, beats))
    return _DEMO[0]


def apply_theme(img, theme):
    """PIL image -> the same picture in a theme (the deck's colour maths)"""
    if not theme:
        return img
    import themes as T
    from PIL import Image
    a = np.asarray(img.convert("RGB"), np.uint32)
    c = ((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5) | (a[..., 2] >> 3)
    spec = {k: v for k, v in theme.items() if k in THEME_RANGES}
    cols, inv = np.unique(c.astype(np.uint16), return_inverse=True)
    m = T.map_colours(cols, spec).astype(np.uint32)[inv].reshape(c.shape)
    return Image.fromarray(np.stack([((m >> 11) & 31) * 255 // 31, ((m >> 5) & 63) * 255 // 63,
                                     (m & 31) * 255 // 31], -1).astype(np.uint8))


def render_view(view, theme, tools_dir, anlz_dir=None, wave="3band"):
    """the screen style drawn by our view renderer, in a theme. anlz_dir =
    one of the user's own tracks (local preview only); None = demo track
    (anything that is shared or exported)."""
    import sys
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import view_mockup as V
    view = view if view in ("3000", "1500x") else "3000"
    title, cues, key, bpm, pos, ph = "Demo Track", {1: 30000, 2: 92000}, "Am", 128.0, 64.0, None
    keep = V.TRACK_PATH[0]
    track = None
    if anlz_dir:
        try:
            w7, w6, beats, cues, path = V.load(anlz_dir)
            base = os.path.splitext(os.path.basename(path or ""))[0]
            title = base.partition(" - ")[2] or base or "Track"
            bpm = beats[0][1] / 100.0 if beats else 0.0
            lo = np.convolve(w7[:, 2], np.ones(1200) / 1200, "valid")
            pos = float(np.argmax(lo)) / 150.0 + 1.0 if len(lo) else 0.0
            ph = V.phrases(anlz_dir)
            key = ""
            track = (w7, w6, beats)
        except Exception:
            track = None
            V.TRACK_PATH[0] = keep
    if track is None:
        w7, w6, beats = _demo_track()
        V.TRACK_PATH[0] = None             # plain cover tile, never a real cover
    V.P5[0] = V.load_pwv5(anlz_dir) if (anlz_dir and track is not None) else None
    try:
        V.set_track(w7, w6)
        img = V.render(view, w7, w6, beats, cues, title, "", pos, bpm, key, "stock",
                       ph=ph if view == "1500x" else None, wave=wave)
    finally:
        V.TRACK_PATH[0] = keep
        V.P5[0] = None
    return apply_theme(img.convert("RGB"), theme)


def render_screen(spec, tools_dir, anlz_dir=None):
    """a designed screen (spec) on the demo track, or on one of the user's
    own tracks for a LOCAL preview (anlz_dir; never for shares/exports)"""
    import sys
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import view_mockup as V
    S = _spec_mod()
    keep = V.TRACK_PATH[0]
    try:
        if anlz_dir:
            t = S.demo_track(anlz_dir)
        else:
            w7, w6, beats = _demo_track()
            V.TRACK_PATH[0] = None             # plain cover tile, never a real cover
            V.set_track(w7, w6)
            t = S.track(w7, w6, beats, {1: 30000, 2: 92000}, "Demo Track", "XDJ Mod Studio",
                        64.0, 128.0, "Am")
        return S.render(spec, t)
    finally:
        V.TRACK_PATH[0] = keep


def png(img):
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def preview_png(share, tools_dir):
    """a share drawn by our own renderer on the demo track (PNG bytes)"""
    s = clean(share)
    if s["kind"] == "screen":
        return png(render_screen(s["screen"], tools_dir))
    if s["kind"] == "view":
        return png(render_view(s["view"]["base"], s["view"]["theme"], tools_dir))
    return png(render_view("3000", s["theme"], tools_dir))
