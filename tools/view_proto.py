#!/usr/bin/env python3
"""view_proto.py -- EMULATOR PROTOTYPE of the view modes (no deck code yet).

The real firmware keeps running; we only change how its screen is put
together (measured 2026-12-08, tools: scratchpad dl.py):
  * the screen = 8 "present" lists per frame, one textured quad each:
    UI layer 0x09D52B00 (800x480), centre waveform layer 504x143 at
    (116,170), overview 504x34 at (116,407), position bars, minute ticks,
    playhead marker, cue-marker layer 528x60 at (108,399);
  * the UI layer is rebuilt every frame: 4 clear fills + ~68 artwork
    sprites (one list each); the title text is CPU-drawn into it.
The prototype (what a deck module would do, done here in Python on the
display lists before the 2D engine runs them):
  1. present lists: move/stretch the waveform layers into the view's layout
  2. UI lists: NOP the clears and every stock sprite (except the phase
     meter rows, which are MOVED to the view's phase row spot)
  3. our chrome (the static mock-up, deck-screen render) is written into the
     UI layer once; the layer keeps it because nothing clears it now
  4. each frame: the changing fields (time, tempo, BPM, track, key) are
     redrawn from live RAM values, in League Spartan
  5. the stock title text (CPU-drawn, any language) is lifted from where
     the firmware draws it and placed in the view's title spot

    .venv/bin/python tools/view_proto.py [--view 3000|1500x] [SNAPSHOT]
    -> screenshots/view_proto/{view}_{0,1,2}.png
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path[:0] = [".", "tools"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
os.environ["XDJ_TDG_C"] = "0"
os.environ["XDJ_MOCK_DECK"] = "1"
from emu.machine import Machine          # noqa: E402
from emu import tdg as T                 # noqa: E402
from ghosttap_emu import fb_png          # noqa: E402
import view_mockup as V                  # noqa: E402

UI = 0x09D52B00
FBS = (0x0E780000, 0x0E83B800)
POSMS, LEN150 = 0x0C0E6D20, 0x0BA3C050
BPM100, PITCH = 0x09D24692, 0x0B6C3ED0
MODEW = 0x0BA371D4
KEYSTR = 0x09D30430
NOPW = 0x08000000

# stock UI-layer pieces we keep, moved by (dx, dy): the phase meter rows
# (empty: the view's phase rows come from our own phase meter module on the
# deck; the stock rows would sit under the stock title text, which the
# firmware redraws every frame where the 3000 puts its phase rows)
PHASE_SRC = set()


def layout(view):
    """per view: where the stock live layers go (src layer size -> dst box)
    and the phase-row shift. Boxes from tools/view_mockup.py geometry."""
    if view == "3000":
        wave = (0, 142, 799, 284)          # stock 504x143 stretched full width
        ov = (80, 410, 700, 443)           # overview 504x34
        phase = (-98, -31)                 # stock rows y117/138 -> y86/107
    else:
        wave = (0, 141, 799, 283)          # centred on y 212
        ov = (78, 418, 790, 451)
        phase = (0, 0)
    return wave, ov, phase


def mapx(x, ov):
    """stock overview x (116..619) -> view x"""
    return ov[0] + (x - 116) * (ov[2] - ov[0] + 1) / 504.0


class Proto:
    def __init__(self, m, view):
        self.m, self.view = m, view
        self.mem = m.mem
        self.wave, self.ov, self.phase = layout(view)
        self.chrome = None
        self.chrome_done = False
        self.title_px = None              # cached lifted title text (mask)
        self.frames = 0

    # -- static chrome: the deck-screen mock-up with the live parts erased
    def build_chrome(self):
        data = V.load(V.DEF_DIR)
        w7, w6, beats, cues, path = data
        V.set_track(w7, w6)
        img = V.render(self.view, w7, w6, beats, {}, "", "", 0.0, 128.0, "",
                       "stock", ph=V.phrases(V.DEF_DIR) if self.view == "1500x" else None,
                       other=None)
        img = img.convert("RGB")
        d = ImageDraw.Draw(img)
        bgtop = img.getpixel((300, 30))
        if self.view == "3000":
            erase = [((60, 0, 445, 60), bgtop),        # artwork + title lines
                     ((0, 120, 800, 300), (0, 0, 0)),   # waveform band
                     ((96, 340, 150, 380), (0, 0, 0)),  # track number
                     ((268, 336, 525, 384), (0, 0, 0)), # time
                     ((540, 340, 660, 384), (0, 0, 0)), # tempo
                     ((704, 340, 790, 384), (0, 0, 0)), # BPM inside the box
                     ((60, 388, 722, 472), (0, 0, 0)),  # overview + ruler
                     ((736, 440, 798, 472), (0, 0, 0))] # key
        else:
            erase = [((56, 0, 382, 50), bgtop),        # artwork + title lines
                     ((0, 104, 800, 318), (0, 0, 0)),   # waveform band
                     ((70, 362, 116, 393), (0, 0, 0)),  # track number
                     ((244, 362, 409, 399), (0, 0, 0)), # time
                     ((414, 364, 487, 392), (0, 0, 0)), # tempo
                     ((614, 360, 683, 393), (0, 0, 0)), # BPM
                     ((60, 400, 712, 472), (0, 0, 0))]  # overview + phrases
        for box, col in erase:
            d.rectangle(box, fill=col)
        self.chrome = np.asarray(img).astype(np.uint32)
        r, g, b = self.chrome[..., 0] >> 3, self.chrome[..., 1] >> 2, self.chrome[..., 2] >> 3
        self.chrome565 = ((r << 11) | (g << 5) | b).astype("<u2")

    def write_rect(self, arr565, x, y):
        h, w = arr565.shape
        for j in range(h):
            self.mem.w_block(UI + ((y + j) * 800 + x) * 2, arr565[j].tobytes())

    def read_rect(self, x, y, w, h):
        rows = [np.frombuffer(bytes(self.mem.r_block(UI + ((y + j) * 800 + x) * 2, w * 2)), "<u2")
                for j in range(h)]
        return np.stack(rows)

    # -- dynamic fields
    def fields(self):
        mem = self.mem
        ln = mem.r32(LEN150) * 20 // 3
        pos = mem.r32(POSMS)
        rem = max(ln - pos, 0)
        bpm = mem.r16(BPM100)
        pitch = mem.r16(PITCH)
        pitch = pitch - 0x10000 if pitch & 0x8000 else pitch
        live_bpm = bpm * (10000 + pitch) / 10000.0 / 100.0
        key = "".join(chr(mem.r16(KEYSTR + 2 * i)) for i in range(4)).split("\0")[0]
        if not V_KEY_OK(key):
            key = ""
        return rem, pitch, live_bpm, key

    def draw_fields(self):
        rem, pitch, bpm, key = self.fields()
        img = Image.fromarray(self.chrome.astype(np.uint8))
        d = ImageDraw.Draw(img)
        V.FONTSET[0] = self.view
        f, t = V.font, V.text
        s = int(rem // 1000)
        big = f"{s // 60:02d}:{s % 60:02d}"
        ms = f".{rem % 1000:03d}"
        ps = f"{'+' if pitch >= 0 else '-'}{abs(pitch) / 100:.2f}"
        bs = f"{bpm:.1f}"
        if self.view == "3000":
            fb = f(46, light=True)
            t(d, (122, 358), "01", f(30, light=True), anchor="mm")
            t(d, (273, 377), big, fb, anchor="ls")
            bw = V.text_width(d, big, fb)
            t(d, (275 + bw, 377), ms, f(24, light=True), anchor="ls")
            t(d, (630, 377), ps, f(32, light=True), anchor="rs")
            t(d, (764, 377), bs[:-2], f(40, light=True), fill=V.ORANGE, anchor="rs")
            t(d, (765, 377), bs[-2:], f(22, light=True), fill=V.ORANGE, anchor="ls")
            if key:
                t(d, (790, 463), key, f(26), anchor="rs")
            ln = self.mem.r32(LEN150) // 150
            t(d, (135, 34), f"{ln // 60:02d}:{ln % 60:02d}    "
              f"{self.mem.r16(BPM100) / 100:.1f}    {key}", V.tfont(17))
            boxes = [(130, 30, 445, 58), (96, 340, 150, 380), (268, 336, 525, 384), (540, 340, 660, 384),
                     (704, 340, 790, 384), (736, 440, 798, 472)]
        else:
            fb = f(42, light=True)
            t(d, (92, 376), "01", f(20), anchor="mm")
            t(d, (248, 396), big, fb, anchor="ls")
            bw = V.text_width(d, big, fb)
            t(d, (250 + bw, 396), ms, f(20, light=True), anchor="ls")
            t(d, (482, 389), ps, f(20, light=True), anchor="rs")
            t(d, (664, 386), bs[:-2], f(30, light=True), anchor="rs")
            t(d, (665, 386), bs[-2:], f(16, light=True), anchor="ls")
            ln = self.mem.r32(LEN150) // 150
            t(d, (115, 31), f"{ln // 60:02d}:{ln % 60:02d}", V.tfont(13))
            t(d, (165, 31), "|", V.tfont(13), fill=V.DIM)
            t(d, (176, 31), f"{self.mem.r16(BPM100) / 100:.1f}", V.tfont(13))
            if key:
                t(d, (216, 31), "|", V.tfont(13), fill=V.DIM)
                t(d, (227, 31), key, V.tfont(13))
            boxes = [(110, 28, 380, 48), (70, 362, 116, 393), (244, 362, 409, 399),
                     (414, 364, 487, 392), (614, 362, 683, 393)]
        a = V.rgb565(img)
        arr = np.asarray(a).astype(np.uint32)
        r, g, b = arr[..., 0] >> 3, arr[..., 1] >> 2, arr[..., 2] >> 3
        out = ((r << 11) | (g << 5) | b).astype("<u2")
        for x0, y0, x1, y1 in boxes:
            self.write_rect(out[y0:y1, x0:x1], x0, y0)

    # -- the stock title: lift the CPU-drawn text, place it in the view
    STOCK_TITLE = (138, 79, 790, 102)
    TITLE_W = 498                         # title text stops before the key icon (x 636)

    def title(self):
        x0, y0, x1, y1 = self.STOCK_TITLE
        cur = self.read_rect(x0, y0, x1 - x0, y1 - y0)
        under = self.chrome565[y0:y1, x0:x1]
        diff = cur != under
        if diff.sum() > 40:                   # firmware (re)drew the title
            lum = ((cur >> 11) & 31) * 8
            self.title_px = np.where(diff, lum, 0).astype(np.uint8)
            self.write_rect(under, x0, y0)    # our chrome back
        if self.title_px is None:
            return
        tx, ty = (134, 8) if self.view == "3000" else (122, 4)
        h = self.title_px.shape[0]
        w = min(self.TITLE_W, (445 if self.view == "3000" else 380) - tx)
        cols = np.nonzero(self.title_px[:, :w].any(0))[0]
        if len(cols) and cols[-1] >= w - 2:            # cut mid-letter: fade the end
            fade = np.clip((np.arange(w) - (w - 24)) / 24.0, 0, 1)
            self.title_px = self.title_px.copy()
            self.title_px[:, :w] = (self.title_px[:, :w] * (1 - fade)).astype(np.uint8)
        bg = self.chrome565[ty:ty + h, tx:tx + w].astype(np.uint32)
        a = self.title_px[:, :w].astype(np.uint32)
        def ch(v, sh, mx):
            c = (v >> sh) & mx
            return c + ((mx - c) * a // 255)
        out = ((ch(bg, 11, 31) << 11) | (ch(bg, 5, 63) << 5) | ch(bg, 0, 31)).astype("<u2")
        self.write_rect(out, tx, ty)

    # -- display-list rewriting
    def ui_list(self, pc):
        rd, wr = self.mem.r32, self.mem.w32
        p = pc
        clips = []
        for _ in range(64):
            w = rd(p)
            op = w >> 24
            if op == 0x00:
                return
            if op == 0x18:
                if (rd(p + 4) & 0xFFFF) in (0xD4, 0xD8):
                    clips.append(p)
                p += 12
            elif op == 0x40 or op == 0x48:
                p += 8
            elif op in (0x08, 0x12):
                p += 4
            elif op == 0xA0 or op == 0xA2:
                for k in range(6):
                    wr(p + 4 * k, NOPW)
                p += 24
            elif op == 0x82:
                src = self.cur_src
                if src in PHASE_SRC:
                    for c in clips:                  # the list clips to the old spot
                        wr(c + 8, 0 if (rd(c + 4) & 0xFFFF) == 0xD4 else 0x031F01DF)
                    dx, dy = self.phase
                    for k in range(4):
                        v = rd(p + 16 + 4 * k)
                        x, y = T._xy(v)
                        wr(p + 16 + 4 * k, ((x + dx) & 0xFFFF) << 16 | ((y + dy) & 0xFFFF))
                else:
                    for k in range(8):
                        wr(p + 4 * k, NOPW)
                p += 32
            elif op == 0x80:
                for k in range(6):
                    wr(p + 4 * k, NOPW)
                p += 24
            elif op == 0xB0:
                n = rd(p + 4) & 0xFFFF
                for k in range(3 + n):
                    wr(p + 4 * k, NOPW)
                p += 12 + 4 * n
            else:
                return

    def present(self, pc, src):
        rd, wr = self.mem.r32, self.mem.w32
        p = pc
        for _ in range(16):
            w = rd(p)
            op = w >> 24
            if op == 0:
                return
            if op == 0x18:
                if (rd(p + 4) & 0xFFFF) == 0x4C:
                    src = rd(p + 8)
                p += 12
            elif op in (0x40, 0x48):
                p += 8
            elif op in (0x08, 0x12):
                p += 4
            elif op == 0x82:
                sw, sh = T._xy(rd(p + 8))
                pts = [T._xy(rd(p + 16 + 4 * k)) for k in range(4)]
                box = self.place(src, sw, sh, pts)
                if box:
                    x0, y0, x1, y1 = box
                    for k, (x, y) in enumerate(((x0, y0), (x1, y0), (x1, y1), (x0, y1))):
                        wr(p + 16 + 4 * k, (x & 0xFFFF) << 16 | (y & 0xFFFF))
                p += 32
            else:
                return

    def place(self, src, sw, sh, pts):
        x0, y0 = pts[0]
        if src == UI:
            return None
        if (sw, sh) == (504, 143):
            return self.wave
        ov = self.ov
        oy = ov[1] - 407
        if (sw, sh) == (504, 34):
            return ov
        nx = int(round(mapx(x0, ov)))
        nw = int(round(sw * (ov[2] - ov[0] + 1) / 504.0)) if sw >= 400 else sw
        return (nx, y0 + oy, nx + nw - 1, y0 + oy + sh - 1)

    def hook(self, tdg, pc):
        dst = tdg.reg.get(0x50, 0)
        if self.mem.r32(MODEW) != 1:
            return
        if dst == UI:
            self.cur_src = self.first_src(pc, tdg.reg.get(0x4C, 0))
            if not self.chrome_done:
                self.write_rect(self.chrome565, 0, 0)
                self.chrome_done = True
            self.ui_list(pc)
        elif dst in FBS:
            src = self.first_src(pc, tdg.reg.get(0x4C, 0))
            if src == UI:
                self.title()
                self.draw_fields()
                self.frames += 1
            self.present(pc, src)

    def first_src(self, pc, default):
        rd = self.mem.r32
        p = pc
        for _ in range(16):
            w = rd(p)
            op = w >> 24
            if op == 0x18:
                if (rd(p + 4) & 0xFFFF) == 0x4C:
                    return rd(p + 8)
                p += 12
            elif op in (0x40, 0x48):
                p += 8
            elif op in (0x08, 0x12):
                p += 4
            else:
                return default
        return default


TITLE, ARTIST = 0x09D283E0, 0x09D285E0     # loaded track info (UTF-16, 0x100 B each)


def ustr(mem, a, n=0x100):
    b = mem.r_block(a, n) or b""
    return b.decode("utf-16-le", "replace").split("\0")[0]


def find_anlz(stick, fname):
    """ANLZ folder of the loaded file (PPTH ends with its name)"""
    import glob
    import make_3band as M3
    for d in glob.glob(os.path.join(stick, "PIONEER/USBANLZ/*/*")):
        p = M3.track_path(stick, d)
        if p and os.path.basename(p).startswith(fname):
            return d
    return None


class LiveView(Proto):
    """our renderer draws the whole view from live values; every stock
    UI sprite and every stock live layer is switched off"""

    def __init__(self, m, view, anlz):
        super().__init__(m, view)
        w7, w6, beats, cues, path = V.load(anlz)
        V.set_track(w7, w6)
        self.track = (w7, w6, beats, cues)
        self.ph = V.phrases(anlz)
        self.render_next = True

    def live_image(self):
        mem = self.mem
        w7, w6, beats, cues = self.track
        pos = mem.r32(POSMS) / 1000.0
        bpm = mem.r16(BPM100)
        pitch = mem.r16(PITCH)
        pitch = pitch - 0x10000 if pitch & 0x8000 else pitch
        key = "".join(chr(mem.r16(KEYSTR + 2 * i)) for i in range(4)).split("\0")[0]
        key = key if V_KEY_OK(key) else ""
        img = V.render(self.view, w7, w6, beats, cues, ustr(mem, TITLE),
                       ustr(mem, ARTIST), pos, bpm * (10000 + pitch) / 1e6, key,
                       "stock", ph=self.ph if self.view == "1500x" else None, other=None)
        a = np.asarray(V.rgb565(img)).astype(np.uint32)
        r, g, b = a[..., 0] >> 3, a[..., 1] >> 2, a[..., 2] >> 3
        return ((r << 11) | (g << 5) | b).astype("<u2")

    def hook(self, tdg, pc):
        if self.mem.r32(MODEW) != 1:
            return
        dst = tdg.reg.get(0x50, 0)
        if dst == UI:
            self.cur_src = None
            self.ui_list(pc)
        elif dst in FBS:
            src = self.first_src(pc, tdg.reg.get(0x4C, 0))
            if src == UI:
                if self.render_next:
                    self.last = self.live_image()
                    self.write_rect(self.last, 0, 0)
                    self.render_next = False
                elif getattr(self, "last", None) is not None:
                    # the firmware's own title/key text is CPU-drawn into the
                    # stock title band every frame; the deck module stops
                    # those writes -- here we put our pixels back instead
                    self.write_rect(self.last[76:105], 0, 76)
                self.frames += 1
            else:                                  # stock live layer: off
                self.nop_quads(pc)

    def nop_quads(self, pc):
        rd, wr = self.mem.r32, self.mem.w32
        p = pc
        for _ in range(16):
            op = rd(p) >> 24
            if op == 0:
                return
            if op == 0x18:
                p += 12
            elif op in (0x40, 0x48):
                p += 8
            elif op in (0x08, 0x12):
                p += 4
            elif op == 0x82:
                for k in range(8):
                    wr(p + 4 * k, NOPW)
                p += 32
            else:
                return


def V_KEY_OK(s):
    if not s or len(s) > 3:
        return False
    if s[0] not in "ABCDEFG":
        return False
    rest = s[1:]
    return rest in ("", "m", "#", "b", "#m", "bm")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("snap", nargs="?", default="cache/user_icbto_playing.pkl")
    ap.add_argument("--view", default="3000", choices=("3000", "1500x"))
    ap.add_argument("--shots", type=int, default=3)
    ap.add_argument("--live", action="store_true", default=True,
                    help="our renderer draws the whole view (default)")
    ap.add_argument("--lift", dest="live", action="store_false",
                    help="older test: stretch the stock waveform layers")
    a = ap.parse_args()
    out = "screenshots/view_proto"
    os.makedirs(out, exist_ok=True)
    m = Machine.load(a.snap)
    m.mem.tdg_cexec = None
    fname = ustr(m.mem, 0x0A50280A, 0x200).split("/")[-1].split(" (")[0]
    anlz = find_anlz(V.STICK, fname)
    print("loaded file", fname, "->", anlz)
    if a.live and anlz:
        pr = LiveView(m, a.view, anlz)
    else:
        pr = Proto(m, a.view)
        pr.build_chrome()
    orig = T.TDG.run_from

    def rf(self, pc, n, limit=200000):
        try:
            pr.hook(self, pc)
        except Exception as e:                  # never break the firmware
            print("hook error:", e)
        return orig(self, pc, n, limit)
    T.TDG.run_from = rf
    for i in range(a.shots):
        m.cpu.run(limit=38_000_000)
        pr.render_next = True                     # redraw once per shot (Python is slow)
        m.cpu.run(limit=2_000_000)
        p = f"{out}/{a.view}_{i}.png"
        fb_png(m, p)
        print(p, "frames", pr.frames)
    return 0


if __name__ == "__main__":
    sys.exit(main())
