/* ve.c -- view engine: the deck draws a screen someone designed in Studio.
 * docs/VIEW_ENGINE.md has the plan; tools/viewengine/compile.py makes the
 * blob this reads (layout documented there).
 *
 * Main screen only (MODEW 1), MODS on, ve_on != 0, a valid blob:
 *  - every draw command in the UI-layer lists becomes a NOP (the TOUCH FX
 *    technique) and the CPU text drawer is skipped for pixels on the UI
 *    layer, so the firmware never paints over the design;
 *  - the background picture is painted once per UI-layer buffer (the deck
 *    double-buffers it), then only fields whose value changed are redrawn:
 *    their box is restored from the background, then the text is drawn;
 *  - the stock centre-waveform and overview layers are moved and scaled
 *    into the design's waveform / overview boxes (milestone 1). */
typedef unsigned char u8;
typedef signed char s8;
typedef unsigned short u16;
typedef short s16;
typedef unsigned int u32;
#define R32(a) (*(volatile u32 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R8(a)  (*(volatile u8 *)(a))
#define UNCACHED(p) (((u32)(p) & 0x1FFFFFFFu) | 0xA0000000u)

#define MODEW  0x0BA371D4u
#ifndef MSOFF
#define MSOFF  0x081DBDF1u
#endif
#define POSMS  0x0C0E6D20u      /* play position, ms */
#define LEN150 0x0BA3C050u      /* track length, 1/150 s */
#define BPM100 0x09D24692u      /* track BPM x100 */
#define TEMPO  0x0B6C4088u      /* s16 tempo, 0.01 % (deck-probed 2026-12-08; 0x0B6C3ED0 never moved) */
#define BEATN  0x0C0E6D2Cu      /* beat counter */
#define BEATB  0x0C0E6D3Cu      /* beat in bar 1..4 */
#define TITLE  0x09D283E0u      /* UTF-16 */
#define ARTIST 0x09D285E0u
#define KEYSTR 0x09D30430u      /* shared title-widget buffer: strict parse */
#define MTW    0x0B6C4308u      /* MASTER TEMPO, 1 = on */
#define BEATCNT 0x0BA3C05Cu     /* the player's beat grid: count ... */
#define BEATTAB 0x0BA3C060u     /*   {u32 ms, u32 bar 1..4} x count */
#define PREVIEW 0x0BA3BCCCu     /* loaded track's PWAV: 400 (height, whiteness) bytes pairs */
#define CTX_TAB 0x09826BE4u     /* ANLZ cache of this deck's own stick */
#define IDX_OFF 0x13B8u
#define PWAV_OFF 0xD9Cu
#define TAG_PWAV 0x56415750u
#define TAG_PWV6 0x36565750u
#define TAG_PWV7 0x37565750u
#define TAG_PWV5 0x35565750u
#define TAG_PWV4 0x34565750u
/* our own memory (emulator-checked; NOT deck-surveyed -- VIEW_ENGINE.md M4) */
#ifndef VE_RING
#define VE_RING 0x09A40000u     /* centre waveform ring, 2*w*h px, max 0x140000 B */
#endif
#define VE_RING_MAX 0x120000u
#define VE_MK   0x09B60000u     /* cue-marker layer, rebuilt unstretched: (w+16)*60 px, max 0x20000 B */
#define VE_MK_MAX 0x20000u
#define VE_S7   0x09B80000u     /* PWV7 copy, max 0x40000 B */
#define VE_S7_MAX 0x40000u
#define VE_S6   0x09BC0000u     /* PWV6 (or PWV4) copy, max 0x3000 B */
#define VE_S6_MAX 0x1000u

u32 ve_on = 1;
/* wall clock: the installer writes the Mac's time of day (seconds) and the
 * deck's 1 ms clock at that moment; 0xFFFFFFFF = not set (clock left blank) */
u32 ve_clk_s = 0xFFFFFFFFu, ve_clk_sys;
/* where the deck keeps tempo range / player / track number (deck-probed;
 * 0 = unknown: the field stays blank). Layout: address | width<<28 */
u32 ve_a_range, ve_a_player, ve_a_trackno;
#ifdef VE_DBG
u32 ve_dbg[64];
#endif
u32 ve_blob;                    /* address of the compiled design */
u32 ve_draws, ve_full, ve_fields, ve_stripped, ve_moved, ve_txtskip, ve_bad;

/* --------------------------------------------------------- the blob -- */
#define HDR(i) R32(ve_blob + 4u * (i))
#define H_MAGIC 0
#define H_TOTAL 2
#define H_BG 3
#define H_NF 4
#define H_FIELDS 5
#define H_NA 6
#define H_ATL 7
#define H_WAVE 8
#define H_OV 9
#define H_BG565 10
#define H_CTL 11
#define H_MISC 12
#define ZONES 0x080D5D38u       /* touch zones, 0x14 B {x, y, w, h, handler} */
#define OB(o) (ve_blob + HDR(H_OV) + (o))
/* overview style byte (blob ov +9): bit0 the CDJ previews' band weights
 * (mids x0.35, highs x0.2), bit1 the CDJ-3000 look (red/white played line,
 * long minute ticks, orange triangle), bit2 the CDJ-1500X look (white
 * baseline, playhead from above the box, white triangle) */
#define OVF() (HDR(H_OV) ? R8(OB(9)) : 0u)
#define OVWM() ((OVF() & 1u) ? 90u : 115u)
#define OVWH() ((OVF() & 1u) ? 51u : 64u)

typedef struct {
    u8 kind, ax, nseg, tab;
    s16 x, y, bx0, by0, bx1, by1;
    struct { u8 src, atlas; u16 col, wcol; } __attribute__((packed)) seg[3];
    u8 pad[2];
} __attribute__((packed)) field_t;

static int blob_ok(void)
{
    if (!ve_blob || (ve_blob & 3) || R32(ve_blob) != 0x31304556u) return 0;   /* "VE01" */
    u32 tot = HDR(H_TOTAL);
    if (tot < 64 || tot > 0x80000u) return 0;
    if (HDR(H_NF) > 64 || HDR(H_NA) > 16) return 0;
    return 1;
}

/* ------------------------------------------------------- the layer -- */
static u16 *L;
static int S;                   /* stride, pixels */

/* spots kept for stock buttons the design leaves out: the deck draws those
 * only when they change, so our background must never paint over them */
static int keep_row(int y, s16 *kx0, s16 *kx1)
{
    u32 m = HDR(H_MISC);
    if (!m) return 0;
    u32 n = R32(ve_blob + m);
    int c = 0;
    for (u32 i = 0; i < n && i < 32; i++) {
        u32 e = ve_blob + m + 4u + 8u * i;
        int ky = (s16)R16(e + 2), kh = (s16)R16(e + 6);
        if (y < ky || y > ky + kh) continue;
        kx0[c] = (s16)R16(e);
        kx1[c] = (s16)(kx0[c] + (s16)R16(e + 4) + 1);
        c++;
    }
    return c;
}

static void bg_rect(int x0, int y0, int x1, int y1)
{
    s16 kx0[32], kx1[32];
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > 800) x1 = 800;
    if (y1 > 480) y1 = 480;
    u32 bg = ve_blob + HDR(H_BG);
    for (int y = y0; y < y1; y++) {
        const u16 *r = (const u16 *)(bg + R32(bg + 4u * (u32)y));
        u16 *dst = L + y * S;
        int nk = keep_row(y, kx0, kx1);
        int x = 0;
        while (x < x1) {
            int n = r[0];
            u16 c = r[1];
            r += 2;
            if (!n) break;
            int a = x > x0 ? x : x0, b = x + n < x1 ? x + n : x1;
            if (!nk)
                for (int k = a; k < b; k++) dst[k] = c;
            else
                for (int k = a; k < b; k++) {
                    int in = 0;
                    for (int j = 0; j < nk && !in; j++) in = k >= kx0[j] && k < kx1[j];
                    if (!in) dst[k] = c;
                }
            x += n;
        }
    }
}

static inline u16 blend(u16 bg, u16 fg, int a)          /* a 0..3 */
{
    if (a >= 3) return fg;
    u32 br = bg >> 11, bgg = (bg >> 5) & 63, bb = bg & 31;
    u32 fr = fg >> 11, fgg = (fg >> 5) & 63, fb = fg & 31;
    u32 m = (u32)a * 85u;                                /* /3 as x85>>8 */
    br = (br * (256u - m) + fr * m) >> 8;
    bgg = (bgg * (256u - m) + fgg * m) >> 8;
    bb = (bb * (256u - m) + fb * m) >> 8;
    return (u16)(br << 11 | bgg << 5 | bb);
}

/* atlas: u32 bits u8 asc desc tabadv pad, 96 x {u16 off_lo u8 off_hi u8 w u8 h s8 dx s8 dy u8 adv} */
static u32 atlas(int i) { return ve_blob + HDR(H_ATL) + (u32)i * (8u + 96u * 8u); }

static int gadv(u32 a, int c)
{
    if (c < 32 || c > 127) c = '?';
    return R8(a + 8u + (u32)(c - 32) * 8u + 7u);
}

static void gdraw(u32 a, int c, int x, int y, u16 col, int clipx0, int clipx1)
{
    if (c < 32 || c > 127) c = '?';
    u32 e = a + 8u + (u32)(c - 32) * 8u;
    u32 off = R8(e) | R8(e + 1) << 8 | R8(e + 2) << 16;
    int w = R8(e + 3), h = R8(e + 4), dx = (s8)R8(e + 5), dy = (s8)R8(e + 6);
    const u8 *bits = (const u8 *)(ve_blob + R32(a));
    for (int j = 0; j < h; j++) {
        int yy = y + dy + j;
        if (yy < 0 || yy >= 480) continue;
        u16 *row = L + yy * S;
        for (int i = 0; i < w; i++) {
            int xx = x + dx + i;
            if (xx < clipx0 || xx >= clipx1) continue;
            u32 p = off + (u32)(j * w + i);
            int v = bits[p >> 2] >> ((p & 3) * 2) & 3;
            if (v) row[xx] = blend(row[xx], col, v);
        }
    }
}

/* ----------------------------------------------------- live values -- */
static char sbuf[3][72];

static void put2(char *s, u32 v) { s[0] = (char)('0' + v / 10u % 10u); s[1] = (char)('0' + v % 10u); }

static int utf16(u32 a, char *o, int n)
{
    int k = 0;
    for (; k < n - 1; k++) {
        u16 c = R16(UNCACHED(a + 2u * (u32)k));
        if (!c) break;
        o[k] = c >= 32 && c < 127 ? (char)c : '?';
    }
    o[k] = 0;
    return k;
}

static int keyname(char *o)     /* strict: exactly a key or nothing */
{
    char t[5];
    int n = utf16(KEYSTR, t, 5);
    if (n < 1 || n > 3 || t[0] < 'A' || t[0] > 'G') { o[0] = 0; return 0; }
    int i = 1;
    if (t[i] == '#' || t[i] == 'b') i++;
    if (t[i] == 'm') i++;
    if (i != n) { o[0] = 0; return 0; }
    for (int k = 0; k <= n; k++) o[k] = t[k];
    return n;
}

static void camelot(const char *k, char *o)
{
    static const char *const MIN[12] = {"Abm", "Ebm", "Bbm", "Fm", "Cm", "Gm", "Dm", "Am", "Em", "Bm", "F#m", "Dbm"};
    static const char *const MAJ[12] = {"B", "F#", "Db", "Ab", "Eb", "Bb", "F", "C", "G", "D", "A", "E"};
    static const char *const ALI[10][2] = {{"G#m", "Abm"}, {"D#m", "Ebm"}, {"A#m", "Bbm"}, {"C#m", "Dbm"},
                                           {"Gb", "F#"}, {"C#", "Db"}, {"G#", "Ab"}, {"D#", "Eb"},
                                           {"A#", "Bb"}, {"Gbm", "F#m"}};
    const char *s = k;
    for (int i = 0; i < 10; i++) {
        const char *a = ALI[i][0];
        int j = 0;
        while (a[j] && a[j] == k[j]) j++;
        if (!a[j] && !k[j]) { s = ALI[i][1]; break; }
    }
    for (int m = 0; m < 2; m++)
        for (int i = 0; i < 12; i++) {
            const char *a = m ? MAJ[i] : MIN[i];
            int j = 0;
            while (a[j] && a[j] == s[j]) j++;
            if (!a[j] && !s[j]) {
                int n = i + 1, p = 0;
                if (n >= 10) o[p++] = '1';
                o[p++] = (char)('0' + n % 10);
                o[p++] = m ? 'B' : 'A';
                o[p] = 0;
                return;
            }
        }
    o[0] = 0;
}

typedef struct { u32 rem_ms, len_ms, pos_ms, wpos_ms; int warn; } now_t;

/* the deck updates its position word in steps (tens of ms); the waveform
 * scrolls from a position carried forward on the 1 ms clock between steps
 * (the phase meter's pos_ms, 2026-12-01), so it moves every frame */
#define SYSMS 0x0B704A80u
static u32 xp_pos, xp_sys, xp_rate, xp_ivl, xp_shown;
static u32 smooth_pos(u32 p)
{
    u32 sys = R32(UNCACHED(SYSMS)), dt = sys - xp_sys, d;
    if (p != xp_pos) {
        if (xp_pos && p > xp_pos && dt > 0 && dt < 500) {
            u32 r = ((p - xp_pos) << 8) / dt;
            if (r > 512) r = 512;
            xp_rate = xp_rate ? (xp_rate * 3 + r) >> 2 : r;
            xp_ivl = xp_ivl ? (xp_ivl * 7 + dt) >> 3 : dt;
        } else if (!(xp_pos && p > xp_pos)) xp_rate = 0;    /* jump back / start: wait for two steps */
        xp_pos = p; xp_sys = sys; dt = 0;
    }
    if (!xp_ivl || !xp_rate || dt > 2 * xp_ivl) d = p;      /* stopped */
    else {
        u32 cap = xp_ivl + (xp_ivl >> 1);
        if (dt > cap) dt = cap;
        d = p + ((dt * xp_rate) >> 8);
    }
    /* never step backwards a little (the guess ran ahead of the next real
     * position): hold until the track catches up; a real jump back (cue,
     * needle, loop) of more than 300 ms goes through at once */
    if (d < xp_shown && xp_shown - d < 300u && xp_rate) d = xp_shown;
    xp_shown = d;
    return d;
}

static void now(now_t *n)
{
    u32 len = R32(UNCACHED(LEN150));
    n->len_ms = len && len < 150u * 60u * 180u ? len * 20u / 3u : 0;
    n->pos_ms = R32(UNCACHED(POSMS));
    n->wpos_ms = smooth_pos(n->pos_ms);
    n->rem_ms = n->len_ms > n->pos_ms ? n->len_ms - n->pos_ms : 0;
    n->warn = n->len_ms && n->rem_ms < 30000u;
}

/* beats from the play position up to the next set hot cue (A-C slots),
 * shown as bars.beat like the CDJ's countdown; "--.-" with none ahead */
#define SLOTS 0x0B6C4118u
static int cuebars(const now_t *n, char *o)
{
    u32 cue = 0xFFFFFFFFu;
    for (u32 k = 0; k < 3; k++) {
        u32 b = SLOTS + k * 0x40u;
        u16 st = R16(UNCACHED(b + 8));
        u32 ms = R32(UNCACHED(b + 0x0C));
        if (st && st != 0xFFFFu && ms > n->pos_ms && ms < cue) cue = ms;
    }
    u32 cnt = R32(UNCACHED(BEATCNT));
    if (cue == 0xFFFFFFFFu || cnt < 2 || cnt > 20000u) {
        o[0] = '-'; o[1] = '-'; o[2] = '.'; o[3] = '-'; o[4] = 0; return 4;
    }
    /* first beat after pos, first beat after cue (binary searches) */
    u32 lo, hi, a, b;
    for (lo = 0, hi = cnt; lo < hi; ) { u32 m = (lo + hi) / 2; if (R32(UNCACHED(BEATTAB + 8u * m)) <= n->pos_ms) lo = m + 1; else hi = m; }
    a = lo;
    for (lo = 0, hi = cnt; lo < hi; ) { u32 m = (lo + hi) / 2; if (R32(UNCACHED(BEATTAB + 8u * m)) <= cue) lo = m + 1; else hi = m; }
    b = lo;
    u32 nb = b > a ? b - a : 0, bars = nb / 4u;
    if (bars > 99) bars = 99;
    put2(o, bars); o[2] = '.'; o[3] = (char)('0' + nb % 4u + 1u); o[4] = 0;
    return 4;
}

/* the text of one source; returns length */
static int text_of(int src, const now_t *n, char *o)
{
    int bpm = R16(UNCACHED(BPM100));
    int tp = (s16)R16(UNCACHED(TEMPO));
    switch (src) {
    case 1: return utf16(TITLE, o, 64);
    case 2: return utf16(ARTIST, o, 64);
    case 3: {                                   /* bar.beat */
        u32 k = R32(UNCACHED(BEATN)), b = R8(UNCACHED(BEATB));
        if (b < 1 || b > 4) b = 1;
        u32 bar = k / 4u + 1u;
        int p = 0;
        char t[8];
        int q = 0;
        do { t[q++] = (char)('0' + bar % 10u); bar /= 10u; } while (bar && q < 4);
        while (q) o[p++] = t[--q];
        o[p++] = '.';
        o[p++] = (char)('0' + b);
        o[p] = 0;
        return p;
    }
    case 4: {
        u32 s = n->rem_ms / 1000u, mm = s / 60u;
        if (mm > 99) mm = 99;
        put2(o, mm); o[2] = ':'; put2(o + 3, s % 60u); o[5] = 0;
        return 5;
    }
    case 5: o[0] = '.'; o[1] = (char)('0' + n->rem_ms / 100u % 10u); o[2] = 0; return 2;
    case 13: {                                  /* track length mm:ss */
        u32 s = n->len_ms / 1000u, mm = s / 60u;
        if (mm > 99) mm = 99;
        put2(o, mm); o[2] = ':'; put2(o + 3, s % 60u); o[5] = 0;
        return 5;
    }
    case 14: {                                  /* .mmm of the remaining time */
        u32 m = n->rem_ms % 1000u;
        o[0] = '.'; o[1] = (char)('0' + m / 100u); o[2] = (char)('0' + m / 10u % 10u);
        o[3] = (char)('0' + m % 10u); o[4] = 0;
        return 4;
    }
    case 6: {                                   /* +0.00 */
        int v = tp, p = 0;
        o[p++] = v < 0 ? '-' : '+';
        if (v < 0) v = -v;
        if (v >= 1000) o[p++] = (char)('0' + v / 1000 % 10);
        o[p++] = (char)('0' + v / 100 % 10);
        o[p++] = '.';
        o[p++] = (char)('0' + v / 10 % 10);
        o[p++] = (char)('0' + v % 10);
        o[p] = 0;
        return p;
    }
    case 7: o[0] = '%'; o[1] = 0; return 1;
    case 12: o[0] = 'M'; o[1] = 'T'; o[2] = 0; return 2;
    case 8: if (!keyname(o)) { o[0] = '-'; o[1] = 0; } return 1;
    case 9: { char k[5]; if (keyname(k)) camelot(k, o); else o[0] = 0; if (!o[0]) { o[0] = '-'; o[1] = 0; } return 1; }
    case 15: {                                  /* wall clock H:MM (24 h) */
        if (ve_clk_s >= 86400u) { o[0] = 0; return 0; }
        u32 t = (ve_clk_s + (R32(UNCACHED(SYSMS)) - ve_clk_sys) / 1000u) % 86400u;
        u32 hh = t / 3600u, mm = t / 60u % 60u;
        int p = 0;
        if (hh >= 10) o[p++] = (char)('0' + hh / 10u);
        o[p++] = (char)('0' + hh % 10u); o[p++] = ':';
        put2(o + p, mm); p += 2; o[p] = 0;
        return p;
    }
    case 16: return cuebars(n, o);              /* bars.beat to the next hot cue */
    case 17: case 18: case 19: {                /* deck-probed numbers */
        u32 a = src == 17 ? ve_a_range : src == 18 ? ve_a_player : ve_a_trackno;
        if (!a) { o[0] = 0; return 0; }
        u32 ad = a & 0x0FFFFFFFu, wd = a >> 28;
        u32 v = wd == 1 ? R8(UNCACHED(ad)) : wd == 2 ? R16(UNCACHED(ad)) : R32(UNCACHED(ad));
        int p = 0;
        if (src == 17) {                        /* range index (deck-probed): 0 6, 1 10, 2 16, 3 WIDE */
            if (v >= 3) { o[0] = 'W'; o[1] = 'I'; o[2] = 'D'; o[3] = 'E'; o[4] = 0; return 4; }
            o[p++] = '~';                        /* drawn as ± (compile.py) */
            v = v == 0 ? 6u : v == 1 ? 10u : 16u;
        }
        if (v > 999) v = 999;
        char t[4]; int q = 0;
        do { t[q++] = (char)('0' + v % 10u); v /= 10u; } while (v && q < 3);
        if (src == 19 && q == 1) o[p++] = '0';  /* track 01 */
        while (q) o[p++] = t[--q];
        o[p] = 0;
        return p;
    }
    case 10: case 11: {
        /* effective BPM x10 = bpm100 * (10000 + tempo) / 100000 */
        u32 v = (u32)bpm * (u32)(10000 + tp) / 100000u;
        if (src == 11) { o[0] = '.'; o[1] = (char)('0' + v % 10u); o[2] = 0; return 2; }
        u32 w = v / 10u;
        char t[6];
        int q = 0, p = 0;
        do { t[q++] = (char)('0' + w % 10u); w /= 10u; } while (w && q < 5);
        while (q) o[p++] = t[--q];
        o[p] = 0;
        return p;
    }
    }
    o[0] = 0;
    return 0;
}

static u32 hash(const char *s, u32 h)
{
    while (*s) h = h * 33u ^ (u8)*s++;
    return h;
}

/* ------------------------------------------------------- one field -- */
#define NSLOT 2
static u32 lay_addr[NSLOT], lay_drawn[NSLOT], lay_last[NSLOT][64];

static int width(u32 a, const char *s, int maxw)
{
    int w = 0;
    for (int i = 0; s[i]; i++) w += gadv(a, (u8)s[i]);
    (void)maxw;
    return w;
}

static u16 segcol(const field_t *f, int i, const now_t *n)
{
    if (f->seg[i].src == 12)                    /* MT chip: lit when MASTER TEMPO is on */
        return R8(UNCACHED(MTW)) == 1 ? f->seg[i].col : f->seg[i].wcol;
    return n->warn && f->seg[i].wcol != 0xFFFF ? f->seg[i].wcol : f->seg[i].col;
}

static void draw_text(const field_t *f, const now_t *n)
{
    char *t[3] = {sbuf[0], sbuf[1], sbuf[2]};
    int ns = f->nseg > 3 ? 3 : f->nseg, ws[3], tot = 0;
    int maxw = f->bx1 - f->bx0;
    for (int i = 0; i < ns; i++) {
        text_of(f->seg[i].src, n, t[i]);
        u32 a = atlas(f->seg[i].atlas);
        if (f->seg[i].src <= 2) {               /* title / artist: cut with ... */
            int lim = f->bx1 - f->x;
            if (width(a, t[i], 0) > lim) {
                int e = gadv(a, 127), k = 0, w = 0;
                while (t[i][k] && w + gadv(a, (u8)t[i][k]) + e <= lim) w += gadv(a, (u8)t[i][k++]);
                t[i][k] = 127; t[i][k + 1] = 0;
            }
        }
        ws[i] = width(a, t[i], maxw);
        tot += ws[i];
    }
    int x = f->x, y = f->y, first = 0;
    if (f->ax == 'p') {                          /* first right of x, rest left from x+2 */
        u32 a = atlas(f->seg[0].atlas);
        int xx = x - ws[0];
        u16 col = segcol(f, 0, n);
        for (int k = 0; t[0][k]; k++) { gdraw(a, (u8)t[0][k], xx, y, col, f->bx0, f->bx1); xx += gadv(a, (u8)t[0][k]); }
        x += 2;
        first = 1;
    } else if (f->ax == 'r') x -= tot;
    else if (f->ax == 'm') x -= tot / 2;
    for (int i = first; i < ns; i++) {
        u32 a = atlas(f->seg[i].atlas);
        u16 col = segcol(f, i, n);
        for (int k = 0; t[i][k]; k++) { gdraw(a, (u8)t[i][k], x, y, col, f->bx0, f->bx1); x += gadv(a, (u8)t[i][k]); }
    }
}

/* the beat the position is in (index into the deck's beat grid) and how far
 * through it (0..255); -1 without a grid */
static int beat_frac(u32 ms, int *fr)
{
    u32 cnt = R32(UNCACHED(BEATCNT));
    *fr = 0;
    if (cnt < 2 || cnt > 20000u || ms < R32(UNCACHED(BEATTAB))) return -1;
    u32 lo = 0, hi = cnt;
    while (lo + 1 < hi) { u32 m = (lo + hi) / 2; if (R32(UNCACHED(BEATTAB + 8u * m)) <= ms) lo = m; else hi = m; }
    if (lo + 1 < cnt) {
        u32 a = R32(UNCACHED(BEATTAB + 8u * lo)), b = R32(UNCACHED(BEATTAB + 8u * (lo + 1)));
        if (b > a) *fr = (int)((ms - a) * 256u / (b - a));
    }
    return (int)lo;
}

static u32 field_key(const field_t *f, const now_t *n)
{
    u32 h = 5381u;
    if (f->kind == 1) {
        for (int i = 0; i < f->nseg && i < 3; i++) {
            text_of(f->seg[i].src, n, sbuf[0]);
            h = hash(sbuf[0], h * 7u + f->seg[i].src);
        }
        return h ^ (u32)n->warn ^ (R8(UNCACHED(MTW)) == 1 ? 0x80000000u : 0);
    }
    if (f->kind == 2) {
        int w = f->bx1 - f->bx0;
        u32 fill = n->len_ms ? (u32)w * (n->pos_ms / 64u) / (n->len_ms / 64u + 1u) : 0;
        return fill * 2u + (u32)n->warn;
    }
    if (f->kind == 3) return R8(UNCACHED(BEATB));
    if (f->kind == 4) {
        int fr, i = beat_frac(n->wpos_ms, &fr);
        return (u32)i * 64u + (u32)(fr * f->seg[1].wcol >> 8) + 1u;
    }
    return 0;
}

static void fill_rect(int x0, int y0, int x1, int y1, u16 c)
{
    for (int y = y0; y < y1; y++) {
        if (y < 0 || y >= 480) continue;
        u16 *r = L + y * S;
        for (int x = x0; x < x1; x++) if (x >= 0 && x < 800) r[x] = c;
    }
}

static void disc(int cx, int cy, int r, u16 c, int ring, u16 rc)
{
    for (int dy = -r; dy <= r; dy++)
        for (int dx = -r; dx <= r; dx++) {
            int d = dx * dx + dy * dy;
            if (d > r * r + r) continue;
            int yy = cy + dy, xx = cx + dx;
            if (yy < 0 || yy >= 480 || xx < 0 || xx >= 800) continue;
            L[yy * S + xx] = ring && d > (r - 1) * (r - 1) ? rc : c;
        }
}

static void draw_field(const field_t *f, const now_t *n)
{
    if (f->kind == 1) {
        bg_rect(f->bx0, f->by0, f->bx1, f->by1);
        draw_text(f, n);
    } else if (f->kind == 2) {                  /* progress bar */
        int w = f->bx1 - f->bx0;
        u32 fill = n->len_ms ? (u32)w * (n->pos_ms / 64u) / (n->len_ms / 64u + 1u) : 0;
        if (fill > (u32)w) fill = (u32)w;
        fill_rect(f->bx0, f->by0, f->bx1, f->by1, f->seg[0].col);
        fill_rect(f->bx0, f->by0, f->bx0 + (int)fill, f->by1, n->warn ? f->seg[1].col : f->seg[0].wcol);
    } else if (f->kind == 4) {                  /* live beat ruler: ticks scroll past the playhead */
        bg_rect(f->bx0, f->by0, f->bx1, f->by1);
        fill_rect(f->bx0, f->y, f->bx1, f->y + 2, f->seg[0].col);
        int fr, i = beat_frac(n->wpos_ms, &fr), sp = f->seg[1].wcol;
        if (i < 0 || sp < 4) return;
        u32 cnt = R32(UNCACHED(BEATCNT));
        for (int k = -16; k <= 16; k++) {
            int x = f->x + (k * sp) - (fr * sp >> 8);
            if (x < f->bx0 || x >= f->bx1 || i + k < 0 || (u32)(i + k) >= cnt) continue;
            int bar = R32(UNCACHED(BEATTAB + 8u * (u32)(i + k) + 4u)) == 1;
            int y0 = f->ax ? f->y : f->y - 6, y1 = f->ax ? f->y + 7 : f->y + 1;
            fill_rect(x, y0, x + (bar ? 2 : 1), y1, bar ? f->seg[1].col : f->seg[0].wcol);
        }
    } else if (f->kind == 3) {                  /* beat dots */
        int b = R8(UNCACHED(BEATB));
        int r = f->bx0, step = f->bx1, cnt = f->by0;
        for (int i = 0; i < cnt && i < 4; i++) {
            int cx = f->x + i * step;
            bg_rect(cx - r - 1, f->y - r - 1, cx + r + 2, f->y + r + 2);
            if (i < b) disc(cx, f->y, r, f->seg[0].col, 0, 0);
            else disc(cx, f->y, r, f->seg[0].wcol, 1, f->seg[1].col);
        }
    }
}


/* ============================================================ track data --
 * On a new track (the overview input 0x0BA3BCCC changes) we check that the
 * ANLZ cache really holds THIS track (its PWAV agrees with the input on
 * >= 360 of 400 columns -- the 1.1 same-track rule) and copy PWV7 (centre,
 * 150/s, 3 bands) and PWV6 (overview, 3 bands) out of it. LINK tracks and
 * tracks without that data keep the deck's own waveform layer. */
u32 ve_trk_hash, ve_trk_ver, ve_ok7, ve_ok6, ve_same_fail;
u32 ve_src7, ve_src6;                  /* 7 / 5 (centre), 6 / 4 (overview), 0 = none */
static u32 k7[3], nt6;
static const u32 g7[3] = {256, 184, 67};          /* band gains 1.0 0.72 0.26 */
static const u16 x15[3][128] = {   /* 1500X curve: gain * x^p (Q8), x = 0..1.2 (low mid high) */
    {0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5, 5, 6, 6, 6, 7, 7, 7, 8, 8, 9, 9, 10, 10, 10, 11, 11, 12, 12, 13, 13, 14, 14, 15, 15, 16, 16, 17, 18, 18, 19, 19, 20, 20, 21, 22, 22, 23, 23, 24, 25, 25, 26, 26, 27, 28, 28, 29, 30, 30, 31, 32, 32, 33, 34, 35, 35, 36, 37, 37, 38, 39, 40, 40, 41, 42, 43, 43, 44, 45, 46, 47, 47, 48, 49, 50, 51, 51, 52, 53, 54, 55, 56, 56, 57, 58, 59, 60, 61, 62, 63, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 74, 75},
    {0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5, 5, 6, 6, 7, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 14, 14, 15, 15, 16, 17, 17, 18, 19, 19, 20, 21, 21, 22, 23, 24, 24, 25, 26, 27, 27, 28, 29, 30, 31, 31, 32, 33, 34, 35, 36, 37, 38, 39, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 54, 55, 56, 57, 58, 59, 60, 61, 62, 64, 65, 66, 67, 68, 69, 71, 72, 73, 74, 76, 77, 78, 79, 81, 82, 83, 85, 86, 87, 89, 90, 91, 93, 94, 95, 97, 98, 100},
    {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 5, 5, 6, 7, 7, 8, 9, 10, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 23, 24, 25, 26, 28, 29, 31, 32, 34, 35, 37, 39, 40, 42, 44, 45, 47, 49, 51, 53, 55, 57, 59, 61, 63, 66, 68, 70, 73, 75, 77, 80, 82, 85, 87, 90, 93, 95, 98, 101, 104, 107, 110, 112, 115, 119, 122, 125, 128, 131, 134, 138, 141, 144, 148, 151, 155, 159, 162, 166, 169, 173, 177, 181, 185, 189, 193, 197, 201, 205, 209, 213, 217, 222, 226, 230, 235, 239, 244, 249, 253, 258, 262, 267, 272, 277, 282, 287}
};
          /* band gains (Q16), overview sum norm */

static u32 be32(const u8 *p) { return (u32)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }
static int ok_ptr(u32 a, u32 len)
{
    return !(a & 3) && a >= 0x08000000u && a < 0x10000000u && len <= 0x10000000u - a;
}

static u32 find_sec(u32 ctx, u32 tag)
{
    if (!ok_ptr(ctx, IDX_OFF + 4 + 16 * 32)) return 0;
    u32 idx = ctx + IDX_OFF, n = R32(idx);
    if (n > 32) return 0;
    for (u32 i = 0; i < n; i++) {
        u32 e = idx + 4 + 16 * i;
        if (R32(e + 4) != tag) continue;
        u32 sec = R32(e + 12);
        if (!ok_ptr(sec, 24) || R32(sec) != tag) return 0;
        return sec;
    }
    return 0;
}

/* copy a section; returns the entry count (3 B entries) or 0 */
static u32 copy_sec(u32 sec, u32 dst, u32 max, u32 esz)
{
    if (!sec) return 0;
    u32 hl = be32((const u8 *)sec + 4), len = be32((const u8 *)sec + 8);
    if (len > max || len < 24 || hl < 12 || hl >= len || !ok_ptr(sec, len)) return 0;
    const u32 *s = (const u32 *)sec;
    u32 *d = (u32 *)UNCACHED(dst);
    for (u32 w = 0; w < (len + 3) / 4; w++) d[w] = s[w];
    return (len - hl) / esz;
}

/* gain so the per-track `pct` level of each band fills `full` (Q16) */
static void band_gain(u32 data, u32 n, u32 pct_permille, const u32 *gq8, u32 *k)
{
    static u16 hist[256];
    for (int b = 0; b < 3; b++) {
        for (int i = 0; i < 256; i++) hist[i] = 0;
        const u8 *p = (const u8 *)UNCACHED(data);
        static const int col[3] = {2, 0, 1};          /* low mid high in (mid, high, low) */
        for (u32 j = 0; j < n; j++) if (hist[p[3 * j + col[b]]] < 0xFFFF) hist[p[3 * j + col[b]]]++;
        u32 want = n - n * pct_permille / 1000u, acc = 0;
        int v = 255;
        for (; v > 1; v--) { acc += hist[v]; if (acc >= want) break; }
        if (v < 1) v = 1;
        k[b] = (gq8[b] << 8) / (u32)v;               /* 0..256 of full = val * k >> 8 */
    }
}

static void load4(u32 ctx)
{
    u32 n4 = copy_sec(find_sec(ctx, TAG_PWV4), VE_S6, 0x3000, 6);
    if (n4 >= 100) {
        u32 hl = be32((const u8 *)UNCACHED(VE_S6) + 4);
        const u8 *p = (const u8 *)UNCACHED(VE_S6 + hl);
        static u16 hs[256];
        for (int i = 0; i < 256; i++) hs[i] = 0;
        for (u32 j = 0; j < n4; j++) {
            const u8 *e = p + 6 * j;
            u32 m = e[3] + (e[4] * OVWM() >> 8) + (e[5] * OVWH() >> 8);
            if (m > 255) m = 255;
            hs[m]++;
        }
        u32 want = n4 - n4 * 98u / 100u, acc = 0;
        int v = 255;
        for (; v > 1; v--) { acc += hs[v]; if (acc >= want) break; }
        nt6 = v > 0 ? (u32)v : 1;
        ve_ok6 = n4; ve_src6 = 4;
    }
}

static void track_update(void)
{
    u32 h = 0;
    for (u32 i = 0; i < 200; i++) h = (h << 1) + R32(UNCACHED(PREVIEW + 4 * i));
    if (h == ve_trk_hash) return;
    u32 ctx = R32(CTX_TAB);
    int same = 0;
    if (ok_ptr(ctx, PWAV_OFF + 420) && R32(ctx + PWAV_OFF) == TAG_PWAV) {
        const u8 *c = (const u8 *)(ctx + PWAV_OFF + 20);
        const u8 *pv = (const u8 *)UNCACHED(PREVIEW);
        u32 agree = 0;
        for (u32 i = 0; i < 400; i++) {
            int ch = c[i] & 31, cw = c[i] >> 5, dh = pv[2 * i] - ch;
            if (pv[2 * i + 1] == cw && dh >= -1 && dh <= 1) agree++;
        }
        same = agree >= 360;
    }
    ve_ok7 = ve_ok6 = ve_src7 = ve_src6 = 0;
    if (same) {

        u32 n7 = copy_sec(find_sec(ctx, TAG_PWV7), VE_S7, VE_S7_MAX, 3);
        if (n7 > 150) {
            u32 hl = be32((const u8 *)UNCACHED(VE_S7) + 4);
            band_gain(VE_S7 + hl, n7, 990, g7, k7);
            ve_ok7 = n7; ve_src7 = 7;
        } else {                                     /* rekordbox colour detail (always exported) */
            u32 n5 = copy_sec(find_sec(ctx, TAG_PWV5), VE_S7, VE_S7_MAX, 2);
            if (n5 > 150) { ve_ok7 = n5; ve_src7 = 5; }
        }
        u32 n6 = copy_sec(find_sec(ctx, TAG_PWV6), VE_S6, VE_S6_MAX, 3);
        if (n6 >= 100) {
            u32 hl = be32((const u8 *)UNCACHED(VE_S6) + 4);
            const u8 *p = (const u8 *)UNCACHED(VE_S6 + hl);
            static u16 hs[512];
            for (int i = 0; i < 512; i++) hs[i] = 0;
            for (u32 j = 0; j < n6; j++) {
                u32 v = p[3 * j + 2] + (p[3 * j] * OVWM() >> 8) + (p[3 * j + 1] * OVWH() >> 8);
                if (v > 511) v = 511;
                hs[v]++;
            }
            u32 want = n6 - n6 * 98u / 100u, acc = 0;
            int v = 511;
            for (; v > 1; v--) { acc += hs[v]; if (acc >= want) break; }
            nt6 = v > 0 ? (u32)v : 1;
            ve_ok6 = n6; ve_src6 = 6;
        } else load4(ctx);
        /* one look for both waveforms: a track with 3-band data for only one
         * of them shows RGB on both (deck 2026-12-08: centre RGB + bottom 3-band) */
        if (ve_src7 == 7 && ve_src6 == 4) {
            u32 n5 = copy_sec(find_sec(ctx, TAG_PWV5), VE_S7, VE_S7_MAX, 2);
            if (n5 > 150) { ve_ok7 = n5; ve_src7 = 5; }
        } else if (ve_src7 == 5 && ve_src6 == 6) {
            ve_ok6 = ve_src6 = 0;
            load4(ctx);
        }
        ve_trk_hash = h;
    } else {
        ve_same_fail++;
        ve_trk_hash = h;                            /* LINK / foreign cache: stock layers */
    }
    ve_trk_ver++;
}

/* ===================================================== centre waveform -- *
 * Drawn into our own ring buffer (2 x width, every column written twice)
 * and shown by pointing the stock centre-waveform present at it: each
 * frame only the columns that scrolled in, the ones the playhead passed
 * and the playhead are drawn. */
u32 ve_cols, ve_ringfull;
static int rg_valid; static u32 rg_ver;
static int rg_a0, rg_play;

#define WB(o) (ve_blob + HDR(H_WAVE) + (o))
static int wv_w(void) { return (s16)R16(WB(4)) - (s16)R16(WB(0)); }
static int wv_h(void) { return (s16)R16(WB(6)) - (s16)R16(WB(2)); }
static int wave_ok(void)
{
    int w = wv_w(), h = wv_h();
    return ve_ok7 && w > 16 && h > 16 && (u32)(2 * w * h * 2) <= VE_RING_MAX;
}

static int beat_in(u32 i0, u32 i1)          /* 0 none, 1 beat, 2 bar */
{
    u32 n = R32(UNCACHED(BEATCNT));
    if (!n || n > 6000) return 0;
    u32 lo = 0, hi = n;
    u32 ms0 = i0 * 20u / 3u, ms1 = i1 * 20u / 3u;
    while (lo < hi) {                           /* first beat >= ms0 */
        u32 m = (lo + hi) >> 1;
        if (R32(UNCACHED(BEATTAB + 8 * m)) < ms0) lo = m + 1; else hi = m;
    }
    if (lo >= n) return 0;
    u32 ms = R32(UNCACHED(BEATTAB + 8 * lo));
    if (ms >= ms1) return 0;
    return R32(UNCACHED(BEATTAB + 8 * lo + 4)) == 1 ? 2 : 1;
}

static void col_draw(int a, int play)
{
    int vw = wv_w(), vh = wv_h();
    u16 *ring = (u16 *)UNCACHED(VE_RING);
    int rx = a % vw;
    if (rx < 0) rx += vw;
    u16 *c0 = ring + rx, *c1 = ring + rx + vw;
    int st = 2 * vw;
    const u16 *pal = (const u16 *)WB(16);      /* bg low mid high plow pmid phigh beat bar head g1 g2 */
    int half = vh / 2 - 4, cy = vh / 2;
    u32 ppx = R16(WB(10));
    int mono = R8(WB(12));
    u32 opt = R16(WB(14));                     /* bit 15: one entry per column; low 10: size Q8 */
    u32 scale = opt & 0x3FF;
    if (!scale) scale = mono == 2 ? 256u : 210u;
    u32 hl = be32((const u8 *)UNCACHED(VE_S7) + 4);
    const u8 *d = (const u8 *)UNCACHED(VE_S7 + hl);
    int dh[3] = {0, 0, 0};
    u32 i0 = 0, i1 = 0;
    if (a >= 0) {
        i0 = (u32)a * ppx >> 8; i1 = ((u32)a + 1u) * ppx >> 8;
        if (i1 <= i0 || (opt & 0x8000u)) i1 = i0 + 1;
        if (ve_src7 == 7) {
            u32 m[3] = {0, 0, 0};
            for (u32 i = i0; i < i1 && i < ve_ok7; i++) {
                const u8 *e = d + 3 * i;
                if (e[2] > m[0]) m[0] = e[2];          /* low */
                if (e[0] > m[1]) m[1] = e[0];          /* mid */
                if (e[1] > m[2]) m[2] = e[1];          /* high */
            }
            u32 v[3];
            for (int b = 0; b < 3; b++) {
                v[b] = m[b] * k7[b] >> 8;               /* 0..256 = full half */
                if (v[b] > 256) v[b] = 256;
                dh[b] = (int)(v[b] * (u32)half * scale >> 16);
            }
            if (mono == 2) {                            /* 1500X stack: highs core */
                u32 q[3];
                for (int b = 0; b < 3; b++) {           /* x = band / its 99th percentile, 0..1.2 */
                    u32 x = m[b] * k7[b] >> 8;
                    x = x * 256u / g7[b];
                    if (x > 307) x = 307;
                    q[b] = x15[b][x * 127u / 307u];
                }
                u32 h3 = q[2], h2 = h3 + q[1], h1 = h2 + q[0];
                u32 t3[3] = {h1, h2, h3};
                for (int b = 0; b < 3; b++) {
                    if (t3[b] > 256) t3[b] = 256;
                    dh[b] = (int)(t3[b] * (u32)half * scale >> 16);
                }
            }
        } else {                                     /* PWV5: height + r g b -> bands */
            u32 bw = 0, best = 0;
            for (u32 i = i0; i < i1 && i < ve_ok7; i++) {
                u32 w = (u32)d[2 * i] << 8 | d[2 * i + 1], hh = (w >> 2) & 31;
                if (hh >= best) { best = hh; bw = w; }
            }
            u32 r = bw >> 13 & 7, g = bw >> 10 & 7, b = bw >> 7 & 7, t = r + g + b;
            int H = (int)(best * (u32)half / 31u);
            dh[0] = H;
            dh[1] = t ? (int)((u32)H * (g + b) / t) : 0;
            dh[2] = t ? (int)((u32)H * b / t) : 0;
        }
        if (mono == 1) { int mx = dh[0] > dh[1] ? dh[0] : dh[1]; if (dh[2] > mx) mx = dh[2]; dh[0] = dh[2] = -1; dh[1] = mx; }
    }
    int played = a < play;
    u16 bg = pal[0];
    u16 cl = played ? pal[4] : pal[1], cm = played ? pal[5] : pal[2], ch = played ? pal[6] : pal[3];
    int head = a == play || a == play - 1, glow = a == play - 2 || a == play + 1;
    for (int dy = 0; dy <= cy; dy++) {
        u16 c = bg;
        if (dy <= dh[0] && dh[0] > 0) c = cl;
        if (dy <= dh[1] && dh[1] > 0) c = cm;
        if (dy <= dh[2] && dh[2] > 0) c = ch;
        if (glow && c == bg) c = pal[11];
        if (head) c = pal[9];
        int yt = cy - dy, yb = cy + dy;
        if (yt >= 0) { c0[yt * st] = c; c1[yt * st] = c; }
        if (yb < vh && dy) { c0[yb * st] = c; c1[yb * st] = c; }
    }
    if (a >= 0 && !head) {                       /* beat grid ticks top and bottom */
        int b = beat_in(i0, i1);
        if (b) {
            u16 c = b == 2 ? pal[8] : pal[7];
            int len = b == 2 ? 8 : 4;
            for (int y = 0; y < len; y++) {
                c0[y * st] = c; c1[y * st] = c;
                c0[(vh - 1 - y) * st] = c; c1[(vh - 1 - y) * st] = c;
            }
        }
    }
    ve_cols++;
}

static void ring_update(const now_t *n)
{
    int vw = wv_w();
    u32 ppx = R16(WB(10));
    u32 cur = n->wpos_ms * 3u / 20u;
    int play = (int)((cur << 8) / ppx);
    int a0 = play - (int)R16(WB(8));
    if (!rg_valid || rg_ver != ve_trk_ver || a0 - rg_a0 >= vw || rg_a0 - a0 >= vw) {
        for (int a = a0; a < a0 + vw; a++) col_draw(a, play);
        rg_valid = 1; rg_ver = ve_trk_ver; ve_ringfull++;
    } else {
        if (a0 > rg_a0) for (int a = rg_a0 + vw; a < a0 + vw; a++) col_draw(a, play);
        if (a0 < rg_a0) for (int a = a0; a < rg_a0; a++) col_draw(a, play);
        int lo = (rg_play < play ? rg_play : play) - 3, hi = (rg_play > play ? rg_play : play) + 3;
        if (lo < a0) lo = a0;
        if (hi > a0 + vw) hi = a0 + vw;
        for (int a = lo; a < hi; a++) col_draw(a, play);
    }
    rg_a0 = a0; rg_play = play;
}

u32 ve_menu, ve_menu_taps;
static u32 menu_drawn[NSLOT], menu_close, t_prev, t_swallow;
static u32 menu_at(void)
{
    u32 m = HDR(H_MISC);
    if (!m) return 0;
    u32 b = ve_blob + m, nk = R32(b);
    if (nk > 32) return 0;
    b += 4u + 8u * nk;
    u32 nr = R32(b);
    if (nr > 8) return 0;
    b += 4u + 16u * nr;
    return R32(b) == 1u ? b + 4u : 0;
}
#define MI(a, i) ((int)(s16)R16((a) + 2u * (i)))

/* point the stock centre-waveform present list at the ring */
static void present_ring(volatile u32 *w, u32 qi)
{
    int vw = wv_w(), vh = wv_h();
    int a = rg_a0 % vw;
    if (a < 0) a += vw;
    u32 src = VE_RING + 2u * (u32)a;
    int got = 0;
    for (u32 i = 0; i + 2 < qi; ) {             /* the src address / stride register writes */
        u32 op = w[i] >> 24;
        if (op == 0x18) {
            if (w[i + 1] == 0x4C) { w[i + 2] = src; got |= 1; }
            else if (w[i + 1] == 0x58) { w[i + 2] = (u32)(2 * vw); got |= 2; }
            i += 3;
        } else if (op == 0x40 || op == 0x48) i += 2;
        else i += 1;
    }
    if (got != 3) return;
    volatile u32 *q = w + qi;
    int x0 = (s16)R16(WB(0)), y0 = (s16)R16(WB(2));
    {                                           /* the menu list is open over it: stop at its edge */
        u32 ma = menu_at();
        if (ve_menu && ma && MI(ma, 7) > y0 && MI(ma, 4) > x0 && MI(ma, 4) < x0 + vw)
            vw = MI(ma, 4) - x0;
    }
    q[2] = (u32)vw << 16 | (u32)vh;
    q[4] = (u32)(x0 & 0xFFFF) << 16 | (u32)(y0 & 0xFFFF);
    q[5] = (u32)((x0 + vw - 1) & 0xFFFF) << 16 | (u32)(y0 & 0xFFFF);
    q[6] = (u32)((x0 + vw - 1) & 0xFFFF) << 16 | (u32)((y0 + vh - 1) & 0xFFFF);
    q[7] = (u32)(x0 & 0xFFFF) << 16 | (u32)((y0 + vh - 1) & 0xFFFF);
    ve_moved++;
}

/* ============================================================ overview -- */

static int ov_ok(void) { return (s16)R16(OB(4)) - (s16)R16(OB(0)) > 40; }
static u32 ov_ver[NSLOT]; static int ov_px[NSLOT];

static void ov_col(int x, int px, const now_t *n)
{
    int x0 = (s16)R16(OB(0)), y0 = (s16)R16(OB(2)), x1 = (s16)R16(OB(4)), y1 = (s16)R16(OB(6));
    int tile = R8(OB(8));
    const u16 *pal = (const u16 *)OB(12);         /* base low mid high plow pmid phigh head tick */
    if (tile) { x0 += 4; x1 -= 4; y0 += 3; y1 -= 3; }
    if (x < x0 || x >= x1) return;
    int ob = y1 - 6, oh = y1 - y0 - 10, span = x1 - x0;
    int played = x < px;
    int hs[3] = {0, 0, 0};
    int layered = 0;
    if (ve_src6 == 4) {
        u32 hl = be32((const u8 *)UNCACHED(VE_S6) + 4);
        const u8 *p = (const u8 *)UNCACHED(VE_S6 + hl);
        u32 i = (u32)(x - x0) * ve_ok6 / (u32)span;
        const u8 *e = p + 6 * i;
        u32 v[3] = {e[3], e[4] * OVWM() >> 8, e[5] * OVWH() >> 8};
        for (int b = 0; b < 3; b++) hs[b] = (int)(v[b] * (u32)oh / nt6);
    } else if (ve_ok6) {
        u32 hl = be32((const u8 *)UNCACHED(VE_S6) + 4);
        const u8 *p = (const u8 *)UNCACHED(VE_S6 + hl);
        u32 i = (u32)(x - x0) * ve_ok6 / (u32)span;
        const u8 *e = p + 3 * i;
        u32 v[3] = {e[2], e[0] * OVWM() >> 8, e[1] * OVWH() >> 8};
        for (int b = 0; b < 3; b++) hs[b] = (int)(v[b] * (u32)oh / nt6);
    } else {
        u32 i = (u32)(x - x0) * 400u / (u32)span;
        hs[1] = R8(UNCACHED(PREVIEW + 2 * i)) * oh / 31;
    }
    u32 fl = OVF();
    int ytop = (fl & 4u) ? y0 - 15 : y0, ybot = (fl & 6u) ? ob + 19 : y1;
    for (int y = ytop; y <= ybot; y++) if (y >= 0 && y < 480) L[y * S + x] = pal[0];
    if (layered) {                                   /* tallest first, then smaller bands over it */
        for (int b = 0; b < 3; b++) {
            u16 c = played ? pal[4 + b] : pal[1 + b];
            for (int yy = ob - hs[b]; yy < ob; yy++) L[yy * S + x] = c;
        }
        hs[0] = hs[1] = hs[2] = 0;
    }
    int y = ob;
    for (int b = 0; b < 3; b++) {
        int top = y - hs[b];
        if (top < ob - oh) top = ob - oh;
        u16 c = played ? pal[4 + b] : pal[1 + b];
        for (int yy = top; yy < y; yy++) L[yy * S + x] = c;
        y = top;
    }
    if (fl & 2u) {                                   /* CDJ-3000: played line red, rest white */
        u16 c = played ? 0xD945u : pal[7];
        L[(ob + 2) * S + x] = c; L[(ob + 3) * S + x] = c;
    } else if (fl & 4u)                              /* CDJ-1500X: thin white baseline */
        L[(ob + 2) * S + x] = pal[7];
    if (n->len_ms && !(fl & 4u)) {                   /* minute ticks */
        u32 l0 = (u32)(x - x0) * n->len_ms / (u32)span, l1 = (u32)(x - x0 + 1) * n->len_ms / (u32)span;
        int t0 = (fl & 2u) ? ob + 5 : ob + 2, t1 = (fl & 2u) ? ob + 10 : ob + 4;
        if (l0 / 60000u != l1 / 60000u || (x == x0 && (fl & 2u)))
            for (int yy = t0; yy <= t1; yy++) L[yy * S + x] = pal[8];
    }
    if (fl & 6u) {                                   /* the previews' playhead + triangle */
        int d = x - px;                              /* px, px+1 = the 2-px line */
        if (d == 0 || d == 1)
            for (int yy = (fl & 4u) ? y0 - 15 : y0; yy < ((fl & 4u) ? ob + 13 : ob); yy++)
                L[yy * S + x] = pal[7];
        int ad = d < 0 ? -d : d;
        int ty0 = (fl & 4u) ? ob + 13 : ob + 9, th = (fl & 4u) ? 6 : 7;
        u16 tc = (fl & 4u) ? pal[7] : 0xF3C3u;      /* orange (240,120,30) on the 3000 */
        for (int r = 0; r <= th; r++) {              /* point up, widening downwards */
            int half = r * 5 / th;
            if (ad <= half) L[(ty0 + r) * S + x] = tc;
        }
        return;
    }
    if (x == px || x == px + 1) for (int yy = y0 + 1; yy < y1 - 1; yy++) L[yy * S + x] = pal[7];
}

static void ov_update(int k, const now_t *n)
{
    int x0 = (s16)R16(OB(0)), x1 = (s16)R16(OB(4));
    int tile = R8(OB(8));
    int ix0 = tile ? x0 + 4 : x0, ix1 = tile ? x1 - 4 : x1;
    int px = n->len_ms ? ix0 + (int)((u32)(ix1 - ix0) * (n->pos_ms / 16u) / (n->len_ms / 16u + 1u)) : ix0;
    if (ov_ver[k] != ve_trk_ver + 1u) {
        for (int x = ix0; x < ix1; x++) ov_col(x, px, n);
        ov_ver[k] = ve_trk_ver + 1u;
    } else if (px != ov_px[k]) {
        int lo = (px < ov_px[k] ? px : ov_px[k]) - 7, hi = (px > ov_px[k] ? px : ov_px[k]) + 8;
        for (int x = lo; x < hi; x++) ov_col(x, px, n);
    }
    ov_px[k] = px;
}


/* ============================================================ controls --
 * Every stock touch control the design places: its touch zone moves to the
 * design's rectangle while the view is up (stock rectangles back otherwise),
 * and its lit state is read from the deck's own button picture before that
 * picture is switched off (row 5 of the sprite: lit LED = bright red/green).
 * Controls the design leaves out keep their stock picture and place. */
typedef struct {
    u8 zone, pad;
    s16 sx, sy, sw, sh, dx, dy, dw, dh;
    u16 pad2;
    u32 pic;
} __attribute__((packed)) ctl_t;
#define MAXCTL 24
u32 ve_zones_on, ve_lit_seen;
u8 ve_ctl_lit[MAXCTL], ve_lit_acc[MAXCTL];
#define ctl_lit ve_ctl_lit
#define lit_acc ve_lit_acc
static u8 lit_drawn[NSLOT][MAXCTL];
static u32 zone_save[MAXCTL][4];

static u32 nctl(void)
{
    u32 n = HDR(H_CTL) ? R32(ve_blob + HDR(H_CTL)) : 0;
    return n > MAXCTL ? MAXCTL : n;
}
static const ctl_t *ctl(u32 i) { return (const ctl_t *)(ve_blob + HDR(H_CTL) + 4u + 24u * i); }

extern u32 ve_nprev;
extern void ve_needle(void);
static int nd_x, nd_w;           /* the design's needle spot while it is moved */

int ve_needle_c(int x)
{
    if (nd_w <= 0) return x;
    int o = (x - nd_x) * 500 / nd_w;
    if (o < 0) o = 0;
    if (o > 500) o = 500;
    return nd_x + o;
}

/* ---- the drop-down menu (700-only buttons the style does not show) ----
 * misc block tail: u32 has, i16 icon x0 y0 x1 y1, i16 row x0 y0 x1 y1,
 * u32 row picture. Menu controls (ctl pad bit 0) have NO touch spot while
 * the row is closed and their design spot while it is open. */


static void zone_menu_one(const ctl_t *c, volatile u32 *z)
{
    if (ve_menu) { z[0] = (u32)c->dx; z[1] = (u32)c->dy; z[2] = (u32)c->dw; z[3] = (u32)c->dh; }
    else { z[0] = 0; z[1] = 0; z[2] = 0; z[3] = 0; }
}

static void zones_menu(void)                       /* the menu opened / closed */
{
    if (!ve_zones_on) return;
    u32 n = nctl();
    for (u32 i = 0; i < n; i++) {
        const ctl_t *c = ctl(i);
        if (c->zone > 40 || !(c->pad & 1) || zone_save[i][0] == 0xFFFFFFFFu) continue;
        zone_menu_one(c, (volatile u32 *)UNCACHED(ZONES + 0x14u * c->zone));
    }
}

static void zones(int on)
{
    if (on == (int)ve_zones_on) return;
    u32 n = nctl();
    for (u32 i = 0; i < n; i++) {
        const ctl_t *c = ctl(i);
        if (c->zone > 40) continue;
        volatile u32 *z = (volatile u32 *)UNCACHED(ZONES + 0x14u * c->zone);
        if (on) {
            for (int k = 0; k < 4; k++) zone_save[i][k] = z[k];
            /* only a zone that still holds its stock rectangle is moved */
            if (z[0] != (u32)c->sx || z[1] != (u32)c->sy) { zone_save[i][0] = 0xFFFFFFFFu; continue; }
            if (c->pad & 1) { zone_menu_one(c, z); continue; }
            z[0] = (u32)c->dx; z[1] = (u32)c->dy; z[2] = (u32)c->dw; z[3] = (u32)c->dh;
            if (c->zone == 13 && c->dw != 500 && (z[4] & 0x1FFFFFFFu) >= 0x08000000u) {
                ve_nprev = z[4];                    /* needle: scale the touch (see ve_needle) */
                nd_x = c->dx; nd_w = c->dw;
                z[4] = (u32)ve_needle;
            }
        } else if (zone_save[i][0] != 0xFFFFFFFFu) {
            if (c->zone == 13 && z[4] == (u32)ve_needle) { z[4] = ve_nprev; nd_w = 0; }
            if ((c->pad & 1) || (z[0] == (u32)c->dx && z[1] == (u32)c->dy))
                for (int k = 0; k < 4; k++) z[k] = zone_save[i][k];
        }
    }
    ve_zones_on = (u32)on;
}

static void sample_lit(int x, int y, int w, int h, u32 src, u32 stride)
{
    if (w < 40 || h < 8 || !src || stride < (u32)w || stride > 1024) return;
    u32 n = nctl();
    for (u32 i = 0; i < n; i++) {
        const ctl_t *c = ctl(i);
        if (x < c->sx || x >= c->sx + c->sw || y < c->sy || y >= c->sy + c->sh) continue;
        u32 a = (src & 0x1FFFFFFFu);
        if (a < 0x08000000u || a >= 0x10000000u) return;
        u16 px = R16(UNCACHED(a + 2u * (5u * stride + (u32)w / 2u)));
        u32 r = px >> 11, g = (px >> 5) & 63;
        if (r >= 20 || g >= 40) lit_acc[i] = 1;     /* any bright picture of this button */
        lit_acc[i] |= 2;                             /* seen this frame */
        ve_lit_seen++;
        return;
    }
}

/* lit look: the button's lit picture, else the background */
static void draw_pic(u32 off, int x0, int y0)
{
    u32 pb = ve_blob + off;
    int w = R16(pb), h = R16(pb + 2);
    for (int y = 0; y < h; y++) {
        int yy = y0 + y;
        if (yy < 0 || yy >= 480) continue;
        const u16 *r = (const u16 *)(pb + R32(pb + 4u + 4u * (u32)y));
        u16 *dst = L + yy * S;
        int x = 0;
        while (x < w) {
            int n = r[0];
            u16 c = r[1];
            r += 2;
            if (!n) break;
            for (int k = 0; k < n; k++) { int xx = x0 + x + k; if (xx >= 0 && xx < 800) dst[xx] = c; }
            x += n;
        }
    }
}

static void lit_update(int k)
{
    u32 n = nctl();
    for (u32 i = 0; i < n; i++) {                   /* this frame's verdict */
        if (lit_acc[i] & 2) ctl_lit[i] = lit_acc[i] & 1;
        lit_acc[i] = 0;
    }
    for (u32 i = 0; i < n; i++) {
        const ctl_t *c = ctl(i);
        if (!c->pic || lit_drawn[k][i] == ctl_lit[i] + 1u) continue;
        if (c->pad & 1) {                           /* in the menu row */
            if (!ve_menu) continue;
            if (!ctl_lit[i] && lit_drawn[k][i] == 2u) {   /* unlit again: the row picture */
                u32 ma = menu_at();
                if (ma) draw_pic(R32(ma + 16u), MI(ma, 4), MI(ma, 5));
                for (u32 j = 0; j < n; j++) if (ctl(j)->pad & 1) lit_drawn[k][j] = 0;
                lit_drawn[k][i] = 1;
                i = (u32)-1;                        /* re-check the lit ones over it */
                continue;
            }
        }
        if (ctl_lit[i]) draw_pic(c->pic, c->dx, c->dy);
        else if (!(c->pad & 1)) bg_rect(c->dx, c->dy, c->dx + c->dw + 1, c->dy + c->dh + 1);
        lit_drawn[k][i] = (u8)(ctl_lit[i] + 1u);
    }
}

/* stock pictures kept (left out of the design) / moved (indicators) */
static int in_keep(int x, int y, int x1, int y1)
{
    u32 m = HDR(H_MISC);
    if (!m) return 0;
    u32 n = R32(ve_blob + m);
    for (u32 i = 0; i < n && i < 32; i++) {
        u32 e = ve_blob + m + 4u + 8u * i;
        int kx = (s16)R16(e), ky = (s16)R16(e + 2), kw = (s16)R16(e + 4), kh = (s16)R16(e + 6);
        if (x >= kx && x1 <= kx + kw && y >= ky && y1 <= ky + kh) return 1;
    }
    return 0;
}

static int reloc(int *x, int *y, int right, int bottom)    /* 1 = moved */
{
    u32 m = HDR(H_MISC);
    if (!m) return 0;
    u32 nk = R32(ve_blob + m);
    if (nk > 32) return 0;
    u32 b = ve_blob + m + 4u + 8u * nk;
    u32 n = R32(b);
    for (u32 i = 0; i < n && i < 8; i++) {
        u32 e = b + 4u + 16u * i;
        int sx = (s16)R16(e), sy = (s16)R16(e + 2), sw = (s16)R16(e + 4), sh = (s16)R16(e + 6);
        int dx = (s16)R16(e + 8), dy = (s16)R16(e + 10), dw = (s16)R16(e + 12), dh = (s16)R16(e + 14);
        int cx = *x - right, cy = *y - bottom;                /* the corner's pixel start */
        if (cx < sx || cx > sx + sw || cy < sy || cy > sy + sh) continue;
        *x = dx + (*x + right - sx) * dw / sw - right;
        *y = dy + (*y + bottom - sy) * dh / sh - bottom;
        return 1;
    }
    return 0;
}

/* ------------------------------------------------ overview cue markers -- */
/* The deck (and the hot cue mod) draw the overview's cue flags into their
 * own 528x60 layer (x 108, y 399; cue c at layer column c+8, rows 0..8).
 * Scaled into a wider overview box the flags came out stretched (deck,
 * 2026-12-08). Instead each flag is copied unscaled into a layer of our own
 * (VE_MK), at the place the cue falls on the design's overview, and the
 * stock present quad is pointed at it. */
#define MK_SW 528
#define MK_SH 60
#define MK_KEYC 0xF81Fu
u32 ve_mk_builds, ve_mk_why, ve_mk_src, ve_mk_str;
static u32 mk_hash, mk_bw;
static void mk_build(u32 src, u32 sstr, int bw)
{
    int x0 = (s16)R16(OB(0)), x1 = (s16)R16(OB(4)), span = x1 - x0;
    const u16 *L0 = (const u16 *)src;
    int sp = (int)sstr;                             /* stride in pixels */
    u32 h = 5381u + (u32)bw;
    for (int y = 0; y < MK_SH; y++)
        for (int x = 0; x < MK_SW; x++) {
            u16 c = L0[y * sp + x];
            if (c != MK_KEYC) h = (h * 33u) ^ (u32)(y << 10 | x) ^ c;
        }
    if (h == mk_hash && (u32)bw == mk_bw) return;
    mk_hash = h; mk_bw = (u32)bw;
    u16 *D = (u16 *)UNCACHED(VE_MK);
    for (int i = 0; i < bw * MK_SH; i++) D[i] = MK_KEYC;
    /* blobs = runs of used columns (gaps under 4 px join them); a blob's
     * cue column is its left edge - 4 (the flag's triangle starts at c+4) */
    int x = 0;
    while (x < MK_SW) {
        int used = 0;
        for (int y = 0; y < MK_SH && !used; y++) used = L0[y * sp + x] != MK_KEYC;
        if (!used) { x++; continue; }
        int a = x, b = x, gap = 0;
        for (x++; x < MK_SW && gap < 4; x++) {
            int u = 0;
            for (int y = 0; y < MK_SH && !u; y++) u = L0[y * sp + x] != MK_KEYC;
            if (u) { b = x; gap = 0; } else gap++;
        }
        int c = a - 4;
        if (c < 0) c = 0;
        int sh = 8 + c * span / 500 - c - 8;        /* our column - stock column */
        for (int xx = a; xx <= b; xx++) {
            int dx = xx + sh;
            if (dx < 0 || dx >= bw) continue;
            for (int y = 0; y < MK_SH; y++) {
                u16 v = L0[y * sp + xx];
                if (v != MK_KEYC) D[y * bw + dx] = v;
            }
        }
    }
    ve_mk_builds++;
}

static int mk_present(volatile u32 *w, u32 qi)        /* 1 = handled */
{
    if (!ov_ok()) { ve_mk_why = 1; return 0; }
    int x0 = (s16)R16(OB(0)), y0 = (s16)R16(OB(2)), x1 = (s16)R16(OB(4));
    int bw = x1 - x0 + 16;
    if (bw < 16 || (u32)(bw * MK_SH * 2) > VE_MK_MAX) { ve_mk_why = 2; return 0; }
    u32 src = 0, sstr = 0;
    volatile u32 *ps = 0, *pt = 0;
    for (u32 i = 0; i + 2 < qi; ) {
        u32 op = w[i] >> 24;
        if (op == 0x18) {
            if (w[i + 1] == 0x4C) { src = w[i + 2]; ps = &w[i + 2]; }
            else if (w[i + 1] == 0x58) { sstr = w[i + 2]; pt = &w[i + 2]; }
            i += 3;
        } else if (op == 0x40 || op == 0x48) i += 2;
        else i += 1;
    }
    ve_mk_src = src; ve_mk_str = sstr;
    u32 sp_ = src & 0x1FFFFFFFu;
    if (!ps || !pt || sstr < MK_SW || sstr > 2048 || sp_ < 0x08000000u || sp_ >= 0x10000000u
        || sp_ == VE_MK) { ve_mk_why = 3; return 0; }
    ve_mk_why = 4;
    mk_build(src, sstr, bw);
    *ps = VE_MK;
    *pt = (u32)bw;
    volatile u32 *q = w + qi;
    int X = x0 - 8, Y = y0 - 9;                     /* flag rows 0..8 sit just above the box */
    q[2] = (u32)bw << 16 | MK_SH;
    q[4] = (u32)(X & 0xFFFF) << 16 | (u32)(Y & 0xFFFF);
    q[5] = (u32)((X + bw - 1) & 0xFFFF) << 16 | (u32)(Y & 0xFFFF);
    q[6] = (u32)((X + bw - 1) & 0xFFFF) << 16 | (u32)((Y + MK_SH - 1) & 0xFFFF);
    q[7] = (u32)(X & 0xFFFF) << 16 | (u32)((Y + MK_SH - 1) & 0xFFFF);
    ve_moved++;
    return 1;
}

/* ------------------------------------------------- stock switched off -- */
static int is_layer(u32 size);
static void move_layer(volatile u32 *q);
static void strip_all(u32 req, int strip)
{
    u32 l = R32(req), end = R32(req - 4);
    if ((l >> 29) != 5 || end <= l || end - l > 0x2000 || ((end - l) & 3)) return;
    volatile u32 *w = (volatile u32 *)l;
    u32 n = (end - l) >> 2, i = 0, src = 0, sstr = 0;
    while (i < n) {
        u32 op = w[i] >> 24, len;
        if (op == 0x18 && i + 2 < n) {
            if (w[i + 1] == 0x4C) src = w[i + 2];
            else if (w[i + 1] == 0x58) sstr = w[i + 2];
        }
        switch (op) {
        case 0x18: len = 3; break;
        case 0x40: case 0x48: len = 2; break;
        case 0x08: case 0x12: len = 1; break;
        case 0xA0: case 0xA2: case 0x80: len = 6; break;
        case 0x82: len = 8; break;
        case 0xB0: len = 3 + (i + 1 < n ? (w[i + 1] & 0xFFFF) : 0); break;
        default: return;
        }
        if (i + len > n) return;
#ifdef VE_DBG
        if (op == 0x82 && (w[i + 2] >> 16) >= 0x1F0) {
            extern u32 ve_dbg[64];
            u32 sz = w[i + 2], seen = 0;
            for (int j = 0; j < 8; j++) if (ve_dbg[60 - j] == sz) seen = 1;
            for (int j = 0; j < 8 && !seen; j++) if (!ve_dbg[60 - j]) { ve_dbg[60 - j] = sz; ve_dbg[52 - j] = (u32)strip << 16 | i; break; }
        }
#endif
        if (op == 0x82 && w[i + 2] == 0x01F8008Fu && wave_ok()) {
            now_t nn;                              /* our centre waveform */
            now(&nn);
            ring_update(&nn);
            present_ring(w, i);
        } else if (op == 0x82 && ov_ok() && (w[i + 2] == 0x01F80022u || w[i + 2] == 0x0008002Bu ||
                                             w[i + 2] == 0x02000005u || w[i + 2] == 0x01F40006u)) {
            for (u32 k = 0; k < len; k++) w[i + k] = 0x08000000u;   /* our overview replaces these */
            ve_stripped++;
        } else if (op == 0x82 && w[i + 2] == 0x0210003Cu && mk_present(w, i)) {
            ;                                      /* cue flags: our unstretched copy */
        } else if (op == 0x82 && is_layer(w[i + 2])) {
            move_layer(&w[i]);                     /* a stock live layer: keep, move */
        } else if (strip && op >= 0x80) {
            int x = 0, y = 0, x1 = 9999, y1 = 9999, sz = 0;
            if (op == 0x82) {
                x = (s16)(w[i + 4] >> 16); y = (s16)(w[i + 4] & 0xFFFF);
                x1 = (s16)(w[i + 6] >> 16); y1 = (s16)(w[i + 6] & 0xFFFF); sz = 1;
            } else if (op == 0xA0 || op == 0xA2) {
                x = (s16)(w[i + 5] >> 16) - (s16)(w[i + 3] >> 16);
                y = (s16)(w[i + 5] & 0xFFFF) - (s16)(w[i + 4] >> 16);
                x1 = (s16)(w[i + 5] >> 16) + (s16)(w[i + 3] & 0xFFFF);
                y1 = (s16)(w[i + 5] & 0xFFFF) + (s16)(w[i + 4] & 0xFFFF);
            } else if (op == 0x80) { x = (s16)(w[i + 2] >> 16); y = (s16)(w[i + 2] & 0xFFFF); x1 = x; y1 = y; }
            if (in_keep(x, y, x1, y1)) { i += len; continue; }   /* left out of the design: stock */
            int moved = 0;
            if (op == 0x82) {
                int ok = 1, nx[4], ny[4];
                for (int k = 0; k < 4 && ok; k++) {
                    nx[k] = (s16)(w[i + 4 + k] >> 16); ny[k] = (s16)(w[i + 4 + k] & 0xFFFF);
                    ok = reloc(&nx[k], &ny[k], k == 1 || k == 2, k >= 2);
                }
                if (ok) {
                    for (int k = 0; k < 4; k++) w[i + 4 + k] = (u32)(nx[k] & 0xFFFF) << 16 | (u32)(ny[k] & 0xFFFF);
                    moved = 1;
                } else if (sz)
                    sample_lit(x, y, (int)(w[i + 2] >> 16), (int)(w[i + 2] & 0xFFFF), src, sstr);
            } else if (op == 0xA0) {
                int ax = (s16)(w[i + 5] >> 16), ay = (s16)(w[i + 5] & 0xFFFF);
                int l0 = (s16)(w[i + 3] >> 16), r0 = (s16)(w[i + 3] & 0xFFFF);
                int u0 = (s16)(w[i + 4] >> 16), d0 = (s16)(w[i + 4] & 0xFFFF);
                int x0 = ax - l0, y0 = ay - u0, x1 = ax + r0, y1 = ay + d0;
                if (reloc(&x0, &y0, 0, 0) && reloc(&x1, &y1, 1, 1)) {
                    w[i + 3] = (u32)(x1 - x0) & 0xFFFF;
                    w[i + 4] = (u32)(y1 - y0) & 0xFFFF;
                    w[i + 5] = (u32)(x0 & 0xFFFF) << 16 | (u32)(y0 & 0xFFFF);
                    moved = 1;
                }
            }
            if (!moved) {
                for (u32 k = 0; k < len; k++) w[i + k] = 0x08000000u;
                ve_stripped++;
            }
        }
        i += len;
    }
}

/* stock layer quads (screen coordinates) -> the design's boxes */
static int is_layer(u32 size)
{
    return size == 0x01F8008Fu || size == 0x01F80022u || size == 0x02000005u ||
           size == 0x0008002Bu || size == 0x01F40006u || size == 0x0210003Cu;
}

static int stock_group(u32 size, int x, int y)
{
    if (size == 0x01F8008Fu) return 1;                       /* centre waveform 504x143 */
    if (x >= 100 && x < 640 && y >= 395 && y < 465) return 2;   /* overview family */
    return 0;
}

static void move_layer(volatile u32 *q)
{
    u32 size = q[2];
    int tlx = (s16)(q[4] >> 16), tly = (s16)(q[4] & 0xFFFF);
    int brx = (s16)(q[6] >> 16), bry = (s16)(q[6] & 0xFFFF);
    int g = stock_group(size, tlx, tly);
    if (!g) return;
    /* only an unscaled (stock) quad: the list may survive a frame */
    if (brx - tlx + 1 != (int)(size >> 16) || bry - tly + 1 != (int)(size & 0xFFFF)) return;
    u32 gb = ve_blob + (g == 1 ? HDR(H_WAVE) : HDR(H_OV));
    int nx0 = (s16)R16(gb), ny0 = (s16)R16(gb + 2), nx1 = (s16)R16(gb + 4), ny1 = (s16)R16(gb + 6);
    if (nx1 <= nx0 || ny1 <= ny0) {             /* the design has no such piece */
        for (int k = 0; k < 8; k++) q[k] = 0x08000000u;
        ve_moved++;
        return;
    }
    int sx0 = g == 1 ? 116 : 108, sy0 = g == 1 ? 170 : 399, sw = g == 1 ? 504 : 528, sh = g == 1 ? 143 : 60;
    for (int k = 4; k < 8; k++) {
        int x = (s16)(q[k] >> 16), y = (s16)(q[k] & 0xFFFF);
        int X = nx0 + (x - sx0) * (nx1 - nx0) / sw, Y = ny0 + (y - sy0) * (ny1 - ny0) / sh;
        if (k == 5 || k == 6) X = nx0 + (x + 1 - sx0) * (nx1 - nx0) / sw - 1;   /* right edge */
        if (k == 6 || k == 7) Y = ny0 + (y + 1 - sy0) * (ny1 - ny0) / sh - 1;   /* bottom edge */
        q[k] = (u32)(X & 0xFFFF) << 16 | (u32)(Y & 0xFFFF);
    }
    ve_moved++;
}

static int active(void)
{
    return ve_on && !R8(MSOFF) && R32(MODEW) == 1u && blob_ok();
}

int ve_txt_c(u32 dst)
{
    if (!active()) return 0;
    u32 d = dst & 0x1FFFFFFFu;
    for (int k = 0; k < NSLOT; k++) {
        u32 a = lay_addr[k] & 0x1FFFFFFFu;
        if (a && d >= a && d < a + 1024u * 480u * 2u) {
            u32 st = S >= 800 ? (u32)S : 800u, o = (d - a) >> 1;
            int x = (int)(o % st), y = (int)(o / st);
            if (in_keep(x, y, x, y)) return 0;             /* a stock button's caption */
            ve_txtskip++;
            return 1;
        }
    }
    return 0;
}

void ve_flush(u32 dev, u32 req)
{
    (void)dev;
    if (!active()) {
        if (!blob_ok() && ve_blob) ve_bad++;
        if (ve_zones_on) zones(0);
        ve_menu = 0; menu_close = 0;
        for (int k = 0; k < NSLOT; k++) lay_drawn[k] = 0;   /* repaint on return */
        return;
    }
    const u32 *w = (const u32 *)R32(req);
    if (!w) return;
    int present = w[13] == 0x4C && w[16] == 0x58 && (w[27] >> 24) == 0x82 && w[29] == 0x032001E0u;
    if (!present) {
        /* lists drawing into the 800-px UI layer: every draw command off.
         * Every other list (the live layers' own presents): only their
         * stock layer quad is moved into the design */
#ifdef VE_DBG
        {
            static u32 nd;
            extern u32 ve_dbg[64];
            u32 sig = R32(req + 24) << 16 | R32(req + 28);
            int seen = 0;
            for (u32 i = 0; i < nd && i < 16; i++) if (ve_dbg[i * 4] == sig) seen = 1;
            if (!seen && nd < 15) { ve_dbg[nd * 4] = sig; ve_dbg[nd * 4 + 1] = R32(req + 16) << 16 | R32(req + 20);
                                    ve_dbg[nd * 4 + 2] = R32(req + 32); ve_dbg[nd * 4 + 3] = R32(req); nd++; }
        }
#endif
        strip_all(req, R32(req + 32) == 1600u);
        return;
    }
#ifdef VE_DBG
    {
        extern u32 ve_dbg[64];
        u32 l = R32(req), end = R32(req - 4);
        (void)l; (void)end;
    }
#endif
    int stride = (int)w[17];
    if (stride < 800 || stride > 1024) return;
    u32 la = w[14];
    if ((la & 0x1FFFFFFFu) - 0x08000000u >= 0x08000000u) return;
    L = (u16 *)UNCACHED(la);
    S = stride;
    int k = lay_addr[0] == la ? 0 : lay_addr[1] == la ? 1 : -1;
    if (k < 0) {
        k = lay_addr[0] == 0 ? 0 : 1;
        lay_addr[k] = la;
        lay_drawn[k] = 0;
    }
    track_update();
    zones(1);
    now_t n;
    now(&n);
    const field_t *fs = (const field_t *)(ve_blob + HDR(H_FIELDS));
    int nf = (int)HDR(H_NF);
    if (!lay_drawn[k]) {
        bg_rect(0, 0, 800, 480);
        lay_drawn[k] = 1;
        for (int i = 0; i < nf; i++) lay_last[k][i] = ~0u;
        ov_ver[k] = 0;
        for (int i = 0; i < MAXCTL; i++) lit_drawn[k][i] = 0;
        menu_drawn[k] = 0;
        ve_full++;
    }
    if (menu_close && !t_prev) { ve_menu = 0; menu_close = 0; zones_menu(); }
    {
        u32 ma = menu_at();
        if (ma && menu_drawn[k] != ve_menu + 1u) {
            if (ve_menu) {
                draw_pic(R32(ma + 16u), MI(ma, 4), MI(ma, 5));
                u32 nn = nctl();
                for (u32 j = 0; j < nn; j++) if (ctl(j)->pad & 1) lit_drawn[k][j] = 1;
            } else {
                bg_rect(MI(ma, 4), MI(ma, 5), MI(ma, 6) + 1, MI(ma, 7) + 1);
                for (int i = 0; i < nf; i++) lay_last[k][i] = ~0u;   /* fields under it come back */
            }
            menu_drawn[k] = ve_menu + 1u;
        }
    }
    lit_update(k);
    if (ov_ok()) ov_update(k, &n);
    for (int i = 0; i < nf; i++) {
        u32 h = field_key(&fs[i], &n);
        if (h == lay_last[k][i]) continue;
        draw_field(&fs[i], &n);
        lay_last[k][i] = h;
        ve_fields++;
    }
    ve_draws++;
}

/* hit-tester hook (pool 0x08D5278C): the menu icon opens / closes the row;
 * a tap outside an open row closes it (swallowed); a tap on a row button
 * goes to the deck and the row closes after the finger lifts. 1 = consumed */
int ve_touch_c(int down, int x, int y)
{
    int fresh = down && !t_prev;
    t_prev = down != 0;
    if (!active()) { t_swallow = 0; return 0; }
    u32 ma = menu_at();
    if (!ma) return 0;
    if (fresh) {
        t_swallow = 0;
        if (x >= MI(ma, 0) && x < MI(ma, 2) && y >= MI(ma, 1) && y < MI(ma, 3)) {
            ve_menu = !ve_menu; ve_menu_taps++;
            zones_menu();
            t_swallow = 1;
        } else if (ve_menu) {
            if (x >= MI(ma, 4) && x < MI(ma, 6) && y >= MI(ma, 5) && y < MI(ma, 7))
                menu_close = 1;                     /* a button: the deck handles it */
            else { ve_menu = 0; zones_menu(); t_swallow = 1; }
        }
    }
    if (t_swallow) {
        if (!down) t_swallow = 0;
        return 1;
    }
    return 0;
}
