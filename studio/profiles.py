"""Profiles: one small file with everything chosen in the app -- mods, look,
starting settings -- to keep, share between computers, or put on two decks.
Plain JSON, no paths, names or serial numbers in it. Everything read back is
checked here before it is used."""
import json
import os
import re

EXT = ".xdjprofile"
MODS = ("wave", "pads", "fx_on", "stems", "phase", "tfilter", "fps30", "listinfo", "doubles", "pairs", "energy", "fxrow", "setrec", "endwarn", "mixout", "phrases", "endloop", "settime", "themes", "flac")
FX = ("both", "keyshift", "touchfx")


class ProfileError(ValueError):
    pass


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")[:40] or "profile"


def clean_mods(d):
    if not isinstance(d, dict):
        raise ProfileError("this profile's mods can't be read")
    out = {k: bool(d[k]) for k in MODS if k in d}
    if d.get("fx") in FX:
        out["fx"] = d["fx"]
    return out


def clean(d, looks, clean_screen, clean_start):
    """-> (profile, [what was left out])"""
    if not isinstance(d, dict) or d.get("xdjprofile") != 1:
        raise ProfileError("that is not a Mod Studio profile")
    left = []
    name = " ".join(str(d.get("name") or "").split())[:40] or "Profile"
    out = {"xdjprofile": 1, "name": name, "mods": clean_mods(d.get("mods") or {})}
    lk = d.get("look") if isinstance(d.get("look"), dict) else {}
    look = {"view": lk.get("view") if lk.get("view") in looks or lk.get("view") == "custom" else "classic",
            "day": bool(lk.get("day")), "bands": str(lk.get("bands") or ""),
            "meter": "stock" if lk.get("meter") == "stock" else ""}
    if not re.fullmatch(r"([0-9a-f]{6}(-[0-9a-f]{6}){2})?", look["bands"]):
        look["bands"] = ""
    if lk.get("screen"):
        try:
            look["screen"] = clean_screen(lk["screen"])
        except ValueError as e:
            left.append(f"your own look ({e})")
    if look["view"] == "custom" and "screen" not in look:
        look["view"] = "classic"
    out["look"] = look
    start = {}
    for k, v in (d.get("start") if isinstance(d.get("start"), dict) else {}).items():
        try:
            start.update(clean_start({k: v}))
        except ValueError:
            left.append(f"theme {v}" if k == "theme" else f"setting {str(k)[:20]}")
    out["start"] = start
    return out, left


def read(path):
    if os.path.getsize(path) > 1_000_000:
        raise ProfileError("that is not a Mod Studio profile")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except ValueError:
        raise ProfileError("that is not a Mod Studio profile") from None


def write(path, prof):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(prof, f, indent=1, ensure_ascii=False)
    os.replace(path + ".tmp", path)


def listing(folder):
    out = []
    try:
        names = sorted(n for n in os.listdir(folder) if n.endswith(EXT))
    except OSError:
        return out
    for n in names:
        try:
            d = read(os.path.join(folder, n))
            out.append({"id": n[:-len(EXT)], "name": str(d.get("name") or n)[:40],
                        "look": str((d.get("look") or {}).get("view") or "classic")})
        except (OSError, ValueError, AttributeError):
            pass
    return out


def path_of(folder, pid):
    """a profile's file from the id the page sends (never a path)"""
    if not re.fullmatch(r"[a-z0-9-]{1,60}", str(pid or "")):
        raise ProfileError("no such profile")
    return os.path.join(folder, pid + EXT)


def free_id(folder, name):
    base = slug(name)
    pid, n = base, 2
    while os.path.exists(os.path.join(folder, pid + EXT)):
        pid, n = f"{base}-{n}", n + 1
    return pid


def scrub(text, extra=()):
    """a log without the user's name, folders or serial numbers"""
    home = os.path.expanduser("~")
    for p in [x for x in extra if x and len(x) > 3]:
        text = text.replace(p, "<stick>")
    text = text.replace(home, "~").replace(home.replace("\\", "/"), "~").replace(home.replace("\\", "\\\\"), "~")
    text = re.sub(r"(/Users/|/home/|[A-Za-z]:[\\/]+Users[\\/]+)[^/\\\s\"']+", r"\1<user>", text)
    user = os.path.basename(home)
    if len(user) > 2:
        text = re.sub(re.escape(user), "<user>", text, flags=re.I)
    return re.sub(r"\b[A-Z]{4}\d{6}[A-Z]{2}\b", "<serial>", text)
