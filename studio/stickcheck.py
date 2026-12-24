"""stickcheck.py -- read-only looks at the USB stick for the app:

  check()       "Ready for tonight?": what could go wrong at the gig
  mods_state()  is XDJMODS/PACK.BIN the one the current choices would make?
  playlists(), sheet()  a playlist with cue times as a page to print

Everything here only READS the stick, except write_note() (a small text file
next to PACK.BIN). What the deck plays: XDJ-700 manual (MP3, AAC, WAV, AIFF;
44.1 / 48 kHz, 16 / 24 bit; sticks in FAT, FAT32 or HFS+)."""
import hashlib
import html
import json
import os
import subprocess
import sys

NOTE = "MODS.json"
RATES = (44100, 48000)


def _pdb(stick):
    v = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "vendor")
    if v not in sys.path:
        sys.path.insert(0, v)
    from rekordbox_pdb import Database
    with open(os.path.join(stick, "PIONEER", "rekordbox", "export.pdb"), "rb") as f:
        return Database(f.read())


def _n(items, what):
    return f"{len(items)} {what}" + ("" if len(items) == 1 else "s")


def _join(stick, rel):
    return os.path.join(stick, *[p for p in str(rel or "").replace("\\", "/").split("/") if p not in ("", "..")])


# ------------------------------------------------------------- file system --
def filesystem(stick):
    """"FAT32", "exFAT", ... or "" (a folder on this computer, unknown)"""
    try:
        if sys.platform == "darwin":
            if not os.path.ismount(stick):
                return ""
            import plistlib
            r = subprocess.run(["diskutil", "info", "-plist", stick], capture_output=True, timeout=20)
            d = plistlib.loads(r.stdout)
            return str(d.get("FilesystemUserVisibleName") or d.get("FilesystemName") or d.get("FilesystemType") or "")
        if sys.platform == "win32":
            import ctypes
            root, b = os.path.splitdrive(os.path.abspath(stick))[0] + "\\", ctypes.create_unicode_buffer(64)
            if ctypes.windll.kernel32.GetVolumeInformationW(root, None, 0, None, None, None, b, 64):
                return b.value
    except Exception:
        pass
    return ""


def fs_ok(name):
    """can the deck read this format? None = don't know"""
    n = name.lower().replace(" ", "")
    if not n:
        return None
    if "exfat" in n or "ntfs" in n or "apfs" in n:
        return False
    if "fat" in n or "ms-dos" in n or "hfs" in n or "macosextended" in n:
        return True
    return None


# ------------------------------------------------------------- audio files --
def audio_problem(path):
    """why the deck may refuse this WAV / AIFF, "" = nothing found. Only the
    header is read; other kinds are judged by their name (kind())."""
    try:
        with open(path, "rb") as f:
            h = f.read(12)
            if h[:4] in (b"RIFF", b"RF64") and h[8:12] == b"WAVE":
                if h[:4] == b"RF64":
                    return "a RF64 WAV"
                order, want = "little", b"fmt "
            elif h[:4] == b"FORM" and h[8:12] in (b"AIFF", b"AIFC"):
                order, want = "big", b"COMM"
            else:
                return "not a WAV or AIFF inside" if path.lower().endswith((".wav", ".aif", ".aiff")) else ""
            for _ in range(200):
                c = f.read(8)
                if len(c) < 8:
                    return "no audio header"
                n = int.from_bytes(c[4:8], order)
                if c[:4] != want:
                    f.seek(n + (n & 1), 1)
                    continue
                d = f.read(min(n, 64))
                if want == b"fmt ":
                    tag, ch, rate, bits = (int.from_bytes(d[a:b], "little") for a, b in ((0, 2), (2, 4), (4, 8), (14, 16)))
                    if tag == 0xFFFE:
                        return "a WAV of the \"extensible\" kind"
                    if tag != 1:
                        return "not plain PCM"
                else:
                    ch, bits = int.from_bytes(d[0:2], "big"), int.from_bytes(d[6:8], "big")
                    e, m = int.from_bytes(d[8:10], "big") & 0x7FFF, int.from_bytes(d[10:18], "big")
                    rate = round(m * 2.0 ** (e - 16383 - 63))
                    if h[8:12] == b"AIFC" and d[18:22] not in (b"NONE", b"sowt", b"twos"):
                        return "a compressed or float AIFF"
                if rate not in RATES:
                    return f"{rate / 1000:g} kHz"
                if bits not in (16, 24):
                    return f"{bits} bit"
                return "" if ch in (1, 2) else f"{ch} channels"
            return "no audio header"
    except OSError:
        return "can't be read"


def kind(path):
    """"ok" stock deck plays it, "mod" with the FLAC mod, "no" never"""
    e = os.path.splitext(path)[1].lower()
    if e in (".mp3", ".wav", ".aif", ".aiff", ".m4a", ".aac", ".mp4"):
        return "ok"
    return "mod" if e in (".flac", ".fla", ".opus") else "no"


# --------------------------------------------------------------- mods file --
def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def write_note(stick, app, args, design=None):
    """what the PACK.BIN next to it was made from (args: no paths in it)"""
    p = os.path.join(stick, "XDJMODS")
    with open(os.path.join(p, NOTE), "w", encoding="utf-8") as f:
        json.dump({"app": app, "args": args, "design": design, "pack": _sha(os.path.join(p, "PACK.BIN"))}, f, indent=1)


def mods_state(stick, app, args, design=None):
    """-> {"state": none | unknown | same | choices | app, "text"}"""
    p = os.path.join(stick or "", "XDJMODS", "PACK.BIN")
    if not stick or not os.path.isfile(p):
        return {"state": "none", "text": "No mods file on this stick yet."}
    try:
        with open(os.path.join(os.path.dirname(p), NOTE), encoding="utf-8") as f:
            n = json.load(f)
        assert isinstance(n, dict) and n.get("pack") == _sha(p)
    except (OSError, ValueError, AssertionError):
        return {"state": "unknown", "text": "The mods file on this stick was made by an older version of the app. Write it again to be sure."}
    if n.get("args") != args or n.get("design") != design:
        return {"state": "choices", "text": "The mods file on this stick has other choices than the app now. Write it again to update it."}
    if n.get("app") != app:
        return {"state": "app", "text": f"The mods file on this stick was made with version {str(n.get('app'))[:12]}. Write it again to get this version's fixes."}
    return {"state": "same", "text": "The mods file on this stick matches your choices."}


# ------------------------------------------------------ ready for tonight? --
def check(stick, rows, stems_files=(), mods=None, look_chosen=False, flac_on=False):
    """rows / stems_files = the app's library scan. -> [{level, title, text,
    items, fix}] worst first; level bad | warn | ok | info"""
    out = []

    def add(level, title, text="", items=(), fix=None):
        out.append({"level": level, "title": title, "text": text, "items": list(items)[:200], "n": len(items), "fix": fix})
    if not stick or not os.path.isdir(stick):
        add("bad", "No stick", "Choose your USB stick in Settings first.")
        return out
    fs = filesystem(stick)
    if fs_ok(fs) is False:
        add("bad", f"The deck can't read this stick ({fs})", "Format it as FAT32 (this erases it) and export from rekordbox again.")
    elif fs_ok(fs):
        add("ok", "Stick format", fs)
    db, tracks = None, []
    try:
        db = _pdb(stick)
        tracks = list(db.tracks)
    except FileNotFoundError:
        add("bad", "No rekordbox library", "The deck will only show folders. Export your playlists to this stick from rekordbox.")
    except Exception as e:
        add("bad", "The rekordbox library can't be read", f"Export to this stick again from rekordbox. ({type(e).__name__})")
    by = {os.path.normcase(os.path.normpath(r["dir"])): r for r in rows}
    gone, plain, flac, never, odd = [], [], [], [], []
    seen = set()
    if db:
        todo = [(t.title or t.filename or "?", _join(stick, t.file_path), t.analyze_path) for t in tracks]
    else:
        todo = [(r["title"], r["audio"], r["dir"]) for r in rows]
    for name, audio, an in todo:
        seen.add(os.path.normcase(audio))
        if not os.path.isfile(audio):
            gone.append(name)
            continue
        if kind(audio) == "no":
            never.append(name)
        elif kind(audio) == "mod":
            flac.append(name)
        elif audio.lower().endswith((".wav", ".aif", ".aiff")):
            why = audio_problem(audio)
            if why:
                odd.append(f"{name}: {why}")
        r = by.get(os.path.normcase(os.path.normpath(os.path.dirname(str(an or "").replace("\\", "/").lstrip("/")) if db else an)))
        if not r or not r.get("bpm"):
            plain.append(name)
    if gone:
        add("bad", f"{_n(gone, 'track')} whose file is missing", "They show in the list but won't load. Export them again.", gone)
    if never:
        add("bad", f"{_n(never, 'track')} in a format the deck doesn't play", "Convert them to MP3, AIFF or WAV.", never)
    if odd:
        add("warn", f"{_n(odd, 'track')} the deck may refuse", "It wants 44.1 or 48 kHz, 16 or 24 bit, plain WAV or AIFF. Convert these.", odd)
    if flac:
        add("ok" if flac_on else "warn", f"{_n(flac, 'FLAC or Opus track')}",
            "They play with the FLAC mod, which is ticked." if flac_on else "A deck without the FLAC mod won't play them. Tick FLAC playback, or bring MP3 or AIFF copies.", flac)
    if plain:
        add("warn", f"{_n(plain, 'track')} not analysed", "No BPM, beat grid or waveform until the deck has worked them out. Analyse them in rekordbox and export again.", plain)
    need = [r["title"] for r in rows if r.get("exists") and not r.get("three_band")]
    if need:
        add("warn", f"{_n(need, 'track')} without 3-band waveforms", "They show RGB instead.", need, "3band")
    fix = [s["path"] for s in stems_files if not s.get("exact")]
    if fix:
        add("warn", f"{_n(fix, 'stems file')} made by an older version", "Muting works, but slower and less clean until they are repaired.", fix, "stems")
    if mods:
        add({"same": "ok", "none": "info"}.get(mods["state"], "warn"), "Mods file", mods["text"], fix=None if mods["state"] == "same" else "pack")
        if mods["state"] != "none" and not os.path.isfile(os.path.join(stick, "XDJMODS", "LOOKS.BIN")):
            add("warn" if look_chosen else "info", "No looks file", "UTILITY > SCREEN LOOK will say NOT ON STICK. Writing the mods file again adds it.", fix="pack")
    try:
        import shutil
        free = shutil.disk_usage(stick).free
        if free < 100_000_000:
            add("warn", f"Only {free // 1_000_000} MB free", "The deck saves your play history and settings on the stick. Leave some room.")
    except OSError:
        pass
    if todo and not gone and not never and not odd:
        add("ok", f"All {len(todo)} tracks are there", "")
    order = {"bad": 0, "warn": 1, "info": 2, "ok": 3}
    out.sort(key=lambda c: order[c["level"]])
    return out


# --------------------------------------------------------------- cue sheet --
def playlists(stick):
    """[{id, name, n}] with their folder in the name; id 0 = every track"""
    db = _pdb(stick)
    node = {n.id: n for n in db.playlist_tree}
    cnt = {}
    for e in db.playlist_entries:
        cnt[e.playlist_id] = cnt.get(e.playlist_id, 0) + 1

    def full(n):
        p, k = [n.name], n
        while k.parent_id in node and len(p) < 8:
            k = node[k.parent_id]
            p.append(k.name)
        return " / ".join(reversed(p))
    out = [{"id": n.id, "name": full(n), "n": cnt.get(n.id, 0)} for n in node.values() if not n.is_folder and cnt.get(n.id)]
    out.sort(key=lambda p: p["name"].lower())
    return [{"id": 0, "name": "All tracks", "n": len(list(db.tracks))}] + out


def _t(ms):
    s = int(ms) // 1000
    return f"{s // 60}:{s % 60:02d}"


def sheet(stick, pid, read_cues):
    """the page (HTML text) of playlist pid; read_cues(bytes) = anlz_cues"""
    db = _pdb(stick)
    tr = {t.id: t for t in db.tracks}
    art, key = {a.id: a.name for a in db.artists}, {k.id: k.name for k in db.keys}
    if pid:
        name = next((p["name"] for p in playlists(stick) if p["id"] == pid), None)
        if name is None:
            raise ValueError("no such playlist on this stick")
        ts = [tr[e.track_id] for e in sorted((e for e in db.playlist_entries if e.playlist_id == pid),
                                             key=lambda e: e.entry_index) if e.track_id in tr]
    else:
        name, ts = "All tracks", sorted(tr.values(), key=lambda t: (t.title or "").lower())
    e, rows, total = html.escape, [], 0
    for i, t in enumerate(ts, 1):
        cues = {}
        base = os.path.splitext(_join(stick, t.analyze_path))[0]
        for x in (".DAT", ".EXT"):
            try:
                with open(base + x, "rb") as f:
                    cues.update(read_cues(f.read()))
            except (OSError, ValueError, IndexError):
                pass
        c = " ".join(f"<b>{'ABCDEFGH'[n - 1]}</b>&nbsp;{_t(ms)}" for n, ms in sorted(cues.items()) if 1 <= n <= 8)
        total += t.duration
        rows.append(f"<tr><td class=n>{i}</td><td><b>{e(t.title or t.filename or '?')}</b><br><span>{e(art.get(t.artist_id) or '')}</span></td>"
                    f"<td class=n>{t.tempo / 100:.1f}</td><td>{e(key.get(t.key_id) or '')}</td><td class=n>{_t(t.duration * 1000)}</td><td class=c>{c}</td></tr>")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>{e(name)} - cue sheet</title>
<style>body{{font:13px/1.35 system-ui,Arial,sans-serif;margin:24px;color:#111;background:#fff}}h1{{font-size:20px;margin:0 0 2px}}
p{{margin:0 0 14px;color:#555}}table{{border-collapse:collapse;width:100%}}th{{text-align:left;font-size:11px;color:#555}}
td,th{{padding:5px 8px 5px 0;border-bottom:1px solid #ccc;vertical-align:top}}td span{{color:#555}}.n{{text-align:right;white-space:nowrap;padding-right:14px}}
.c{{line-height:1.6}}tr{{break-inside:avoid}}thead{{display:table-header-group}}button{{float:right;font:inherit;padding:6px 14px}}
@media print{{button{{display:none}}body{{margin:0}}}}</style>
<button onclick="print()">Print</button><h1>{e(name)}</h1><p>{len(ts)} tracks, {total // 3600} h {total // 60 % 60:02d} min</p>
<table><thead><tr><th class=n>#</th><th>Track</th><th class=n>BPM</th><th>Key</th><th class=n>Length</th><th>Hot cues</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></html>
"""
