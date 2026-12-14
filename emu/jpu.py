"""JPU (JPEG unit, 0xFE980000) + VEU0 (picture scaler, 0xFE920000).

Only what the deck's cover decoder (0x08BD52CA) uses: decode one JPEG in two
steps (header, then picture) into a Y plane + CbCr plane, then two scaler
runs that turn it into RGB565 (80x28 list strip, 112x112 cover).
Registers as the firmware uses them:
  JPU  +00 mode (low 3 bits = format: 1 = 4:2:2, 2 = 4:2:0)  +04 command
       (1 start, 2 go on, 0x80 stop)  +38 int enable  +3C int status (8 header,
       0x400 done)  +44 error code (1 = none)  +A4 source  +B0 row bytes
       +B4 height  +B8 width  +BC Y  +C0 CbCr
  VEU  +00 start  +10 source row bytes  +14 size h<<16|w  +18 Y  +1C CbCr
       +30 destination row bytes  +34 destination  +54 scale (v<<16|h, 0 = 1:1)
       +A4 int status
"""
import io

JPU, VEU = 0x1E980000, 0x1E920000


class Pictures:
    def __init__(self, dev):
        self.dev = dev
        self.r = {}
        self.img = None
        self.decodes = []                  # (width, height, format) log

    def covers(self, a):
        a &= 0x1FFFFFFF
        return JPU <= a < JPU + 0x140 or VEU <= a < VEU + 0x100

    def get(self, a):
        return self.r.get(a, 0)

    def read(self, a, size):
        a &= 0x1FFFFFFF
        v = self.r.get(a & ~3, 0) >> (8 * (a & 3))
        return v & ((1 << (8 * size)) - 1)

    def write(self, a, size, val):
        a &= 0x1FFFFFFF
        w, sh = a & ~3, 8 * (a & 3)
        m = ((1 << (8 * size)) - 1) << sh
        v = (self.r.get(w, 0) & ~m) | ((val << sh) & m)
        if w == JPU + 0x3C or w == VEU + 0xA4:         # status: writing 0 clears
            v &= self.r.get(w, 0)
        self.r[w] = v
        # stores may come a byte at a time: act on the low byte (low bits only)
        if a == JPU + 4 and val & 0xFF:
            self.command(val & 0xFF)
        elif a == VEU and val & 1:
            self.r[VEU] = 0
            self.scale()

    def command(self, c):
        mem = self.dev.mem
        if c & 0x80:
            self.img = None
        elif c == 1:
            from PIL import Image, JpegImagePlugin
            src = 0x08000000 | (self.get(JPU + 0xA4) & 0x07FFFFFF)
            raw = bytes(mem.r8(src + i) for i in range(0x79000))
            fmt = 0
            try:
                im = Image.open(io.BytesIO(raw))
                fmt = {1: 1, 2: 2}.get(JpegImagePlugin.get_sampling(im), 0)
                if im.mode != "RGB" or im.info.get("progressive"):
                    fmt = 0                             # the chip can't: software path
                self.img = im
                self.r[JPU + 0xB4], self.r[JPU + 0xB8] = im.size[1], im.size[0]
            except Exception:
                self.img = None
            self.r[JPU] = (self.get(JPU) & ~7) | fmt
            self.r[JPU + 0x44] = 1
            self.done(JPU + 0x3C, 8, "JPUI")
        elif c == 2 and self.img is not None:
            w, h = self.img.size
            fmt, st = self.get(JPU) & 7, self.get(JPU + 0xB0)
            y, cb, cr = self.img.convert("YCbCr").split()
            ch = h if fmt == 1 else (h + 1) // 2
            cb, cr = (p.resize(((w + 1) // 2, ch)).tobytes() for p in (cb, cr))
            y = y.tobytes()
            Y, C = (0x08000000 | (self.get(JPU + o) & 0x07FFFFFF) for o in (0xBC, 0xC0))
            cw = (w + 1) // 2
            for j in range(h):
                for i in range(w):
                    mem.w8(Y + j * st + i, y[j * w + i])
            for j in range(ch):
                for i in range(cw):
                    mem.w8(C + j * st + 2 * i, cb[j * cw + i])
                    mem.w8(C + j * st + 2 * i + 1, cr[j * cw + i])
            self.decodes.append((w, h, fmt))
            self.done(JPU + 0x3C, 0x400, "JPUI")

    def scale(self):
        mem, g = self.dev.mem, self.get
        st, sz = g(VEU + 0x10), g(VEU + 0x14)
        w, h = sz & 0xFFFF, sz >> 16
        Y, C, D = (0x08000000 | (g(VEU + o) & 0x07FFFFFF) for o in (0x18, 0x1C, 0x34))
        ds, sc = g(VEU + 0x30), g(VEU + 0x54)
        # rows: 4:2:0 (st == w) has one colour row per two
        full = st == 2 * w
        dw = ds // 2
        dh = h if not sc else min(dw, 112)
        for j in range(dh):
            sy = j * h // dh
            cy = sy if full else sy // 2
            for i in range(dw):
                sx = i * w // dw
                yy = mem.r8(Y + sy * st + sx)
                u = mem.r8(C + cy * st + (sx & ~1)) - 128
                v = mem.r8(C + cy * st + (sx & ~1) + 1) - 128
                r = min(255, max(0, int(yy + 1.402 * v)))
                gg = min(255, max(0, int(yy - 0.344 * u - 0.714 * v)))
                b = min(255, max(0, int(yy + 1.772 * u)))
                mem.w16(D + j * ds + 2 * i, (r >> 3) << 11 | (gg >> 2) << 5 | b >> 3)
        self.done(VEU + 0xA4, 1, "VEU0I")

    def done(self, reg, bit, irq):
        self.r[reg] = self.r.get(reg, 0) | bit
        self.dev.raise_irq(irq)
